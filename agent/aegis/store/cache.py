"""Verdict cache (ADR-13): in-process LRU in front of the DB table; DB reads capped at 300 ms."""
from __future__ import annotations

import asyncio
import logging
from collections import OrderedDict
from datetime import timedelta
from typing import Any

from aegis.store.db import VerdictCacheRow, now, session

log = logging.getLogger("aegis.cache")
LRU_MAX = 5000
DB_READ_TIMEOUT_S = 0.3

_lru: OrderedDict[str, tuple[Any, dict]] = OrderedDict()


def _db_get(key: str) -> dict | None:
    with session() as s:
        row = s.get(VerdictCacheRow, key)
        if row is None:
            return None
        exp = row.expires_at if row.expires_at.tzinfo else row.expires_at.replace(tzinfo=now().tzinfo)
        if exp <= now():
            return None
        return {"verdict": row.verdict, "expires_at": exp}


def _db_put(key: str, verdict: dict, ttl_s: int) -> None:
    with session() as s:
        s.merge(VerdictCacheRow(key_hash=key, verdict=verdict, expires_at=now() + timedelta(seconds=ttl_s)))
        s.commit()


async def get(key: str) -> tuple[dict, int] | None:
    """Returns (verdict, remaining_ttl_s) or None."""
    hit = _lru.get(key)
    if hit is None:
        try:
            got = await asyncio.wait_for(asyncio.to_thread(_db_get, key), DB_READ_TIMEOUT_S)
        except Exception as e:  # noqa: BLE001  timeout or DB down: just go to the judges
            log.warning("cache db read skipped: %s", type(e).__name__)
            return None
        if got is None:
            return None
        hit = (got["expires_at"], got["verdict"])
        _remember(key, hit)
    expires_at, verdict = hit
    remaining = int((expires_at - now()).total_seconds())
    if remaining <= 0:
        _lru.pop(key, None)
        return None
    _lru.move_to_end(key)
    return verdict, remaining


def _remember(key: str, hit: tuple[Any, dict]) -> None:
    _lru[key] = hit
    _lru.move_to_end(key)
    while len(_lru) > LRU_MAX:
        _lru.popitem(last=False)


async def put(key: str, verdict: dict, ttl_s: int) -> None:
    _remember(key, (now() + timedelta(seconds=ttl_s), verdict))
    try:
        await asyncio.to_thread(_db_put, key, verdict, ttl_s)
    except Exception as e:  # noqa: BLE001
        log.warning("cache db write failed: %s", type(e).__name__)


def clear_memory() -> None:
    _lru.clear()
