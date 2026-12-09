"""AEGIS worker on the AI PC (brief B8, ADR-05/06). Dials OUT to the Agent API over a WebSocket,
heartbeats every 5 s, runs jobs against the local llama-servers and the in-process injection guard.

Never logs prompts or page text: only job id, task, latency and error class.
    uv run python -m worker.main"""
from __future__ import annotations

import asyncio
import json
import logging
import os
import subprocess
import time
from pathlib import Path
from typing import Any

import httpx
import websockets

from worker import judges
from worker.injection import from_env as load_injection

log = logging.getLogger("aegis.worker")
AGENT_DIR = Path(__file__).resolve().parent.parent


def _load_env() -> None:
    """Minimal .env reader (agent/.env), so the worker needs no extra dependency."""
    f = AGENT_DIR / ".env"
    if f.exists():
        for line in f.read_text().splitlines():
            if "=" in line and not line.lstrip().startswith("#"):
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip())


_load_env()
SERVER_WS = os.environ.get("AEGIS_SERVER_WS", "ws://127.0.0.1:8200/v1/worker")
WORKER_TOKEN = os.environ.get("WORKER_TOKEN", "")
WORKER_ID = os.environ.get("WORKER_ID", "ai-pc-1")
# strata-meter (:8181) checks a per-agent API key; the judges (:8182/:8183) and the engine itself need none
LLM_API_KEY = os.environ.get("STRATA_API_KEY", "")
URLS = {
    "qwen3guard-gen-4b": os.environ.get("JUDGE1_URL", "http://127.0.0.1:8182"),
    "nemotron-3.5-cs": os.environ.get("JUDGE2_URL", "http://127.0.0.1:8183"),
    "qwen4-35b-a3b": os.environ.get("LLM_URL", "http://127.0.0.1:8181"),
}
HEARTBEAT_S = 5.0
# Render's free plan stops the server after 15 min without an inbound HTTP request; websocket frames don't count
# (measured 6 Dec 2026: restarts every 15 min with the heartbeat running). A plain GET every 10 min keeps it up.
KEEP_AWAKE_S = 600.0
HEALTH_URL = SERVER_WS.replace("ws", "http", 1).rsplit("/v1/", 1)[0] + "/v1/health"   # wss:// -> https://


class Worker:
    def __init__(self) -> None:
        self.http = httpx.AsyncClient()
        self.injection = load_injection()
        self.status: dict[str, str] = {}
        self.queue = 0

    # ---------------------------------------------------------- model status
    async def poll_models(self) -> None:
        for name, url in URLS.items():
            try:
                r = await self.http.get(f"{url}/health", timeout=2)
                self.status[name] = "up" if r.status_code == 200 else ("loading" if r.status_code == 503 else "down")
            except httpx.HTTPError:
                self.status[name] = "down"
        self.status["horizon-pig-base"] = "up" if self.injection else "down"

    @staticmethod
    def gpu_free() -> list[int]:
        try:
            out = subprocess.run(["nvidia-smi", "--query-gpu=memory.free", "--format=csv,noheader,nounits"],
                                 capture_output=True, text=True, timeout=2).stdout
            return [int(x) for x in out.split()]
        except Exception:  # noqa: BLE001
            return []

    async def warm_up(self) -> None:
        """Cold first calls measured ~10 s; warm every model before saying hello (ADR-05)."""
        await self.poll_models()
        t = time.monotonic()
        tasks = []
        if self.status.get("qwen3guard-gen-4b") == "up":
            tasks.append(judges.run_qwen3guard(self.http, URLS["qwen3guard-gen-4b"], ["Welcome to our school library."], 30))
        if self.status.get("nemotron-3.5-cs") == "up":
            tasks.append(judges.run_nemotron(self.http, URLS["nemotron-3.5-cs"], "Welcome to our school library.", [], 30))
        if self.status.get("qwen4-35b-a3b") == "up":
            tasks.append(self.generate_json({"messages": [{"role": "user", "content": "Reply with {\"ok\": true}"}],
                                             "schema": {"type": "object", "properties": {"ok": {"type": "boolean"}},
                                                        "required": ["ok"]}, "max_tokens": 10}, 60))
        await asyncio.gather(*tasks, return_exceptions=True)
        if self.injection:
            await asyncio.to_thread(self.injection.check, "warm up")
        log.info("warm-up done in %.1fs; models=%s", time.monotonic() - t, self.status)

    # ---------------------------------------------------------- tasks
    async def judge_bundle(self, p: dict[str, Any], timeout: float) -> dict[str, Any]:
        t = p.get("text")
        if t is None:  # old server format: three copies of the text
            chunks, j2_text, inj_text = p["j1_chunks"], p["j2_text"], p["injection_text"]
        else:
            n = int(p["j1_chunk_chars"])
            chunks = [t[i:i + n] for i in range(0, max(len(t), 1), n)][:int(p["j1_max_chunks"])]
            j2_text, inj_text = t[:int(p.get("j2_chars") or len(t))], t
        j1 = judges.run_qwen3guard(self.http, URLS["qwen3guard-gen-4b"], chunks, timeout)
        j2 = judges.run_nemotron(self.http, URLS["nemotron-3.5-cs"], j2_text, p.get("j2_extra_categories") or [],
                                 timeout)
        inj = (asyncio.to_thread(self.injection.check, inj_text) if self.injection
               else asyncio.sleep(0, result={"model": "horizon-pig-base", "score": 0.0, "flagged": False, "error": True}))
        r1, r2, ri = await asyncio.gather(j1, j2, inj, return_exceptions=True)
        out_j = [r if not isinstance(r, BaseException) else {"model": m, "label": "error", "native": []}
                 for r, m in ((r1, "qwen3guard-gen-4b"), (r2, "nemotron-3.5-cs"))]
        if isinstance(ri, BaseException):
            ri = {"model": "horizon-pig-base", "score": 0.0, "flagged": False, "error": True}
        return {"judges": out_j, "injection": ri}

    async def generate_json(self, p: dict[str, Any], timeout: float) -> dict[str, Any]:
        body = {"messages": p["messages"], "temperature": 0, "max_tokens": int(p.get("max_tokens", 160)),
                "response_format": {"type": "json_schema", "json_schema": {"name": "out", "schema": p["schema"]}},
                # never send reasoning_effort: llama.cpp #33743 returns HTTP 500 for Qwen4 (ADR-06)
                "chat_template_kwargs": {"enable_thinking": False}, "cache_prompt": True,
                # Strata (ADR-29): pin the static system prompt so every page reuses it (~1 s faster per call).
                # One pinned prefix per Strata engine; llama.cpp ignores the field.
                "strata_prefix": {"messages": 1}}
        hdrs = {"Authorization": f"Bearer {LLM_API_KEY}"} if LLM_API_KEY else None
        r = await self.http.post(f"{URLS['qwen4-35b-a3b']}/v1/chat/completions", json=body, headers=hdrs, timeout=timeout)
        r.raise_for_status()
        return json.loads(r.json()["choices"][0]["message"]["content"])

    async def handle(self, ws, msg: dict[str, Any]) -> None:
        job_id, task = msg.get("job_id"), msg.get("task")
        deadline = max(float(msg.get("deadline_ms", 5000)) / 1000.0, 0.1)
        t = time.monotonic()
        self.queue += 1
        try:
            if task == "judge_bundle":
                coro = self.judge_bundle(msg["payload"], deadline)
            elif task == "generate_json":
                coro = self.generate_json(msg["payload"], deadline)
            else:
                raise ValueError("unknown task")
            output = await asyncio.wait_for(coro, timeout=deadline)
            res = {"type": "result", "job_id": job_id, "ok": True, "output": output}
        except Exception as e:  # noqa: BLE001
            res = {"type": "result", "job_id": job_id, "ok": False, "error": type(e).__name__}
        finally:
            self.queue -= 1
        ms = int((time.monotonic() - t) * 1000)
        res["latency_ms"] = ms
        log.info("job %s task=%s ok=%s %dms", str(job_id)[:8], task, res["ok"], ms)
        try:
            await ws.send(json.dumps(res, ensure_ascii=False))
        except websockets.ConnectionClosed:
            pass

    async def heartbeat(self, ws) -> None:
        woke = time.monotonic()
        while True:
            await asyncio.sleep(HEARTBEAT_S)
            if time.monotonic() - woke >= KEEP_AWAKE_S:
                woke = time.monotonic()
                try:
                    await self.http.get(HEALTH_URL, timeout=10)
                except httpx.HTTPError as e:
                    log.warning("keep-awake ping failed (%s)", type(e).__name__)
            await self.poll_models()
            await ws.send(json.dumps({"type": "heartbeat", "models": self.status, "queue_depth": self.queue,
                                      "gpu_mem_free_mb": self.gpu_free()}))

    # ---------------------------------------------------------- connection loop
    async def run(self) -> None:
        if not WORKER_TOKEN:
            raise SystemExit("WORKER_TOKEN is not set (agent/.env)")
        await self.warm_up()
        backoff = 1.0
        while True:
            try:
                async with websockets.connect(SERVER_WS, additional_headers={"Authorization": f"Bearer {WORKER_TOKEN}"},
                                              max_size=256 * 1024, ping_interval=20) as ws:
                    await self.poll_models()
                    await ws.send(json.dumps({"type": "hello", "worker_id": WORKER_ID, "models": self.status,
                                              "gpu_mem_free_mb": self.gpu_free()}))
                    log.info("connected to %s", SERVER_WS)
                    backoff = 1.0
                    hb = asyncio.create_task(self.heartbeat(ws))
                    try:
                        async for raw in ws:
                            msg = json.loads(raw)
                            if msg.get("type") == "job":
                                asyncio.create_task(self.handle(ws, msg))
                    finally:
                        hb.cancel()
            except (OSError, websockets.WebSocketException) as e:
                log.warning("connection lost (%s); retry in %.0fs", type(e).__name__, backoff)
            await asyncio.sleep(backoff)
            backoff = min(backoff * 2, 30.0)


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)  # httpx logs URLs only, but keep the log quiet
    asyncio.run(Worker().run())


if __name__ == "__main__":
    main()
