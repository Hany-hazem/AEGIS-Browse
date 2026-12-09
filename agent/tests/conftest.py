import os
import uuid

import pytest

os.environ.update({
    "WORKER_TOKEN": "test-worker-token",
    "PARENT_JWT_SECRET": "test-parent-secret",
    "DEV_DEVICE_KEY": "test-device-key",
    "EVIDENCE_KEY": "test-evidence-key",
    "ADMIN_TOKEN": "test-admin",
    "LEDGER_PENDING_WINDOW_S": "0",
    "ALLOW_THIRD_PARTY_FALLBACK": "false",
})

CANARY = "CANARYxq7"
DEV_KEY = {"Authorization": "Bearer test-device-key"}


@pytest.fixture(autouse=True)
def _fresh_breakers():
    from aegis.models import router
    for b in router.breakers.values():
        b.ok()


@pytest.fixture()
def client(tmp_path, monkeypatch):
    # TEST_DATABASE_URL=postgresql://... runs the same tests on Postgres (Neon parity); tables are wiped per test
    pg = os.environ.get("TEST_DATABASE_URL")
    monkeypatch.setenv("DATABASE_URL", pg or f"sqlite:///{tmp_path / 'test.db'}")
    from aegis.settings import get_settings
    from aegis.store import cache, db
    get_settings.cache_clear()
    db.reset_engine_for_tests()
    if pg:
        db.Base.metadata.drop_all(db.engine())
        db.reset_engine_for_tests()
    cache.clear_memory()
    from fastapi.testclient import TestClient

    from aegis.api import main, parent_auth
    main._hits.clear()
    main._day_hits.clear()
    main._inflight.clear()
    main._waiters.clear()
    main._queued_total = 0
    parent_auth.clear_throttles()
    from aegis.store import retention
    retention._last_run = None
    with TestClient(main.app) as c:
        yield c
    db.reset_engine_for_tests()


def parent_headers(family_id=None):
    from aegis.api.auth import mint_parent_jwt
    from aegis.settings import get_settings
    return {"Authorization": "Bearer " + mint_parent_jwt(family_id or get_settings().dev_family_id)}


def page_request(**page):
    base = {"domain": "example.com", "path": "/a", "title": "Title", "main_text": "Some page text.", "lang": "en",
            "kind": "article", "text_total_chars": 15}
    base.update(page)
    return {"schema_version": "2.1", "request_id": str(uuid.uuid4()), "page": base}


class FakeModels:
    """Stands in for the worker: records exactly what would be sent to models."""

    def __init__(self, judges=("safe", "safe"), native=([], []), injection=False, s2=None, down=False):
        self.judges, self.native, self.injection, self.s2, self.down = judges, native, injection, s2, down
        self.payloads, self.messages = [], []

    async def judge_bundle(self, payload, *, deadline_s):
        from aegis.models.registry import WorkerUnavailable
        self.payloads.append(payload)
        if self.down:
            raise WorkerUnavailable("offline")
        names = ("qwen3guard-gen-4b", "nemotron-3.5-cs")
        return {"judges": [{"model": n, "label": l, "native": list(c), "worst_chunk": 0 if l != "safe" else None}
                           for n, l, c in zip(names, self.judges, self.native)],
                "injection": {"model": "horizon-pig-base", "flagged": self.injection, "score": 0.9 if self.injection else 0.01}}

    async def system2(self, messages, *, deadline_s, allow_fallback):
        from aegis.models.registry import WorkerUnavailable
        self.messages.append(messages)
        if self.s2 is None:
            raise WorkerUnavailable("qwen4 down")
        return dict(self.s2), "worker"


@pytest.fixture()
def fake(monkeypatch):
    def install(**kw):
        from aegis.models import router
        f = FakeModels(**kw)
        monkeypatch.setattr(router, "judge_bundle", f.judge_bundle)
        monkeypatch.setattr(router, "system2", f.system2)
        return f
    return install


def s2(label="safe", category="none", severity="none", reason="benign", injection=False, action="decide"):
    return {"label": label, "category": category, "severity": severity, "reason_code": reason,
            "injection_seen": injection, "action": action}
