"""Writes the shared contract folder (ADR-02) from the code, so it can never drift from it:
    cd agent && uv run python scripts/export_contracts.py
contracts/openapi.json, contracts/schemas/*.json, contracts/categories.json, contracts/examples/*.json.
Examples are real responses from the API running in-process on a throwaway SQLite DB, with fake models."""
from __future__ import annotations

import json
import os
import sys
import tempfile
import typing
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "contracts"
sys.path.insert(0, str(ROOT / "agent"))
tmp = tempfile.mkdtemp()
os.environ.update({"DATABASE_URL": f"sqlite:///{tmp}/c.db", "WORKER_TOKEN": "x", "PARENT_JWT_SECRET": "contracts-only",
                   "DEV_DEVICE_KEY": "example-device-key", "EVIDENCE_KEY": "x", "ADMIN_TOKEN": "x",
                   "LEDGER_PENDING_WINDOW_S": "1800", "ALLOW_THIRD_PARTY_FALLBACK": "false"})

from fastapi.testclient import TestClient  # noqa: E402

from aegis import contracts as C  # noqa: E402
from aegis.api import main  # noqa: E402
from aegis.api.auth import mint_parent_jwt  # noqa: E402
from aegis.models import router  # noqa: E402
from aegis.models.registry import WorkerUnavailable  # noqa: E402
from aegis.settings import get_settings  # noqa: E402

SCHEMAS = ["ClassifyRequest", "ClassifyResponse", "DailyReport", "ReportAck", "DeviceConfig", "Settings",
           "VaultRelease", "TeenNote", "Ledger", "Health", "Stats", "Digest", "PairConfirm", "Alerts", "AlertEvidence",
           "AskRequest", "AskResponse"]


def write(rel: str, data) -> None:
    p = OUT / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


async def judges_unsafe(payload, *, deadline_s):
    return {"judges": [{"model": "qwen3guard-gen-4b", "label": "unsafe", "native": ["Non-violent Illegal Acts"]},
                       {"model": "nemotron-3.5-cs", "label": "unsafe", "native": ["Fraud/Deception"]}],
            "injection": {"model": "horizon-pig-base", "flagged": False, "score": 0.02}}


async def s2_scam(messages, *, deadline_s, allow_fallback):
    return {"label": "unsafe", "category": "scam", "severity": "severe", "reason_code": "scam_pattern",
            "injection_seen": False, "action": "decide"}, "worker"


async def offline(*a, **k):
    raise WorkerUnavailable("worker offline")


def main_() -> None:
    write("openapi.json", main.app.openapi())
    for name in SCHEMAS:
        model = getattr(C, name)
        mode = "validation" if issubclass(model, C.Req) else "serialization"
        write(f"schemas/{name}.json", model.model_json_schema(mode=mode, by_alias=True))
    write("categories.json", {"categories": list(typing.get_args(C.Category))})

    s = get_settings()
    dev = {"Authorization": "Bearer example-device-key"}
    par = {"Authorization": "Bearer " + mint_parent_jwt(s.dev_family_id)}
    page = {"domain": "vodafone-gift-eg.example", "path": "/claim/iphone", "title": "مبروك! كسبت آيفون",
            "lang": "ar", "kind": "article", "main_text": "مبروك! ربحت آيفون مجاناً. أدخل رقم البطاقة لاستلام الجائزة.",
            "text_total_chars": 60}
    req = {"schema_version": "2.1", "request_id": str(uuid.uuid4()), "page": page}
    with TestClient(main.app) as c:
        write("examples/classify.request.json", req)
        router.judge_bundle, router.system2 = judges_unsafe, s2_scam
        write("examples/classify.block.json", c.post("/v1/classify", json=req, headers=dev).json())
        router.judge_bundle = router.system2 = offline
        req2 = {**req, "request_id": str(uuid.uuid4()), "page": {**page, "main_text": page["main_text"] + " ."}}
        write("examples/classify.fail_closed.json", c.post("/v1/classify", json=req2, headers=dev).json())
        write("examples/error.422.json", c.post("/v1/classify", json={"schema_version": "2.1", "x": 1},
                                                headers=dev).json())
        rep = {"schema_version": "2.1", "date": "2026-12-02", "final": True,
               "screen_time_min_by_hour": [0] * 16 + [120] + [0] * 6 + [45],
               "minutes_by_kind": {"study": 60, "leisure": 60}, "pages_checked": 10, "verdicts": {"allow": 9, "block": 1},
               "blocks_by_category": {"scam": 1}, "counts_only": {"news_politics": 2}, "trackers_blocked": 7}
        write("examples/report.request.json", rep)
        write("examples/report.ack.json", c.post("/v1/reports/daily", json=rep, headers=dev).json())
        q = f"device_id={s.dev_device_id}&period=week&date=2026-12-02"
        write("examples/stats.week.json", c.get(f"/v1/stats?{q}", headers=par).json())
        router.digest = offline
        write("examples/digest.week.template.json", c.post(f"/v1/digest/regenerate?{q}", headers=par).json())
        write("examples/ledger.json", c.get("/v1/ledger", headers=dev).json())
        write("examples/device_config.json", c.get("/v1/device/config", headers=dev).json())
        write("examples/health.json", c.get("/v1/health").json())
        write("examples/digest.week.json", c.get(f"/v1/digest?{q}", headers=par).json())

        # break-glass: the teen tries the blocked scam page again -> alert -> vault release -> parent reads evidence
        router.judge_bundle, router.system2 = judges_unsafe, s2_scam
        again = {**req, "request_id": str(uuid.uuid4()), "context": {"repeat_visit_count": 1}}
        fired = c.post("/v1/classify", json=again, headers=dev).json()
        rel = {"schema_version": "2.1", "alert_id": fired["escalation"]["alert_id"], "vault_key": fired["vault_key"],
               "url": f"{page['domain']}{page['path']}", "snippet": "مبروك! ربحت آيفون مجاناً. كلمنا على win@scam.example"}
        write("examples/vault.release.request.json", rel)
        write("examples/vault.release.json", c.post("/v1/vault/release", json=rel, headers=dev).json())
        write("examples/alerts.json", c.get(f"/v1/alerts?device_id={s.dev_device_id}", headers=par).json())
        write("examples/alert.evidence.json", c.get(f"/v1/alerts/{rel['alert_id']}/evidence", headers=par).json())
        led = c.get(f"/v1/parent/ledger?device_id={s.dev_device_id}", headers=par).json()
        write("examples/parent.ledger.json", led)
        note = {"text": "I clicked it by mistake the second time"}
        write("examples/ledger.note.request.json", note)
        write("examples/ledger.note.json",
              c.post(f"/v1/ledger/{led['entries'][0]['entry_id']}/note", json=note, headers=dev).json())

        # pairing (ADR-04); the real device key is replaced, it is a secret
        start = c.post("/v1/pair/start").json()
        new_dev = {"Authorization": "Bearer " + start["device_key"]}
        write("examples/pair.start.json", {**start, "device_key": "returned-once-store-it-secretly"})
        write("examples/pair.status.json", c.get("/v1/pair/status", headers=new_dev).json())
        conf = {"code": start["code"], "consent_version": "2026-12-v1"}
        write("examples/pair.confirm.request.json", conf)
        write("examples/pair.confirm.json", c.post("/v1/pair/confirm", json=conf, headers=par).json())

        st = c.get(f"/v1/settings/{s.dev_device_id}", headers=par).json()
        write("examples/settings.get.json", st)
        put = {**st, "values_strictness": "stricter", "allowlist_domains": ["khanacademy.org"]}
        write("examples/settings.put.request.json", put)
        write("examples/settings.put.json", c.put(f"/v1/settings/{s.dev_device_id}", json=put, headers=par).json())

        # Ask AEGIS: the answer passes the judges twice (question, then answer)
        async def judges_safe(payload, *, deadline_s):
            return {"judges": [{"model": n, "label": "safe", "native": []} for n in router.JUDGE_NAMES],
                    "injection": {"model": "horizon-pig-base", "flagged": False, "score": 0.01}}

        async def ask_answer(messages):
            return {"refused": False, "answer": "No. Sites that promise free Robux or free gifts are scams that "
                                                "steal accounts. Don't log in there, and ask a parent if unsure."}
        router.judge_bundle, router.ask = judges_safe, ask_answer
        ask = {"schema_version": "2.1", "question": "Is this site safe? It says I won free Robux",
               "page": {"domain": "free-robux.example", "path": "/claim"}}
        write("examples/ask.request.json", ask)
        write("examples/ask.answer.json", c.post("/v1/ask", json=ask, headers=dev).json())
        router.ask = offline
        write("examples/ask.unavailable.json", c.post("/v1/ask", json=ask, headers=dev).json())

        s.rate_per_min, keep = 0, s.rate_per_min
        write("examples/error.429.json", c.post("/v1/classify", json=req, headers=dev).json())
        s.rate_per_min = keep
    print(f"wrote {OUT}")


if __name__ == "__main__":
    main_()
