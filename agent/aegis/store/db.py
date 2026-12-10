"""Tables and engine. SQLite locally, Neon Postgres (-pooler URL) on Render (ADR-18).

What is NOT here, on purpose: page text, URLs (except encrypted break-glass evidence), query strings,
per-request classify telemetry. The verdict cache has no device/family columns (ADR-13)."""
from __future__ import annotations

import uuid
from datetime import UTC, date, datetime

from sqlalchemy import (JSON, Boolean, Date, DateTime, ForeignKey, Integer, LargeBinary, String,
                        create_engine, event, inspect, select, text)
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
    totp_secret_enc: Mapped[bytes | None] = mapped_column(LargeBinary, nullable=True)
    totp_enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    totp_last_step: Mapped[int | None] = mapped_column(Integer, nullable=True)
    recovery_codes_hash: Mapped[list | None] = mapped_column(JSON, nullable=True)
    password_changed_at: Mapped[datetime | None] = mapped_column(nullable=True)
    created_at: Mapped[datetime] = mapped_column(default=now)


class PasswordResetToken(Base):
    __tablename__ = "password_reset_tokens"
    token_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    parent_id: Mapped[str] = mapped_column(String(36), ForeignKey("parents.parent_id"), index=True)
    expires_at: Mapped[datetime] = mapped_column()
    used: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(default=now)


class Child(Base):
    """A child profile the parent names; one child can have several devices (new laptop, reinstall, school PC)."""
    __tablename__ = "children"
    child_id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    family_id: Mapped[str] = mapped_column(ForeignKey("families.family_id"), index=True)
    name: Mapped[str] = mapped_column(String(40))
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
    child_id: Mapped[str | None] = mapped_column(ForeignKey("children.child_id"), nullable=True, index=True)
    label: Mapped[str | None] = mapped_column(String(40), nullable=True)      # parent's name for it ("School laptop")
    platform: Mapped[str | None] = mapped_column(String(20), nullable=True)   # "win", "linux", "mac" from the browser
    last_seen: Mapped[datetime | None] = mapped_column(nullable=True)         # last daily report


# Columns added after the first deploy: create_all() makes new tables but never alters old ones.
_ADDED = {
    "devices": {
        "child_id": "VARCHAR(36)",
        "label": "VARCHAR(40)",
        "platform": "VARCHAR(20)",
        "last_seen": "TIMESTAMP WITH TIME ZONE",
    },
    "parents": {
        "totp_secret_enc": ("BYTEA", "BLOB"),
        "totp_enabled": ("BOOLEAN NOT NULL DEFAULT FALSE", "BOOLEAN NOT NULL DEFAULT 0"),
        "totp_last_step": "INTEGER",
        "recovery_codes_hash": "JSON",
        "password_changed_at": "TIMESTAMP WITH TIME ZONE",
    },
}


def _add_missing_columns(eng) -> None:  # noqa: ANN001
    insp = inspect(eng)
    is_pg = eng.dialect.name == "postgresql"
    for table, cols in _ADDED.items():
        have = {c["name"] for c in insp.get_columns(table)}
        with eng.begin() as c:
            for name, typ in cols.items():
                if name not in have:
                    ddl = typ[0 if is_pg else 1] if isinstance(typ, tuple) else typ
                    c.execute(text(f"ALTER TABLE {table} ADD COLUMN {name} {ddl}"))


def siblings(device_id: str) -> list[str]:
    """All devices of the same child (the device itself when it has no child yet): what the parent and the
    child see is per child, so a reinstall or a second computer continues the same history."""
    with session() as s:
        d = s.get(Device, device_id)
        if d is None or d.child_id is None:
            return [device_id]
        return list(s.scalars(select(Device.device_id).where(Device.child_id == d.child_id)))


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
        _add_missing_columns(_engine)
        _Session = sessionmaker(_engine, expire_on_commit=False)
    return _engine


def session() -> Session:
    engine()
    assert _Session is not None
    return _Session()


def reset_engine_for_tests() -> None:
    global _engine, _Session
    _engine, _Session = None, None
