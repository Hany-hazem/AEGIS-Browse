"""Agent API (brief B3/B4, contract v2.1). Run with exactly one process (ADR-01):
    uvicorn aegis.api.main:app --port 8200 --no-access-log"""
from __future__ import annotations

import asyncio
import base64
import hashlib
import json
import logging
import secrets
import threading
import time
from collections import defaultdict, deque
from contextlib import asynccontextmanager
from datetime import date as Date, datetime, timedelta
from zoneinfo import ZoneInfo

from fastapi import BackgroundTasks, Depends, FastAPI, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import delete, select, update

from aegis.agents import ask as ask_agent, digest as digest_agent, escalation, evaluator
from aegis.api import auth, parent_auth
from aegis.contracts import (SCHEMA_MAJOR, Alert, Lang, AskRequest, AskResponse, FallbackToggle, AlertEvidence, Alerts, ClassifyRequest, ClassifyResponse, DailyReport,
                             Digest, DeviceConfig, Health, Ledger, LedgerEntry, LedgerNote, PairConfirm, Period, ReportAck,
                             Settings, Stats, TeenNote, VaultRelease, Version)
from aegis.guardrails import policy
from aegis.guardrails.publish import publish
from aegis.guardrails.redaction import Cleaner
from aegis.models import router
from aegis.models.registry import WorkerUnavailable, registry
from aegis.settings import get_settings
from aegis.stats import engine as stats_engine
from aegis.store import cache, retention
from aegis.store.db import (AlertRow, AuditRow, Child, DailyCounter, DailyReportRow, Device, Family, LedgerNoteRow, LedgerRow,
                            PairCode, VerdictCacheRow, engine, new_id, now, session, siblings)

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
CAIRO = ZoneInfo("Africa/Cairo")
log = logging.getLogger("aegis.api")


def _bootstrap_dev_device() -> None:
    """Local dev only: a pre-paired demo device so mocks work without the pairing UI."""
    s_ = get_settings()
    if not s_.dev_device_key:
        return
    with session() as s:
        if s.get(Family, s_.dev_family_id) is None:
            s.add(Family(family_id=s_.dev_family_id, display_name="Dev family"))
        d = s.get(Device, s_.dev_device_id)
        if d is None:
            s.add(Device(device_id=s_.dev_device_id, key_hash=auth.key_hash(s_.dev_device_key), family_id=s_.dev_family_id,
                         active=True, is_demo=True, settings=Settings().model_dump(), teen_notice_shown=True))
        s.commit()


@asynccontextmanager
async def lifespan(_app: FastAPI):
    engine()
    _bootstrap_dev_device()
    yield


app = FastAPI(title="AEGIS-Browse Agent API", version="2.1", lifespan=lifespan)
_origins = [o.strip() for o in get_settings().allowed_origins.split(",") if o.strip()]
if _origins:
    app.add_middleware(CORSMiddleware, allow_origins=_origins, allow_methods=["GET", "POST", "PUT", "PATCH", "OPTIONS"],
                       allow_headers=["Authorization", "Content-Type"])
app.include_router(parent_auth.router)


# ---------------------------------------------------------------- errors never echo input (ADR-19)

@app.exception_handler(RequestValidationError)
async def _validation(request: Request, exc: RequestValidationError):
    errs = [{"loc": [str(x) for x in e.get("loc", ())], "type": e.get("type")} for e in exc.errors()]
    if any("schema_version" in e["loc"] for e in errs):
        return JSONResponse({"detail": "unsupported schema_version", "supported": [SCHEMA_MAJOR]}, status_code=422)
    log.info("422 on %s: %s", request.url.path, [(".".join(e["loc"]), e["type"]) for e in errs])
    return JSONResponse({"detail": errs}, status_code=422)


@app.exception_handler(Exception)
async def _crash(request: Request, exc: Exception):
    log.error("500 on %s: %s", request.url.path, type(exc).__name__)  # class only, no args/traceback locals
    return JSONResponse({"detail": "internal error"}, status_code=500)


# ---------------------------------------------------------------- rate limit (ADR-23)

_hits: dict[str, deque] = defaultdict(deque)
_day_hits: dict[tuple[str, str], int] = defaultdict(int)
_inflight: dict[str, int] = defaultdict(int)   # classify calls running now, per device
_waiters: dict[str, deque[asyncio.Future]] = defaultdict(deque)  # FIFO slot queue per device
_queued_total: int = 0
# sync endpoints (pairing, demo reset) run in FastAPI's threadpool while classify runs on the event loop
_limit_lock = threading.Lock()
_sweep_at = 1000


def _sweep(t: float, day: str) -> None:
    """Drop keys with no hit in the last minute and day counts of past days, so unauthenticated pairing
    calls from many IPs can't grow memory without bound. Amortised: runs when the dict doubles."""
    global _sweep_at
    for k in [k for k, q in _hits.items() if not q or t - q[-1] > 60]:
        del _hits[k]
    for k in [k for k in _day_hits if k[1] != day]:
        del _day_hits[k]
    _sweep_at = max(1000, 2 * (len(_hits) + len(_day_hits)))


def _too_many(why: str, limit: int, wait_s: int) -> HTTPException:
    return HTTPException(429, detail={"reason": "rate_limited", "why": why, "limit": limit, "retry_after_s": wait_s},
                         headers={"Retry-After": str(wait_s)})


def _limit(key: str, per_min: int, per_day: int | None = None, concurrent: int | None = None,
           *, enforce_day: bool = True, busy_day: bool = False) -> None:
    t, day = time.monotonic(), now().date().isoformat()
    with _limit_lock:
        if len(_hits) + len(_day_hits) > _sweep_at:
            _sweep(t, day)
        q = _hits[key]
        while q and t - q[0] > 60:
            q.popleft()
        if enforce_day and per_day is not None and _day_hits.get((key, day), 0) >= per_day:
            if busy_day:
                raise _too_many("busy", per_day, 10)
            raise _too_many("day", per_day, 3600)
        if len(q) >= per_min:
            raise _too_many("busy" if per_min < get_settings().rate_burst_per_min else "minute", per_min,
                            max(1, int(60 - (t - q[0])) + 1))
        if concurrent is not None and _inflight.get(key, 0) >= concurrent:
            raise _too_many("busy", concurrent, 5)
        q.append(t)
        if per_day is not None:
            _day_hits[(key, day)] += 1


def _release_slot(device_id: str) -> None:
    """Hand off an active classify slot to the next waiting request in FIFO order, or free it."""
    q = _waiters.get(device_id)
    while q:
        fut = q.popleft()
        if not fut.done():
            fut.set_result(True)
            if not q:
                _waiters.pop(device_id, None)
            return
    if q is not None:
        _waiters.pop(device_id, None)
    cur = _inflight.get(device_id, 0)
    if cur <= 1:
        _inflight.pop(device_id, None)
    else:
        _inflight[device_id] = cur - 1


async def _rate_limit(device_id: str) -> bool:
    """Load-aware (ADR-23): acquires a classify slot (FIFO queue up to `queue_max_depth`), checks AI server load,
    and enforces `rate_per_day` / `rate_per_min` only while the AI server is busy. Returns True if a slot was acquired."""
    global _queued_total
    s = get_settings()
    if device_id in {x.strip() for x in s.rate_exempt_devices.split(",") if x.strip()}:
        return False
    if _inflight.get(device_id, 0) >= s.rate_concurrent or _waiters.get(device_id):
        if _queued_total >= s.queue_max_depth:
            raise _too_many("busy", s.rate_concurrent, 5)
        fut: asyncio.Future = asyncio.get_running_loop().create_future()
        _waiters[device_id].append(fut)
        _queued_total += 1
        try:
            await asyncio.wait_for(fut, timeout=s.concurrent_wait_s)
        except asyncio.TimeoutError:
            if fut.done() and not fut.cancelled():
                _release_slot(device_id)
            raise _too_many("busy", s.rate_concurrent, 5) from None
        except BaseException:
            if fut.done() and not fut.cancelled():
                _release_slot(device_id)
            raise
        finally:
            _queued_total = max(0, _queued_total - 1)
            q = _waiters.get(device_id)
            if q is not None:
                try:
                    q.remove(fut)
                except ValueError:
                    pass
                if not q:
                    _waiters.pop(device_id, None)
    else:
        _inflight[device_id] = _inflight.get(device_id, 0) + 1

    try:
        busy = registry.is_busy(s.busy_jobs)
        if not busy:
            _limit(device_id, s.rate_burst_per_min, s.rate_per_day, enforce_day=False)
        else:
            _limit(device_id, s.rate_per_min, s.rate_per_day, enforce_day=True, busy_day=True)
    except BaseException:
        _release_slot(device_id)
        raise
    return True


def _ip_limit(request: Request) -> None:
    """ADR-04/ADR-31: pairing is limited per client IP. Behind Render's proxy the client IP is the LAST
    X-Forwarded-For hop (the one the proxy appended); earlier hops are whatever the caller sent."""
    hops = [h.strip() for h in request.headers.get("x-forwarded-for", "").split(",") if h.strip()]
    ip = hops[-1] if hops else (request.client.host if request.client else "unknown")
    _limit("ip:" + ip, get_settings().pair_per_min_per_ip)


def _global_budget() -> None:
    """Hard cap on checked pages per UTC day across ALL devices (exempt ones too), so Render egress has a ceiling:
    worst case per page x this number (docs/measurements.md). Stored in the DB: a restart must not reset it."""
    day, cap = now().date(), get_settings().global_classify_per_day
    with session() as s:  # sync call on the event loop: no two requests interleave here (one process, ADR-01)
        n = s.execute(update(DailyCounter).where(DailyCounter.name == "classify", DailyCounter.day == day)
                      .values(n=DailyCounter.n + 1).returning(DailyCounter.n)).scalar()
        if n is None:
            s.add(DailyCounter(name="classify", day=day, n=1))
            n = 1
        s.commit()
    if n > cap:
        log.warning("global daily classify budget reached (%d)", cap)
        raise _too_many("day", cap, 3600)


# ---------------------------------------------------------------- health + worker socket

@app.get("/v1/health", response_model=Health)
def health() -> Health:
    st = registry.status()
    return Health(worker=st["worker"], models=st["models"], openrouter=router.fallback_state(),
                  queue_depth=st.get("queue_depth", 0), busy=registry.is_busy(get_settings().busy_jobs),
                  classify_queued=_queued_total)


@app.get("/v1/version", response_model=Version)
def version() -> Version:
    s = get_settings()
    return Version(latest=s.aegis_latest, download_page=s.aegis_download_page,
                   downloads={"windows": s.aegis_download_windows, "linux": s.aegis_download_linux})


@app.websocket("/v1/worker")
async def worker_socket(ws: WebSocket):
    if not auth.worker_token_ok(ws.headers.get("authorization")):
        await ws.close(code=4401)  # reject before accept (ADR-05)
        return
    await ws.accept()
    try:
        hello = json.loads(await ws.receive_text())
        if hello.get("type") != "hello":
            await ws.close(code=4400)
            return
        worker_id = str(hello.get("worker_id", "worker"))[:40]
        log.info("worker %s connected, models=%s", worker_id, hello.get("models"))
        await registry.serve(ws, worker_id, hello)
    except WebSocketDisconnect:
        log.info("worker disconnected")


# ---------------------------------------------------------------- classify (Context Evaluator)

def _fallback_allowed(dev: auth.DevicePrincipal) -> bool:
    """ADR-21: off unless the server enables it. A provider that may keep and train on prompts
    (data_collection != deny) gets demo devices' team-written pages only, never a real teen's."""
    return get_settings().allow_third_party_fallback and (router.openrouter.data_collection == "deny" or dev.is_demo)


@app.post("/v1/classify", response_model=ClassifyResponse, response_model_exclude_none=False)
async def classify(req: ClassifyRequest, dev: auth.DevicePrincipal = Depends(auth.device)) -> ClassifyResponse:
    slot_acquired = await _rate_limit(dev.device_id)
    try:
        _global_budget()
        t0 = time.monotonic()
        settings = {**Settings().model_dump(), **dev.settings}  # stored settings win; client age_band ignored (ADR-20)
        pr = evaluator.prepare(req, settings)
        core = await evaluator.core_verdict(pr, t0, allow_fallback=_fallback_allowed(dev))
        if "fail_closed" in core:
            return evaluator.fail_closed(req, pr.key, core["fail_closed"], t0)
        esc, help_override = escalation.check_and_fire(core, dev.device_id, pr.vault_key, req.context.repeat_visit_count,
                                                       req.context.sensitive_input.card_like_field_filled)
        return evaluator.build_response(pr, core, t0, esc, help_override)
    finally:
        if slot_acquired:
            _release_slot(dev.device_id)


# ---------------------------------------------------------------- Ask AEGIS (teen helper)

def _count(name: str) -> None:
    """Daily count only (labels and counts, never text): one row per name per UTC day."""
    day = now().date()
    with session() as s:
        if not s.execute(update(DailyCounter).where(DailyCounter.name == name, DailyCounter.day == day)
                         .values(n=DailyCounter.n + 1)).rowcount:
            s.add(DailyCounter(name=name, day=day, n=1))
        s.commit()


@app.post("/v1/ask", response_model=AskResponse)
async def ask(req: AskRequest, dev: auth.DevicePrincipal = Depends(auth.device)) -> AskResponse:
    """The question and the answer are never stored or logged (README privacy rule)."""
    s = get_settings()
    _limit("ask:" + dev.device_id, s.ask_per_min, s.ask_per_day)
    _count("ask")
    try:
        return await ask_agent.answer(req, {**Settings().model_dump(), **dev.settings})
    except WorkerUnavailable as e:
        log.warning("ask unavailable: %s", type(e).__name__)
        raise HTTPException(503, detail={"reason": "assistant_unavailable"}) from None


# ---------------------------------------------------------------- device config + settings (ADR-20)

def _etag(settings: dict) -> str:
    return hashlib.sha256(json.dumps(settings, sort_keys=True).encode()).hexdigest()[:12]


@app.get("/v1/device/config", response_model=DeviceConfig)
def device_config(dev: auth.DevicePrincipal = Depends(auth.device)) -> DeviceConfig:
    st = Settings(**dev.settings) if dev.settings else Settings()
    return DeviceConfig(age_band=st.age_band, language=st.language, allowlist_domains=st.allowlist_domains,
                        extra_blocked_categories=st.extra_blocked_categories, values_strictness=st.values_strictness,
                        agent_data_level=st.agent_data_level, policy_key=policy.policy_key(st.model_dump()),
                        config_etag=_etag(st.model_dump()) + policy.policy_version()[:4])


@app.get("/v1/settings/{device_id}", response_model=Settings)
def get_settings_for_parent(device_id: str = Depends(auth.parent_owns)) -> Settings:
    with session() as s:
        d = s.get(Device, device_id)
        return Settings(**(d.settings or {})) if d else Settings()


@app.put("/v1/settings/{device_id}")
def put_settings(body: Settings, device_id: str = Depends(auth.parent_owns)) -> dict:
    with session() as s:
        d = s.get(Device, device_id)
        assert d is not None
        old = Settings(**(d.settings or {}))
        # parents may make the values layer stricter, never looser than team defaults (brief B4.6)
        for sib in siblings(device_id):  # one child, one set of settings on every device
            x = s.get(Device, sib)
            x.settings = body.model_dump()
            x.settings_etag = _etag(x.settings)
        changed = sorted(k for k, v in body.model_dump().items() if old.model_dump().get(k) != v)
        publish(s, device_id=device_id, kind="settings_change", payload={"changed": changed}, actor="parent",
                reason="Settings changed: " + ", ".join(changed)[:150], immediate=True)
        s.commit()
    return {"ok": True, "changed": changed}


# ---------------------------------------------------------------- daily reports (Flow 2)

@app.post("/v1/reports/daily", response_model=ReportAck)
def daily_report(rep: DailyReport, bg: BackgroundTasks,
                 dev: auth.DevicePrincipal = Depends(auth.device)) -> ReportAck:
    with session() as s:
        s.merge(DailyReportRow(device_id=dev.device_id, date=rep.date, tz=rep.tz, final=rep.final,
                               report=rep.model_dump(mode="json", exclude={"schema_version"})))
        s.get(Device, dev.device_id).last_seen = now()
        s.commit()
    st = {**Settings().model_dump(), **dev.settings}
    # ADR-17: the first report after a period ends triggers that period's digest, in the background.
    # Only for a current report: a backfill of old days (browser was offline, demo seeding) writes no old digests.
    fresh = rep.date >= datetime.now(CAIRO).date() - timedelta(days=1)
    due = digest_agent.due(dev.device_id, rep.date, st["digest_periods"]) if fresh else []
    if due:
        bg.add_task(digest_agent.run_due, dev.device_id, due, st)
    if retention.due():  # ADR-30: retention runs on this event too, at most once a UTC day
        bg.add_task(retention.purge)
    return ReportAck(config_etag=_etag(st) + policy.policy_version()[:4])


# ---------------------------------------------------------------- ledger ("What My Parent Sees")

def _ledger(device_id: str) -> Ledger:
    with session() as s:
        rows = s.scalars(select(LedgerRow).where(LedgerRow.device_id.in_(siblings(device_id)))
                         .order_by(LedgerRow.ts.desc())).all()
        notes = s.scalars(select(LedgerNoteRow).where(LedgerNoteRow.entry_id.in_([r.entry_id for r in rows]))).all()
    by_entry: dict[str, list[LedgerNote]] = defaultdict(list)
    for n in notes:
        by_entry[n.entry_id].append(LedgerNote(ts=n.ts, text=n.text))
    t = now()
    out = []
    for r in rows:
        send_at = r.send_at if r.send_at.tzinfo else r.send_at.replace(tzinfo=t.tzinfo)
        out.append(LedgerEntry(entry_id=r.entry_id, ts=r.ts, kind=r.kind, send_at=send_at, payload=r.payload,
                               reason=r.reason, status="sent" if send_at <= t else "pending_send",
                               teen_notes=by_entry[r.entry_id]))
    return Ledger(entries=out)


@app.get("/v1/ledger", response_model=Ledger)
def ledger_for_device(dev: auth.DevicePrincipal = Depends(auth.device)) -> Ledger:
    return _ledger(dev.device_id)


@app.get("/v1/parent/ledger", response_model=Ledger)
def ledger_for_parent(device_id: str = Depends(auth.parent_owns)) -> Ledger:
    """Same entries, word for word, as the teen sees (brief B4.3)."""
    return _ledger(device_id)


@app.post("/v1/ledger/{entry_id}/note")
def add_note(entry_id: str, note: TeenNote, dev: auth.DevicePrincipal = Depends(auth.device)) -> dict:
    with session() as s:
        row = s.get(LedgerRow, entry_id)
        if row is None or row.device_id not in siblings(dev.device_id):
            raise HTTPException(404, "not found")
        s.add(LedgerNoteRow(entry_id=entry_id, text=Cleaner().text(note.text)))
        s.commit()
    return {"ok": True}


# ---------------------------------------------------------------- pairing (ADR-04)

_CROCKFORD = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"


@app.post("/v1/pair/start")
def pair_start(request: Request, platform: str | None = None) -> dict:
    _ip_limit(request)
    key = secrets.token_urlsafe(32)
    code = "".join(secrets.choice(_CROCKFORD) for _ in range(8))
    with session() as s:
        d = Device(key_hash=auth.key_hash(key), active=False, settings=Settings().model_dump(), teen_notice_shown=True,
                   platform=platform if platform in ("win", "linux", "mac", "android", "cros", "openbsd") else None)
        s.add(d)
        s.flush()
        exp = now() + timedelta(minutes=10)
        s.add(PairCode(code=code, device_id=d.device_id, expires_at=exp))
        s.commit()
        return {"device_id": d.device_id, "device_key": key, "code": code, "expires_at": exp.isoformat()}


@app.get("/v1/pair/status")
def pair_status(device_id: str = Depends(auth.device_any_state)) -> dict:
    with session() as s:
        d = s.get(Device, device_id)
        fam = s.get(Family, d.family_id) if d and d.family_id else None
        return {"status": "active" if d and d.active else "pending", "family": fam.display_name if fam else None}


@app.post("/v1/pair/confirm")
def pair_confirm(body: PairConfirm, request: Request, p: auth.ParentPrincipal = Depends(auth.parent)) -> dict:
    _ip_limit(request)
    code, consent = body.code, body.consent_version
    with session() as s:
        pc = s.get(PairCode, code)
        exp = pc.expires_at if pc and pc.expires_at.tzinfo else (pc.expires_at.replace(tzinfo=now().tzinfo) if pc else None)
        if pc is None or pc.used or exp <= now():
            raise HTTPException(404, "invalid or expired code")
        if s.get(Family, p.family_id) is None:
            s.add(Family(family_id=p.family_id))
        d = s.get(Device, pc.device_id)
        assert d is not None
        d.family_id, d.active, d.consented_at, d.consent_version = p.family_id, True, now(), consent
        if body.child_id is not None:  # another device for a child the parent already has: same settings, same history
            child = s.get(Child, str(body.child_id))
            if child is None or child.family_id != p.family_id:
                raise HTTPException(404, "child not found")
            same = s.scalars(select(Device).where(Device.child_id == child.child_id, Device.device_id != d.device_id)
                             .order_by(Device.created_at.desc())).first()
            if same is not None:
                d.settings, d.settings_etag = dict(same.settings or {}), same.settings_etag
        else:
            n = len(s.scalars(select(Child.child_id).where(Child.family_id == p.family_id)).all())
            child = Child(family_id=p.family_id, name=(body.child_name or "").strip() or f"Child {n + 1}")
            s.add(child)
            s.flush()
            if body.age_band:
                d.settings = {**(d.settings or {}), "age_band": body.age_band}
                d.settings_etag = _etag(d.settings)
        d.child_id = child.child_id
        pc.used = True
        publish(s, device_id=d.device_id, kind="settings_change", payload={"event": "device_paired"},
                reason="Device paired with a parent account", immediate=True, actor="parent")
        s.commit()
        return {"device_id": d.device_id, "child_id": child.child_id}


def _family_children(s, family_id: str) -> list[Child]:  # noqa: ANN001
    """Children of a family; devices paired before child profiles existed each get one, named Child 1, 2, ..."""
    kids = list(s.scalars(select(Child).where(Child.family_id == family_id).order_by(Child.created_at)))
    loose = s.scalars(select(Device).where(Device.family_id == family_id, Device.child_id.is_(None))
                      .order_by(Device.created_at)).all()
    for d in loose:
        c = Child(family_id=family_id, name=f"Child {len(kids) + 1}")
        s.add(c)
        s.flush()
        d.child_id = c.child_id
        kids.append(c)
    if loose:
        s.commit()
    return kids


def _device_json(d: Device) -> dict:
    return {"device_id": d.device_id, "active": d.active, "label": d.label, "platform": d.platform,
            "paired_at": d.consented_at.isoformat() if d.consented_at else None,
            "last_seen": d.last_seen.isoformat() if d.last_seen else None}


@app.get("/v1/children")
def list_children(p: auth.ParentPrincipal = Depends(auth.parent)) -> dict:
    """The family's children, each with its devices. `device_id` is the one to pass to the per-device endpoints:
    they all read the whole child (every device), so any of its devices works; this is the newest active one."""
    with session() as s:
        out = []
        for c in _family_children(s, p.family_id):
            devs = s.scalars(select(Device).where(Device.child_id == c.child_id).order_by(Device.created_at.desc())).all()
            if not devs:
                continue
            main = next((d for d in devs if d.active), devs[0])
            out.append({"child_id": c.child_id, "name": c.name, "device_id": main.device_id,
                        "age_band": (main.settings or {}).get("age_band", "13-15"),
                        "language": (main.settings or {}).get("language", "en"),
                        "devices": [_device_json(d) for d in devs]})
        return {"children": out}


class ChildPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=1, max_length=40)


@app.patch("/v1/children/{child_id}")
def rename_child(child_id: str, body: ChildPatch, p: auth.ParentPrincipal = Depends(auth.parent)) -> dict:
    with session() as s:
        c = s.get(Child, child_id)
        if c is None or c.family_id != p.family_id:
            raise HTTPException(404, "not found")
        c.name = body.name.strip()
        s.commit()
    return {"ok": True}


class DevicePatch(BaseModel):
    model_config = ConfigDict(extra="forbid")
    label: str | None = Field(None, max_length=40)
    child_id: str | None = None   # move this device to another child (e.g. merge a reinstall into the same child)
    active: bool | None = None    # false = retire: the browser is signed out, its history stays with the child


@app.patch("/v1/devices/{device_id}")
def update_device(body: DevicePatch, device_id: str = Depends(auth.parent_owns),
                  p: auth.ParentPrincipal = Depends(auth.parent)) -> dict:
    with session() as s:
        d = s.get(Device, device_id)
        if body.label is not None:
            d.label = body.label.strip() or None
        if body.active is False:
            d.active = False
        if body.child_id is not None and body.child_id != d.child_id:
            c = s.get(Child, body.child_id)
            if c is None or c.family_id != p.family_id:
                raise HTTPException(404, "child not found")
            old = d.child_id
            d.child_id = c.child_id
            same = s.scalars(select(Device).where(Device.child_id == c.child_id, Device.device_id != d.device_id)
                             .order_by(Device.created_at.desc())).first()
            if same is not None:  # the device takes the child's settings
                d.settings, d.settings_etag = dict(same.settings or {}), same.settings_etag
            s.flush()
            if old and not s.scalars(select(Device.device_id).where(Device.child_id == old)).first():
                s.delete(s.get(Child, old))  # the old profile is empty now
        s.commit()
    return {"ok": True}


@app.get("/v1/devices")
def list_devices(p: auth.ParentPrincipal = Depends(auth.parent)) -> dict:
    """List paired devices belonging to the signed-in parent's family."""
    with session() as s:
        rows = s.scalars(select(Device).where(Device.family_id == p.family_id).order_by(Device.created_at.desc())).all()
        return {"devices": [
            {
                "device_id": d.device_id,
                "active": d.active,
                "is_demo": d.is_demo,
                "age_band": (d.settings or {}).get("age_band", "13-15"),
                "language": (d.settings or {}).get("language", "en"),
                "consent_version": d.consent_version,
                "created_at": d.created_at.isoformat() if d.created_at else None,
                "child_id": d.child_id, "label": d.label, "platform": d.platform,
            }
            for d in rows
        ]}


# ---------------------------------------------------------------- alerts + evidence (ADR-15)

def _fernet():
    from cryptography.fernet import Fernet
    k = get_settings().evidence_key
    if not k:
        raise HTTPException(503, "evidence storage not configured")
    return Fernet(base64.urlsafe_b64encode(hashlib.sha256(k.encode()).digest()))


@app.post("/v1/vault/release")
def vault_release(body: VaultRelease, dev: auth.DevicePrincipal = Depends(auth.device)) -> dict:
    with session() as s:
        a = s.get(AlertRow, str(body.alert_id))
        if a is None or a.device_id != dev.device_id or a.vault_key != body.vault_key:
            raise HTTPException(404, "not found")
        if a.evidence_status == "released":
            return {"ok": True, "status": "released"}
        if a.evidence_status == "none":  # Digest pattern alert: built from counts, no page to release
            raise HTTPException(409, "this alert takes no evidence")
        if a.evidence_status == "expired":  # past the 30-day retention (ADR-30): no re-upload
            raise HTTPException(409, "evidence expired")
        cl = Cleaner()
        domain, _, path = body.url.partition("/")
        url = domain.lower() + cl.path("/" + path)
        snippet = cl.text(body.snippet)  # masks [email]/[card]/[phone], never rejects (ADR-15)
        query = cl.text(body.query)
        cl.report("vault_release")
        a.evidence_enc = _fernet().encrypt(json.dumps({"url": url, "snippet": snippet, "query": query}).encode())
        a.evidence_status = "released"
        shared = ["web address", "search words", "short page text"] if query else ["web address", "short page text"]
        publish(s, device_id=dev.device_id, kind="breakglass_release", immediate=True,
                payload={"alert_id": a.alert_id, "category": a.category, "shared": shared},
                reason="Evidence released to your parent for a safety alert", actor="device")
        s.commit()
    return {"ok": True, "status": "released"}


@app.get("/v1/alerts", response_model=Alerts)
def list_alerts(lang: Lang | None = None, device_id: str = Depends(auth.parent_owns)) -> Alerts:
    st = _device_settings(device_id)
    lang = lang or st["language"]  # re-rendered on read: the dashboard's language
    with session() as s:
        rows = s.scalars(select(AlertRow).where(AlertRow.device_id.in_(siblings(device_id)))
                         .order_by(AlertRow.ts.desc())).all()
        return Alerts(alerts=[Alert(alert_id=a.alert_id, ts=a.ts, category=a.category, summary_key=a.summary_key,
                                    summary=escalation.summary(a.summary_key, lang), trigger=a.trigger,
                                    evidence={"status": a.evidence_status}, audit_entry_id=a.ledger_entry_id,
                                    **escalation.advice(a.category, st["age_band"], lang))
                              for a in rows])


@app.get("/v1/alerts/{alert_id}/evidence", response_model=AlertEvidence, response_model_exclude_none=True)
def alert_evidence(alert_id: str, p: auth.ParentPrincipal = Depends(auth.parent)) -> dict:
    with session() as s:
        a = s.get(AlertRow, alert_id)
        d = s.get(Device, a.device_id) if a else None
        if a is None or d is None or d.family_id != p.family_id:
            raise HTTPException(404, "not found")
        s.add(AuditRow(device_id=a.device_id, actor="parent", action="evidence_viewed", detail={"alert_id": alert_id}))
        s.commit()
        if a.evidence_enc is None:
            return {"status": a.evidence_status}
        ev = json.loads(_fernet().decrypt(a.evidence_enc))
        return {"status": "released", "url": ev["url"], "snippet_untrusted_page_text": ev["snippet"],
                "search_query_untrusted": ev.get("query") or None}


# ---------------------------------------------------------------- stats and digest (B4.1, B4.2)

def _device_settings(device_id: str) -> dict:
    with session() as s:
        d = s.get(Device, device_id)
        return {**Settings().model_dump(), **((d.settings or {}) if d else {})}


@app.get("/v1/stats", response_model=Stats, response_model_by_alias=True)
def get_stats(period: Period = "week", date: Date | None = None,
              device_id: str = Depends(auth.parent_owns)) -> Stats:
    """Brief B4.1: numbers from stored daily reports only, with the teen's own baseline."""
    day = date or datetime.now(CAIRO).date()
    return stats_engine.compute(device_id, period, day, _device_settings(device_id)["age_band"])


@app.get("/v1/digest", response_model=Digest, response_model_by_alias=True)
def get_digest(period: Period = "week", date: Date | None = None,
               device_id: str = Depends(auth.parent_owns)) -> Digest:
    """Brief B4.2. Read only (ADR-17): the latest stored digest for that period (and date, if given)."""
    start = stats_engine.period_range(period, date)[0] if date else None
    row = digest_agent.find(device_id, period, start)
    if row is None:
        raise HTTPException(404, "no digest for this period yet")
    return digest_agent.as_digest(row)


@app.post("/v1/digest/regenerate", response_model=Digest, response_model_by_alias=True)
async def regenerate_digest(period: Period = "week", date: Date | None = None,
                            device_id: str = Depends(auth.parent_owns)) -> Digest:
    """Demo: build the digest now (the current period by default), even if one exists."""
    return await digest_agent.generate(device_id, period, date or datetime.now(CAIRO).date(),
                                       _device_settings(device_id))


# ---------------------------------------------------------------- demo reset (ADR-14)

@app.post("/v1/admin/demo-reset/{device_id}")
def demo_reset(device_id: str, _: None = Depends(auth.admin)) -> dict:
    with session() as s:
        d = s.get(Device, device_id)
        if d is None or not d.is_demo:
            raise HTTPException(404, "not a demo device")
        entry_ids = list(s.scalars(select(LedgerRow.entry_id).where(LedgerRow.device_id == device_id)))
        s.execute(delete(LedgerNoteRow).where(LedgerNoteRow.entry_id.in_(entry_ids)))
        for model in (AlertRow, LedgerRow, DailyReportRow):
            s.execute(delete(model).where(model.device_id == device_id))
        s.execute(delete(VerdictCacheRow))
        s.add(AuditRow(device_id=device_id, actor="system", action="demo_reset", detail={"id": new_id()}))
        s.commit()
    cache.clear_memory()
    # per-device rate-limit counters too; the global daily budget (ADR-23) is kept on purpose
    with _limit_lock:
        _hits.pop(device_id, None)
        _hits.pop("ask:" + device_id, None)
        for k in [k for k in _day_hits if k[0] in (device_id, "ask:" + device_id)]:
            del _day_hits[k]
    return {"ok": True}


@app.post("/v1/admin/fallback")
def set_fallback(body: FallbackToggle, _: None = Depends(auth.admin)) -> dict:
    """Demo scenario 7: switch OpenRouter off/on in this process only (no redeploy); a restart reads the env again."""
    get_settings().allow_third_party_fallback = body.enabled
    return {"openrouter": router.fallback_state()}
