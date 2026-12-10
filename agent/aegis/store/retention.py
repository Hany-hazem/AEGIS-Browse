"""Server retention (brief B9, ADR-30). No scheduler (ADR-17): purge() runs in the background after a daily
report upload, at most once per UTC day per process. Evidence 30 days; daily reports and digests 1 year;
expired verdict-cache rows and used or expired pair codes go at once."""
from __future__ import annotations

import logging
from datetime import date, timedelta

from sqlalchemy import delete, select, update

from aegis.store.db import (AlertRow, DailyReportRow, LedgerNoteRow, LedgerRow, PairCode, PasswordResetToken,
                            VerdictCacheRow, now, session)

log = logging.getLogger("aegis.retention")
EVIDENCE_DAYS = 30
REPORT_DAYS = 365

_last_run: date | None = None


def due() -> bool:
    return _last_run != now().date()


def purge() -> None:
    global _last_run
    t = now()
    with session() as s:
        ev = s.execute(update(AlertRow).where(AlertRow.ts < t - timedelta(days=EVIDENCE_DAYS),
                                              AlertRow.evidence_status.in_(("released", "pending_upload")))
                       .values(evidence_enc=None, evidence_status="expired")).rowcount
        rep = s.execute(delete(DailyReportRow).where(DailyReportRow.date < t.date() - timedelta(days=REPORT_DAYS))).rowcount
        old = select(LedgerRow.entry_id).where(LedgerRow.kind == "digest", LedgerRow.ts < t - timedelta(days=REPORT_DAYS))
        s.execute(delete(LedgerNoteRow).where(LedgerNoteRow.entry_id.in_(old)))  # FK: notes first, as demo_reset does
        dig = s.execute(delete(LedgerRow).where(LedgerRow.entry_id.in_(old))).rowcount
        cac = s.execute(delete(VerdictCacheRow).where(VerdictCacheRow.expires_at < t)).rowcount
        pc = s.execute(delete(PairCode).where((PairCode.used.is_(True)) | (PairCode.expires_at < t))).rowcount
        prt = s.execute(delete(PasswordResetToken).where((PasswordResetToken.used.is_(True))
                                                         | (PasswordResetToken.expires_at < t))).rowcount
        s.commit()
    _last_run = t.date()  # only once it worked: a DB error retries on the next report, not tomorrow (idempotent)
    log.info("retention: evidence expired=%d reports=%d digests=%d cache=%d pair_codes=%d reset_tokens=%d",
             ev, rep, dig, cac, pc, prt)
