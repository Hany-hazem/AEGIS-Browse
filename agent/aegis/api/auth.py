"""Principals come from the token, never from a device_id parameter (ADR-03)."""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import time
from dataclasses import dataclass

from fastapi import Depends, Header, HTTPException
from sqlalchemy import select

from aegis.settings import get_settings
from aegis.store.db import Device, session


@dataclass(frozen=True)
class DevicePrincipal:
    device_id: str
    family_id: str | None
    settings: dict
    settings_etag: str
    is_demo: bool


@dataclass(frozen=True)
class ParentPrincipal:
    family_id: str


def key_hash(key: str) -> str:
    return hashlib.sha256(key.encode()).hexdigest()


def _bearer(authorization: str | None) -> str:
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(401, "missing bearer token")
    return authorization.removeprefix("Bearer ").strip()


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def _unb64(s: str) -> bytes:
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


def mint_parent_jwt(family_id: str, ttl_s: int = 12 * 3600) -> str:
    """HS256 JWT; Task 2 mints these at login with the shared PARENT_JWT_SECRET."""
    secret = get_settings().parent_jwt_secret.encode()
    head = _b64(json.dumps({"alg": "HS256", "typ": "JWT"}).encode())
    body = _b64(json.dumps({"family_id": family_id, "exp": int(time.time()) + ttl_s}).encode())
    sig = _b64(hmac.new(secret, f"{head}.{body}".encode(), hashlib.sha256).digest())
    return f"{head}.{body}.{sig}"


def parent(authorization: str | None = Header(default=None)) -> ParentPrincipal:
    secret = get_settings().parent_jwt_secret.encode()
    if not secret:
        raise HTTPException(503, "parent auth not configured")
    tok = _bearer(authorization)
    try:
        head, body, sig = tok.split(".")
        want = _b64(hmac.new(secret, f"{head}.{body}".encode(), hashlib.sha256).digest())
        if not hmac.compare_digest(want, sig) or json.loads(_unb64(head)).get("alg") != "HS256":
            raise ValueError
        claims = json.loads(_unb64(body))
        if int(claims["exp"]) < time.time() or claims.get("purpose"):
            raise ValueError
        return ParentPrincipal(family_id=str(claims["family_id"]))
    except (ValueError, KeyError, json.JSONDecodeError):
        raise HTTPException(401, "invalid token") from None


def device(authorization: str | None = Header(default=None)) -> DevicePrincipal:
    h = key_hash(_bearer(authorization))
    with session() as s:
        d = s.scalar(select(Device).where(Device.key_hash == h))
        if d is None or not d.active:
            raise HTTPException(401, "unknown or inactive device")
        return DevicePrincipal(d.device_id, d.family_id, dict(d.settings or {}), d.settings_etag, d.is_demo)


def device_any_state(authorization: str | None = Header(default=None)) -> str:
    """For /pair/status: the key exists even before the parent activates it."""
    h = key_hash(_bearer(authorization))
    with session() as s:
        d = s.scalar(select(Device).where(Device.key_hash == h))
        if d is None:
            raise HTTPException(401, "unknown device")
        return d.device_id


def parent_owns(device_id: str, p: ParentPrincipal = Depends(parent)) -> str:
    """Path/query device_id must belong to the parent's family, else 404 (no existence leak)."""
    with session() as s:
        d = s.get(Device, device_id)
        if d is None or d.family_id != p.family_id:
            raise HTTPException(404, "not found")
    return device_id


def worker_token_ok(authorization: str | None) -> bool:
    want = get_settings().worker_token
    return bool(want) and bool(authorization) and hmac.compare_digest(authorization or "", f"Bearer {want}")


def admin(authorization: str | None = Header(default=None)) -> None:
    want = get_settings().admin_token
    if not want or not hmac.compare_digest(authorization or "", f"Bearer {want}"):
        raise HTTPException(401, "admin only")
