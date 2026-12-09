"""API guards: pairing and classify limits (ADR-04, ADR-23, ADR-31), demo reset (ADR-14), retention (ADR-30),
cache-key formula (ADR-13)."""
import uuid
from datetime import timedelta

from conftest import DEV_KEY, page_request, parent_headers

from aegis.settings import get_settings


def test_pair_start_is_limited_per_ip(client):
    ip = {"X-Forwarded-For": "6.6.6.6, 203.0.113.9"}  # first hop is caller-chosen; the last one counts
    for i in range(10):
        assert client.post("/v1/pair/start", headers={"X-Forwarded-For": f"10.0.0.{i}, 203.0.113.9"}).status_code == 200
    r = client.post("/v1/pair/start", headers=ip)
    assert r.status_code == 429 and r.json()["detail"]["reason"] == "rate_limited"
    assert client.post("/v1/pair/start", headers={"X-Forwarded-For": "203.0.113.10"}).status_code == 200


def test_pair_confirm_validates_body(client):
    code = client.post("/v1/pair/start").json()["code"]
    bad = client.post("/v1/pair/confirm", headers=parent_headers(), json={"code": code, "consent_version": "v1", "x": 1})
    assert bad.status_code == 422
    assert client.post("/v1/pair/confirm", headers=parent_headers(), json={"code": code}).status_code == 422
    ok = client.post("/v1/pair/confirm", headers=parent_headers(), json={"code": code.lower(), "consent_version": "v1"})
    assert ok.status_code == 200


def test_classify_concurrency_cap(client, fake, monkeypatch):
    from aegis.api import main
    fake(judges=("safe", "safe"))
    monkeypatch.setattr(get_settings(), "concurrent_wait_s", 0.3)
    dev = get_settings().dev_device_id
    main._inflight[dev] = 2  # two checks already running for this device and they never finish: wait, then 429
    r = client.post("/v1/classify", json=page_request(), headers=DEV_KEY)
    assert r.status_code == 429 and r.json()["detail"]["why"] == "busy" and r.headers["Retry-After"]
    main._inflight[dev] = 1
    assert client.post("/v1/classify", json=page_request(), headers=DEV_KEY).status_code == 200
    assert main._inflight[dev] == 1  # released again in the finally


def test_demo_reset_clears_device_rate_limits(client, fake, monkeypatch):
    fake(judges=("safe", "safe"))
    monkeypatch.setattr(get_settings(), "rate_per_min", 1)
    monkeypatch.setattr(get_settings(), "rate_burst_per_min", 1)
    assert client.post("/v1/classify", json=page_request(), headers=DEV_KEY).status_code == 200
    assert client.post("/v1/classify", json=page_request(), headers=DEV_KEY).status_code == 429
    admin = {"Authorization": "Bearer test-admin"}
    assert client.post(f"/v1/admin/demo-reset/{get_settings().dev_device_id}", headers=admin).status_code == 200
    assert client.post("/v1/classify", json=page_request(), headers=DEV_KEY).status_code == 200


def test_rate_limit_keys_are_swept(monkeypatch):
    from aegis.api import main
    t = [5000.0]
    monkeypatch.setattr(main.time, "monotonic", lambda: t[0])
    monkeypatch.setattr(main, "_hits", main.defaultdict(main.deque))
    monkeypatch.setattr(main, "_day_hits", main.defaultdict(int))
    monkeypatch.setattr(main, "_sweep_at", 1000)
    for i in range(1001):  # 1,001 one-off pairing callers
        main._limit(f"ip:10.0.{i // 256}.{i % 256}", 10)
    main._day_hits[("dev-old", "2000-01-01")] = 3
    t[0] += 61
    main._limit("ip:10.9.9.9", 10)  # past the threshold: the stale keys and the old day go
    assert set(main._hits) == {"ip:10.9.9.9"} and ("dev-old", "2000-01-01") not in main._day_hits
    assert main._sweep_at == 1000


def test_training_fallback_is_for_demo_devices_only(client, fake, monkeypatch):
    from aegis.agents import evaluator
    from aegis.models import router
    from aegis.store.db import Device, session
    fake(judges=("safe", "safe"))
    monkeypatch.setattr(get_settings(), "allow_third_party_fallback", True)
    seen = []
    real = evaluator.core_verdict

    async def spy(pr, t0, *, allow_fallback):
        seen.append(allow_fallback)
        return await real(pr, t0, allow_fallback=allow_fallback)
    monkeypatch.setattr(evaluator, "core_verdict", spy)
    monkeypatch.setattr(router.openrouter, "data_collection", "allow")
    client.post("/v1/classify", json=page_request(), headers=DEV_KEY)          # dev device is a demo device
    with session() as s:
        s.get(Device, get_settings().dev_device_id).is_demo = False
        s.commit()
    client.post("/v1/classify", json=page_request(path="/b"), headers=DEV_KEY)  # a real teen's device
    monkeypatch.setattr(router.openrouter, "data_collection", "deny")
    client.post("/v1/classify", json=page_request(path="/c"), headers=DEV_KEY)  # deny: any device
    assert seen == [True, False, True]


def test_admin_fallback_toggle(client, monkeypatch):
    s = get_settings()
    monkeypatch.setattr(s, "openrouter_api_key", "k")
    monkeypatch.setattr(s, "allow_third_party_fallback", True)
    admin = {"Authorization": "Bearer test-admin"}
    assert client.post("/v1/admin/fallback", json={"enabled": False}).status_code in (401, 403)
    r = client.post("/v1/admin/fallback", json={"enabled": False}, headers=admin)
    assert r.json() == {"openrouter": "disabled"} and client.get("/v1/health").json()["openrouter"] == "disabled"
    client.post("/v1/admin/fallback", json={"enabled": True}, headers=admin)
    assert client.get("/v1/health").json()["openrouter"] == "enabled"


def test_retention_purge(client):
    from aegis.store import retention
    from aegis.store.db import (AlertRow, DailyReportRow, LedgerNoteRow, LedgerRow, PairCode, VerdictCacheRow, now,
                                session)
    dev, t = get_settings().dev_device_id, now()
    old, new = t - timedelta(days=31), t - timedelta(days=1)
    old_id = str(uuid.uuid4())
    with session() as s:
        for ts, aid in ((old, old_id), (new, "a-new")):
            s.add(AlertRow(alert_id=aid, device_id=dev, ts=ts, day=ts.date(), vault_key=aid, category="scam",
                           trigger={}, summary_key="scam.repeat_visit", evidence_status="released", evidence_enc=b"x"))
        s.add(AlertRow(alert_id="a-none", device_id=dev, ts=old, day=old.date(), vault_key="n", category="scam",
                       trigger={}, summary_key="scam.digest_pattern", evidence_status="none"))
        for d in (t.date() - timedelta(days=366), t.date()):
            s.add(DailyReportRow(device_id=dev, date=d, tz="Africa/Cairo", report={}))
        s.add(LedgerRow(entry_id="d-old", device_id=dev, ts=t - timedelta(days=366), kind="digest", payload={}, reason="r"))
        s.add(LedgerRow(entry_id="al-old", device_id=dev, ts=t - timedelta(days=366), kind="alert", payload={}, reason="r"))
        s.flush()
        s.add(LedgerNoteRow(entry_id="d-old", text="note"))
        s.add(VerdictCacheRow(key_hash="k-old", verdict={}, expires_at=t - timedelta(seconds=1)))
        s.add(VerdictCacheRow(key_hash="k-new", verdict={}, expires_at=t + timedelta(hours=1)))
        s.add(PairCode(code="USED0000", device_id=dev, expires_at=t + timedelta(minutes=5), used=True))
        s.add(PairCode(code="EXPD0000", device_id=dev, expires_at=t - timedelta(minutes=1)))
        s.add(PairCode(code="LIVE0000", device_id=dev, expires_at=t + timedelta(minutes=5)))
        s.commit()
    retention.purge()
    assert not retention.due()
    with session() as s:
        a = s.get(AlertRow, old_id)
        assert a.evidence_enc is None and a.evidence_status == "expired"
        assert s.get(AlertRow, "a-new").evidence_status == "released"
        assert s.get(AlertRow, "a-none").evidence_status == "none"
        assert [r.date for r in s.query(DailyReportRow).all()] == [t.date()]
        assert s.get(LedgerRow, "d-old") is None and s.get(LedgerRow, "al-old") is not None
        assert {r.key_hash for r in s.query(VerdictCacheRow).all()} == {"k-new"}
        assert {r.code for r in s.query(PairCode).all()} == {"LIVE0000"}
    rel = client.post("/v1/vault/release", headers=DEV_KEY, json={
        "schema_version": "2.1", "alert_id": old_id, "vault_key": old_id, "url": "x.example/a", "snippet": "s"})
    assert rel.status_code == 409  # expired evidence can't be uploaded again


def test_cache_key_formula_is_pinned(monkeypatch):
    """ADR-13: the server owns the key; this pins the formula so it can't drift silently."""
    from aegis.agents import evaluator
    from aegis.contracts import ClassifyRequest, Settings
    from aegis.guardrails import policy
    monkeypatch.setattr(policy, "policy_version", lambda: "pinned")
    req = ClassifyRequest.model_validate({**page_request(domain="Example.COM.", path="/watch/123?x=1",
                                                         main_text="Hello  World 2026", text_total_chars=16)})
    p = evaluator.prepare(req, Settings().model_dump())
    assert p.key == "a88790db275dcd9dc6583511b726427d4ffc5291f5aee38b0308bf6310bb2910"


def test_version_is_public_and_points_at_both_builds(client):
    r = client.get("/v1/version")
    assert r.status_code == 200
    v = r.json()
    assert v["beta"] is True and v["latest"].count(".") == 2
    assert set(v["downloads"]) == {"windows", "linux"} and all(u.startswith("https://") for u in v["downloads"].values())


def test_pace_applies_only_while_the_ai_server_is_busy(client, fake, monkeypatch):
    from aegis.models.registry import registry
    fake(judges=("safe", "safe"))
    st = get_settings()
    monkeypatch.setattr(st, "rate_per_min", 3)
    monkeypatch.setattr(st, "rate_burst_per_min", 6)
    codes = [client.post("/v1/classify", json=page_request(), headers=DEV_KEY).status_code for _ in range(5)]
    assert codes == [200] * 5                      # idle: past the pace, under the ceiling
    monkeypatch.setattr(registry, "load", lambda: 10)
    r = client.post("/v1/classify", json=page_request(), headers=DEV_KEY)
    d = r.json()["detail"]
    assert r.status_code == 429 and d["why"] == "busy" and d["limit"] == 3 and 1 <= d["retry_after_s"] <= 61


def test_daily_limit_passes_when_ai_server_is_free(client, fake, monkeypatch):
    from aegis.models.registry import registry
    fake(judges=("safe", "safe"))
    st = get_settings()
    monkeypatch.setattr(st, "rate_per_day", 2)
    monkeypatch.setattr(st, "rate_burst_per_min", 20)
    monkeypatch.setattr(st, "rate_per_min", 20)
    # AI server is idle (load == 0): past 2/day still passes without 429
    codes = [client.post("/v1/classify", json=page_request(path=f"/p{i}"), headers=DEV_KEY).status_code for i in range(4)]
    assert codes == [200, 200, 200, 200]
    # Now AI server is busy: daily soft cap triggers a short "busy" pause so the client retries
    monkeypatch.setattr(registry, "load", lambda: st.busy_jobs)
    r = client.post("/v1/classify", json=page_request(path="/p4"), headers=DEV_KEY)
    d = r.json()["detail"]
    assert r.status_code == 429 and d["why"] == "busy" and d["limit"] == 2 and d["retry_after_s"] <= 60


def test_classify_fifo_queue_serves_burst_without_429(client, fake, monkeypatch):
    import asyncio
    import httpx
    from aegis.api import main
    from aegis.models import router
    fake(judges=("safe", "safe"))
    st = get_settings()
    monkeypatch.setattr(st, "rate_concurrent", 1)
    monkeypatch.setattr(st, "concurrent_wait_s", 5.0)
    order: list[str] = []
    real_jb = router.judge_bundle

    async def slow_jb(payload, *, deadline_s):
        order.append(payload["text"].splitlines()[0])
        await asyncio.sleep(0.15)
        return await real_jb(payload, deadline_s=deadline_s)
    monkeypatch.setattr(router, "judge_bundle", slow_jb)

    async def run_burst():
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=main.app), base_url="http://test") as ac:
            tasks = []
            for i in range(3):
                tasks.append(asyncio.create_task(
                    ac.post("/v1/classify", json=page_request(title=f"Page{i}", path=f"/b{i}"), headers=DEV_KEY)
                ))
                await asyncio.sleep(0.04)
            return await asyncio.gather(*tasks)

    responses = asyncio.run(run_burst())
    assert [r.status_code for r in responses] == [200, 200, 200]
    assert order == ["Title: Page0", "Title: Page1", "Title: Page2"]


def test_health_reports_busy_and_queue_depth(client, monkeypatch):
    from aegis.models.registry import registry
    st = get_settings()
    r = client.get("/v1/health").json()
    assert r["busy"] is False and r["queue_depth"] == 0 and r["classify_queued"] == 0
    monkeypatch.setattr(registry, "status", lambda: {"worker": "online", "models": {"q": "up"}, "queue_depth": 5, "gpu_mem_free_mb": []})
    monkeypatch.setattr(registry, "load", lambda: st.busy_jobs)
    r2 = client.get("/v1/health").json()
    assert r2["busy"] is True and r2["queue_depth"] == 5
