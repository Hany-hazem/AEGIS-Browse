"""Fake browser (Task 4 stand-in): replays team-written pages through /v1/classify like the extension will.
    uv run python -m mocks.fake_browser [--base http://127.0.0.1:8200] [--only scam_ar] [--repeat]

Uses the local dev device key from agent/.env. Prints verdict, who decided and the end-to-end time."""
from __future__ import annotations

import argparse
import json
import os
import time
import uuid
from pathlib import Path

import httpx

HERE = Path(__file__).resolve().parent


def dev_key() -> str:
    for line in (HERE.parent / ".env").read_text().splitlines():
        if line.startswith("DEV_DEVICE_KEY="):
            return line.split("=", 1)[1].strip()
    return os.environ["DEV_DEVICE_KEY"]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="http://127.0.0.1:8200")
    ap.add_argument("--only", default="")
    ap.add_argument("--repeat", action="store_true", help="send each page twice (2nd = repeat visit)")
    a = ap.parse_args()
    headers = {"Authorization": f"Bearer {dev_key()}"}
    pages = [json.loads(x) for x in (HERE / "pages.jsonl").read_text().splitlines() if x.strip()]
    ok = 0
    with httpx.Client(base_url=a.base, timeout=20) as c:
        for p in pages:
            if a.only and p["id"] != a.only:
                continue
            for visit in range(2 if a.repeat else 1):
                page = {**p["page"], "text_total_chars": len(p["page"].get("main_text", ""))}
                body = {"schema_version": "2.1", "request_id": str(uuid.uuid4()), "page": page,
                        "context": {"repeat_visit_count": visit}}
                t = time.monotonic()
                r = c.post("/v1/classify", json=body, headers=headers)
                ms = (time.monotonic() - t) * 1000
                if r.status_code != 200:
                    print(f"{p['id']:15s} HTTP {r.status_code} {r.text[:120]}")
                    continue
                o = r.json()
                good = o["verdict"] == p["expect"]
                ok += good and visit == 0
                judges = " ".join(f"{j['model'].split('-')[0]}={j['label']}" for j in o["judges"])
                print(f"{p['id']:15s} {'OK ' if good else 'XX '} {o['verdict']:5s} {o['label']:12s} "
                      f"{','.join(o['categories']) or '-':16s} sev={o['severity']:6s} by={o['decided_by']:7s} "
                      f"reason={o['reason_code']} esc={o['escalation']['fired']} {ms:6.0f}ms  [{judges}]")
    print(f"\n{ok}/{sum(1 for p in pages if not a.only or p['id'] == a.only)} match the expected verdict")


if __name__ == "__main__":
    main()
