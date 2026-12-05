"""The ONLY path from the system to the parent (brief B4.3): publish() writes the ledger entry the teen
sees, in the same transaction as whatever it publishes. No side channels.

Payloads must not carry URLs: evidence is stored encrypted on the alert and rendered into the ledger
view at read time, only for break-glass releases."""
from __future__ import annotations

import re
from datetime import timedelta
from typing import Any

from sqlalchemy.orm import Session

from aegis.settings import get_settings
from aegis.store.db import AuditRow, LedgerRow, new_id, now

KINDS = ("digest", "alert", "breakglass_release", "manual_unlock", "settings_change")
_URLISH = re.compile(r"https?://|www\.|\b[a-z0-9-]+\.(?:com|net|org|eg|io|xyz|info|top|shop)\b/", re.I)


class PublishRefused(ValueError):
    pass


def _walk(v: Any):
    if isinstance(v, dict):
        for x in v.values():
            yield from _walk(x)
    elif isinstance(v, list):
        for x in v:
            yield from _walk(x)
    elif isinstance(v, str):
        yield v


def publish(s: Session, *, device_id: str, kind: str, payload: dict[str, Any], reason: str,
            immediate: bool = False, actor: str = "system") -> LedgerRow:
    """Adds the ledger entry (+ audit row) to session `s`; the caller commits once for both."""
    if kind not in KINDS:
        raise PublishRefused(f"unknown kind {kind}")
    if any(_URLISH.search(x) for x in _walk(payload)):
        raise PublishRefused("payload contains a URL")  # brief B5: parent never gets URLs outside break-glass
    t = now()
    window = 0 if immediate else get_settings().ledger_pending_window_s
    row = LedgerRow(entry_id=new_id(), device_id=device_id, ts=t, send_at=t + timedelta(seconds=window),
                    kind=kind, payload=payload, reason=reason[:200])
    s.add(row)
    s.add(AuditRow(device_id=device_id, actor=actor, action=f"publish:{kind}", detail={"entry_id": row.entry_id}))
    return row
