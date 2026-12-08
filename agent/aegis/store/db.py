"""Tables and engine. SQLite locally, Neon Postgres (-pooler URL) on Render (ADR-18).

What is NOT here, on purpose: page text, URLs (except encrypted break-glass evidence), query strings,
per-request classify telemetry. The verdict cache has no device/family columns (ADR-13)."""
from __future__ import annotations

import uuid
from datetime import UTC, date, datetime

from sqlalchemy import (JSON, Boolean, Date, DateTime, ForeignKey, Integer, LargeBinary, String,
                        create_engine, event)
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, sessionmaker

from aegis.settings import get_settings


def now() -> datetime:
    return datetime.now(UTC)


def new_id() -> str:
    return str(uuid.uuid4())


class Base(DeclarativeBase):
    type_annotation_map = {datetime: DateTime(timezone=True), dict: JSON, list: JSON}


class Family(Base):
    __tablename__ = "families"
    family_id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    display_name: Mapped[str] = mapped_column(String(100), default="Family")
    created_at: Mapped[datetime] = mapped_column(default=now)


class ParentRow(Base):
    """One parent account = one family (Task 2 brief section 5)."""
    __tablename__ = "parents"
    parent_id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    email: Mapped[str] = mapped_column(String(254), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(200))
    family_id: Mapped[str] = mapped_column(String(36), ForeignKey("families.family_id"))
    display_name: Mapped[str] = mapped_column(String(100), default="Family")
    created_at: Mapped[datetime] = mapped_column(default=now)


class Device(Base):
    __tablename__ = "devices"
    device_id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    key_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    family_id: Mapped[str | None] = mapped_column(ForeignKey("families.family_id"), nullable=True)
    active: Mapped[bool] = mapped_column(Boolean, default=False)
    settings: Mapped[dict] = mapped_column(default=dict)
    settings_etag: Mapped[str] = mapped_column(String(16), default="0")
    teen_notice_shown: Mapped[bool] = mapped_column(Boolean, default=False)
    consented_at: Mapped[datetime | None] = mapped_column(nullable=True)
    consent_version: Mapped[str | None] = mapped_column(String(20), nullable=True)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(default=now)


class PairCode(Base):
    __tablename__ = "pair_codes"
    code: Mapped[str] = mapped_column(String(8), primary_key=True)
    device_id: Mapped[str] = mapped_column(ForeignKey("devices.device_id"))
    expires_at: Mapped[datetime] = mapped_column()
    used: Mapped[bool] = mapped_column(Boolean, default=False)


class DailyReportRow(Base):
    __tablename__ = "daily_reports"
    device_id: Mapped[str] = mapped_column(ForeignKey("devices.device_id"), primary_key=True)
    date: Mapped[date] = mapped_column(Date, primary_key=True)
    tz: Mapped[str] = mapped_column(String(40))
    final: Mapped[bool] = mapped_column(Boolean, default=False)
    report: Mapped[dict] = mapped_column()
    updated_at: Mapped[datetime] = mapped_column(default=now, onupdate=now)


class LedgerRow(Base):
    __tablename__ = "ledger"
    entry_id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    device_id: Mapped[str] = mapped_column(ForeignKey("devices.device_id"), index=True)
    ts: Mapped[datetime] = mapped_column(default=now)
    send_at: Mapped[datetime] = mapped_column(default=now)
    kind: Mapped[str] = mapped_column(String(30))
    payload: Mapped[dict] = mapped_column()
    reason: Mapped[str] = mapped_column(String(200))


class LedgerNoteRow(Base):
    __tablename__ = "ledger_notes"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    entry_id: Mapped[str] = mapped_column(ForeignKey("ledger.entry_id"), index=True)
    ts: Mapped[datetime] = mapped_column(default=now)
    text: Mapped[str] = mapped_column(String(280))


class AlertRow(Base):
    __tablename__ = "alerts"
    alert_id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    device_id: Mapped[str] = mapped_column(ForeignKey("devices.device_id"), index=True)
    ts: Mapped[datetime] = mapped_column(default=now)
    day: Mapped[date] = mapped_column(Date)                 # Africa/Cairo date, for idempotency
    vault_key: Mapped[str] = mapped_column(String(64))
    category: Mapped[str] = mapped_column(String(30))
    trigger: Mapped[dict] = mapped_column()
    summary_key: Mapped[str] = mapped_column(String(60))
    evidence_status: Mapped[str] = mapped_column(String(20), default="pending_upload")
    evidence_enc: Mapped[bytes | None] = mapped_column(LargeBinary, nullable=True)  # encrypted url+snippet
    ledger_entry_id: Mapped[str | None] = mapped_column(String(36), nullable=True)


class AuditRow(Base):
    __tablename__ = "audit"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    ts: Mapped[datetime] = mapped_column(default=now)
    device_id: Mapped[str] = mapped_column(String(36), index=True)
    actor: Mapped[str] = mapped_column(String(20))           # device | parent | system
    action: Mapped[str] = mapped_column(String(40))
    detail: Mapped[dict] = mapped_column(default=dict)


class VerdictCacheRow(Base):
    """Shared-cache-ready: no device, family or per-hit timestamps (ADR-13)."""
    __tablename__ = "verdict_cache"
    key_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    verdict: Mapped[dict] = mapped_column()                  # label, categories, severity, judges, ...
    expires_at: Mapped[datetime] = mapped_column(index=True)


class DailyCounter(Base):
    """Global per-day counters that must survive restarts (Render sleeps/redeploys), e.g. the egress budget."""
    __tablename__ = "daily_counters"
    name: Mapped[str] = mapped_column(String(30), primary_key=True)
    day: Mapped[date] = mapped_column(Date, primary_key=True)
    n: Mapped[int] = mapped_column(Integer, default=0)


_engine = None
_Session: sessionmaker[Session] | None = None


def engine():
    global _engine, _Session
    if _engine is None:
        url = get_settings().database_url
        if url.startswith("sqlite"):
            from pathlib import Path
            Path(url.removeprefix("sqlite:///")).parent.mkdir(parents=True, exist_ok=True)
            _engine = create_engine(url, connect_args={"check_same_thread": False})

            @event.listens_for(_engine, "connect")
            def _fk(conn, _):  # noqa: ANN001
                conn.execute("PRAGMA foreign_keys=ON")
        else:
            # Neon -pooler = PgBouncer transaction mode: no server-side prepared statements (ADR-18)
            url = url.replace("postgres://", "postgresql+psycopg://", 1).replace("postgresql://", "postgresql+psycopg://", 1)
            _engine = create_engine(url, pool_pre_ping=True, pool_recycle=240, pool_size=3,
                                    connect_args={"prepare_threshold": None})
        Base.metadata.create_all(_engine)
        _Session = sessionmaker(_engine, expire_on_commit=False)
    return _engine


def session() -> Session:
    engine()
    assert _Session is not None
    return _Session()


def reset_engine_for_tests() -> None:
    global _engine, _Session
    _engine, _Session = None, None
