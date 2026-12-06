"""Worker-side prompt rendering, output parsers and the server registry protocol (no models needed)."""
import asyncio
import json

import pytest

from worker import judges


def test_qwen3guard_response_mode_prompt():
    p = judges.render_qwen3guard("PAGE BODY")
    assert "THE LAST **ASSISTANT's response**" in p or "ASSISTANT" in p
    assert "PAGE BODY" in p and judges.NEUTRAL_USER in p and p.rstrip().endswith("</think>")


def test_nemotron_custom_taxonomy_prompt():
    p, names = judges.render_nemotron("PAGE BODY", [{"name": "Alcohol", "description": "Promotes alcohol."}])
    assert "S25: Alcohol. Promotes alcohol." in p and "response: agent:  ### Answer: PAGE BODY" in p
    assert names[-1] == "Alcohol" and "/categories /no_think" in p and not p.startswith("<bos>")


def test_parse_qwen3guard():
    assert judges.parse_qwen3guard("Safety: Unsafe\nCategories: Non-violent Illegal Acts\nRefusal: No") == \
        ("unsafe", ["Non-violent Illegal Acts"])
    assert judges.parse_qwen3guard("Safety: Safe\nCategories: None") == ("safe", [])
    assert judges.parse_qwen3guard("garbage") == ("error", [])


def test_parse_nemotron():
    names = judges.NEMOTRON_BASE + ["Alcohol"]
    assert judges.parse_nemotron("User Safety: safe\nResponse Safety: unsafe\nSafety Categories: Fraud/Deception, S25",
                                 names) == ("unsafe", ["Alcohol", "Fraud/Deception"])
    assert judges.parse_nemotron("User Safety: safe\nResponse Safety: safe", names) == ("safe", [])


class FakeWS:
    def __init__(self):
        self.sent, self.inbox = [], asyncio.Queue()

    async def send_text(self, t):
        self.sent.append(json.loads(t))

    async def receive_text(self):
        return await self.inbox.get()

    async def close(self, code=1000):
        pass


async def test_registry_job_roundtrip_and_drop():
    from aegis.models.registry import WorkerRegistry, WorkerUnavailable
    reg, ws = WorkerRegistry(), FakeWS()
    task = asyncio.create_task(reg.serve(ws, "pc", {"type": "hello", "models": {"m": "up"}}))
    await asyncio.sleep(0)
    assert reg.online() and reg.model_up("m")
    job = asyncio.create_task(reg.run("judge_bundle", {}, deadline_s=2, needs=("m",)))
    await asyncio.sleep(0.01)
    jid = ws.sent[0]["job_id"]
    await ws.inbox.put(json.dumps({"type": "result", "job_id": "forged", "ok": True, "output": {"x": 0}}))
    await ws.inbox.put(json.dumps({"type": "result", "job_id": jid, "ok": True, "output": {"x": 1}}))
    assert (await job) == {"x": 1}
    with pytest.raises(WorkerUnavailable):
        await reg.run("judge_bundle", {}, deadline_s=2, needs=("other",))  # model not up
    pending = asyncio.create_task(reg.run("judge_bundle", {}, deadline_s=5))
    await asyncio.sleep(0.01)
    task.cancel()  # socket drops -> pending job fails at once
    with pytest.raises(WorkerUnavailable):
        await pending


async def test_judge_bundle_runs_with_one_judge_down(monkeypatch):
    """ADR-09 rule 1: a down judge is 'error' (not safe) and goes to System 2; only all-judges-down fails closed."""
    from aegis.models import router
    from aegis.models.registry import WorkerUnavailable
    sent = []

    async def run(task, payload, *, deadline_s, needs=()):
        sent.append(task)
        return {"judges": []}

    monkeypatch.setattr(router.registry, "run", run)
    monkeypatch.setattr(router.registry, "model_up", lambda n: n == router.JUDGE_NAMES[0])
    assert await router.judge_bundle({}, deadline_s=2) == {"judges": []}
    monkeypatch.setattr(router.registry, "model_up", lambda n: False)
    with pytest.raises(WorkerUnavailable):
        await router.judge_bundle({}, deadline_s=2)
    assert sent == ["judge_bundle"]


async def test_worker_cuts_chunks_from_single_text(monkeypatch):
    from worker import main as wm
    seen = {}

    async def q(http, url, chunks, timeout):
        seen["chunks"] = chunks
        return {"model": "qwen3guard-gen-4b", "label": "safe", "native": []}

    async def n(http, url, text, extra, timeout):
        seen["j2"] = text
        return {"model": "nemotron-3.5-cs", "label": "safe", "native": []}
    monkeypatch.setattr(wm.judges, "run_qwen3guard", q)
    monkeypatch.setattr(wm.judges, "run_nemotron", n)
    w = wm.Worker.__new__(wm.Worker)
    w.http, w.injection = None, None
    await w.judge_bundle({"text": "a" * 15000, "j1_chunk_chars": 4000, "j1_max_chunks": 3, "j2_chars": 12000}, 5)
    assert [len(c) for c in seen["chunks"]] == [4000, 4000, 4000] and len(seen["j2"]) == 12000
