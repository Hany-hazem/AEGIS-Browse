"""Measure, locally, every byte the Agent API would send OUT of Render (the only traffic Render bills).

    docker run -d --rm --name aegis-pg -e POSTGRES_PASSWORD=pg -p 55432:5432 postgres:17-alpine
    uv run python scripts/traffic_meter.py [--idle-s 60] [--stress 500]

Byte-counting TCP proxies sit on the three links Render would carry:
  browser/dashboard -> API   (Render egress = bytes API -> client)
  AI-PC worker      -> API   (Render egress = jobs + pongs API -> worker)
  API               -> Neon  (Render egress = queries API -> Postgres)
A fake worker answers jobs instantly; its answers pick the path (judges only / System 2 / read_more).
Counts are plaintext TCP payload: TLS and TCP/IP overhead are added in the report (see docs/measurements.md)."""
from __future__ import annotations

import argparse
import asyncio
import json
import os
import random
import socket
import subprocess
import sys
import time
import uuid
from pathlib import Path

import httpx
import websockets

AGENT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(AGENT))
from aegis.models.router import INJECTION_NAME, JUDGE_NAMES, LLM_NAME  # noqa: E402

PG = os.environ.get("METER_PG", "postgresql://postgres:pg@127.0.0.1:55432/postgres")
KEY, WTOKEN, ADMIN = "meter-device-key", "meter-worker-token", "meter-admin"


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class Link:
    """TCP proxy counting bytes each way. up = client->server, down = server->client."""

    def __init__(self, target_port: int):
        self.target, self.port, self.up, self.down = target_port, free_port(), 0, 0

    async def start(self) -> None:
        await asyncio.start_server(self._conn, "127.0.0.1", self.port)

    async def _conn(self, cr, cw) -> None:
        try:
            sr, sw = await asyncio.open_connection("127.0.0.1", self.target)
        except OSError:  # server not up yet (startup polling)
            cw.close()
            return

        async def pipe(r, w, up: bool):
            try:
                while data := await r.read(65536):
                    if up:
                        self.up += len(data)
                    else:
                        self.down += len(data)
                    w.write(data)
                    await w.drain()
            except (ConnectionError, OSError):
                pass
            finally:
                w.close()

        await asyncio.gather(pipe(cr, sw, True), pipe(sr, cw, False))

    def snap(self) -> tuple[int, int]:
        return self.up, self.down


# ------------------------------------------------------------------ fake worker
MODE = {"judges": "safe", "s2_action": "decide"}


async def fake_worker(port: int, compress: bool) -> None:
    models = {n: "up" for n in (*JUDGE_NAMES, LLM_NAME, INJECTION_NAME)}
    async with websockets.connect(f"ws://127.0.0.1:{port}/v1/worker", ping_interval=20, max_size=None,
                                  compression="deflate" if compress else None,
                                  additional_headers={"Authorization": f"Bearer {WTOKEN}"}) as ws:
        await ws.send(json.dumps({"type": "hello", "worker_id": "meter", "models": models, "gpu_mem_free_mb": [9000]}))

        async def beat():
            while True:
                await asyncio.sleep(5)
                await ws.send(json.dumps({"type": "heartbeat", "models": models, "queue_depth": 0,
                                          "gpu_mem_free_mb": [9000]}))

        hb = asyncio.create_task(beat())
        try:
            async for raw in ws:
                m = json.loads(raw)
                if m.get("type") != "job":
                    continue
                if m["task"] == "judge_bundle":
                    lab = MODE["judges"]
                    out = {"judges": [{"model": n, "label": lab, "native": [] if lab == "safe" else ["Fraud/Deception"],
                                       "worst_chunk": 0} for n in JUDGE_NAMES],
                           "injection": {"model": INJECTION_NAME, "score": 0.01, "flagged": False}}
                else:  # generate_json: System 2 or digest
                    out = {"label": "unsafe", "category": "scam", "severity": "high", "reason_code": "scam_pattern",
                           "injection_seen": False, "action": MODE["s2_action"]}
                    if "Digest" in json.dumps(m["payload"]["messages"])[:4000]:
                        out = {"signals": [], "sentences": ["A calm week."]}
                await ws.send(json.dumps({"type": "result", "job_id": m["job_id"], "ok": True, "output": out}))
        finally:
            hb.cancel()


# ------------------------------------------------------------------ pages
# Real, varied text so websocket compression behaves like on real pages (repeated text compresses ~100x).
_tw = (AGENT / "eval/datasets/osact2020/OSACT2020-sharedTask-train.txt").read_text().splitlines()
AR = " ".join(line.split("\t")[0].replace("@USER", "").replace("RT :", "") for line in _tw)  # Egyptian tweets
RNG = random.Random(7)


def text(n: int) -> str:
    i = RNG.randrange(0, len(AR) - n - 1)
    return AR[i:i + n]


def make_page(chars: int, heads: int, alts: int, head_len: int = 80, alt_len: int = 60, uniq: str = "") -> dict:
    return {"domain": f"news-{uniq or 'x'}.example", "path": f"/a/{uniq}", "title": text(120),
            "meta_description": text(300), "headings": [text(head_len) for _ in range(heads)],
            "main_text": text(chars), "img_alt": [text(alt_len) for _ in range(alts)],
            "lang": "ar", "text_total_chars": chars, "kind": "article"}


SCENARIOS = {
    # name: (page kwargs, judges label, System 2 action, send twice -> 2nd is a cache hit)
    "best: short safe page (1.5k chars)": (dict(chars=1500, heads=3, alts=2), "safe", "decide"),
    "best: cache hit (same page again)": (dict(chars=5000, heads=8, alts=10), "safe", "decide"),
    "avg: article 5k chars, judges safe": (dict(chars=5000, heads=8, alts=10), "safe", "decide"),
    "avg: article 5k chars, System 2": (dict(chars=5000, heads=8, alts=10), "unsafe", "decide"),
    "worst: 12k chars, System 2 + read_more": (dict(chars=12000, heads=50, alts=100, head_len=300, alt_len=300),
                                                "unsafe", "read_more"),
    "abuse: 50 headings + 100 alts x 20k chars": (dict(chars=12000, heads=50, alts=100, head_len=20000,
                                                       alt_len=20000), "unsafe", "read_more"),
}


async def run(a) -> None:
    os.environ["DATABASE_URL"] = PG  # start from empty tables (pytest on Postgres leaves its own dev device)
    from aegis.settings import get_settings
    from aegis.store import db as dbm
    get_settings.cache_clear()
    dbm.Base.metadata.drop_all(dbm.engine())
    dbm.reset_engine_for_tests()
    api_port = free_port()
    db = Link(int(PG.rsplit(":", 1)[1].split("/")[0]))
    await db.start()
    env = {**os.environ, "DATABASE_URL": PG.replace(PG.rsplit("@", 1)[1].split("/")[0], f"127.0.0.1:{db.port}"),
           "DEV_DEVICE_KEY": KEY, "WORKER_TOKEN": WTOKEN, "ADMIN_TOKEN": ADMIN, "PARENT_JWT_SECRET": "m",
           "EVIDENCE_KEY": "m", "LEDGER_PENDING_WINDOW_S": "0", "ALLOW_THIRD_PARTY_FALLBACK": "false",
           "RATE_PER_MIN": "100000", "RATE_PER_DAY": "1000000"}
    srv = subprocess.Popen([sys.executable, "-m", "uvicorn", "aegis.api.main:app", "--port", str(api_port),
                            "--workers", "1", "--no-access-log", "--log-level", "warning"], cwd=AGENT, env=env)
    api, wsl = Link(api_port), Link(api_port)
    await api.start()
    await wsl.start()
    try:
        async with httpx.AsyncClient(base_url=f"http://127.0.0.1:{api.port}", timeout=30,
                                     headers={"Authorization": f"Bearer {KEY}"}) as c:
            for _ in range(50):
                try:
                    if (await c.get("/v1/health")).status_code == 200:
                        break
                except httpx.HTTPError:
                    pass
                await asyncio.sleep(0.2)
            wtask = asyncio.create_task(fake_worker(wsl.port, not a.no_compress))
            await asyncio.sleep(1)
            await c.post(f"/v1/admin/demo-reset/{env.get('DEV_DEVICE_ID', '00000000-0000-4000-8000-0000000000d1')}",
                         headers={"Authorization": f"Bearer {ADMIN}"})

            async def classify(page: dict) -> dict:
                body = {"schema_version": "2.1", "request_id": str(uuid.uuid4()), "page": page}
                r = await c.post("/v1/classify", json=body)
                return {"status": r.status_code, "req_bytes": len(r.request.content), **(r.json() if r.status_code == 200 else {})}

            def delta(f):
                async def go():
                    b = (api.snap(), wsl.snap(), db.snap())
                    res = await f()
                    await asyncio.sleep(0.3)  # let the cache write land
                    e = (api.snap(), wsl.snap(), db.snap())
                    return res, {"to_browser": e[0][1] - b[0][1], "to_worker": e[1][1] - b[1][1],
                                 "to_db": e[2][0] - b[2][0], "from_browser": e[0][0] - b[0][0]}
                return go()

            rows = {}
            print(f"\n{'scenario':44s} {'to browser':>11s} {'to worker':>10s} {'to Neon':>9s} {'= egress':>9s}  "
                  f"(request in)  verdict/by")
            for i, (name, (kw, lab, act)) in enumerate(SCENARIOS.items()):
                MODE.update(judges=lab, s2_action=act)
                page = make_page(uniq=f"s{i}", **kw)
                if "cache hit" in name:
                    await classify(page)
                res, d = await delta(lambda: classify(page))
                eg = d["to_browser"] + d["to_worker"] + d["to_db"]
                rows[name] = eg
                print(f"{name:44s} {d['to_browser']:11,d} {d['to_worker']:10,d} {d['to_db']:9,d} {eg:9,d}  "
                      f"({d['from_browser']:,d})  {res.get('status')} {res.get('verdict', '-')}/{res.get('decided_by', '-')}")

            # parent dashboard refresh (Task 2 will call these) — with a minted parent token
            sys.path.insert(0, str(AGENT / "tests"))
            from aegis.settings import get_settings
            os.environ.update(PARENT_JWT_SECRET="m")
            get_settings.cache_clear()
            from aegis.api.auth import mint_parent_jwt
            fam, dev = "00000000-0000-4000-8000-000000000001", "00000000-0000-4000-8000-0000000000d1"
            ph = {"Authorization": f"Bearer {mint_parent_jwt(fam)}"}

            async def dashboard():
                for p in ("/v1/stats", "/v1/digest", "/v1/parent/ledger", "/v1/alerts"):
                    await c.get(p, params={"device_id": dev}, headers=ph)
            _, d = await delta(dashboard)
            dash = d["to_browser"] + d["to_db"]
            print(f"{'dashboard refresh (stats+digest+ledger+alerts)':44s} {d['to_browser']:11,d} {0:10,d} "
                  f"{d['to_db']:9,d} {dash:9,d}")

            # idle: worker connected, heartbeats every 5 s, websocket ping every 20 s
            b = wsl.snap()
            await asyncio.sleep(a.idle_s)
            idle_down = wsl.snap()[1] - b[1]
            print(f"\nidle worker link for {a.idle_s}s: {idle_down} B to worker "
                  f"-> {idle_down / a.idle_s * 86400 * 31 / 1e6:.2f} MB/month (payload only)")

            # stress: N unique average pages back to back, half needing System 2
            if a.stress:
                b = (api.snap(), wsl.snap(), db.snap())
                t = time.monotonic()
                ok = 0
                for k in range(a.stress):
                    MODE.update(judges="unsafe" if k % 2 else "safe", s2_action="decide")
                    r = await classify(make_page(5000, 8, 10, uniq=f"st{k}"))
                    ok += r["status"] == 200
                await asyncio.sleep(0.5)
                e = (api.snap(), wsl.snap(), db.snap())
                tot = (e[0][1] - b[0][1]) + (e[1][1] - b[1][1]) + (e[2][0] - b[2][0])
                print(f"stress: {a.stress} unique 5k-char pages (50% System 2) in {time.monotonic() - t:.1f}s, "
                      f"{ok} OK -> {tot:,d} B egress = {tot / a.stress:,.0f} B/page")
            wtask.cancel()
    finally:
        srv.terminate()
        srv.wait(5)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--idle-s", type=int, default=60)
    ap.add_argument("--stress", type=int, default=0)
    ap.add_argument("--no-compress", action="store_true", help="worker socket without permessage-deflate")
    asyncio.run(run(ap.parse_args()))


if __name__ == "__main__":
    main()
