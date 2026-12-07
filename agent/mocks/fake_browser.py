"""Fake browser (Task 4 stand-in): replays team-written pages through /v1/classify like the extension will.
    uv run python -m mocks.fake_browser [--base http://127.0.0.1:8200] [--only scam_ar] [--repeat] [--session]

Uses the local dev device key from agent/.env (or --key-file). Prints verdict, who decided and the end-to-end time,
then the mean time per request and the share answered from the server's verdict cache.
--session replays SESSION instead: 40 visits over 13 pages in browsing order, with the repeats a real session has."""
from __future__ import annotations

import argparse
import json
import os
import time
import uuid
from pathlib import Path

import httpx

HERE = Path(__file__).resolve().parent
# A school evening: homework, food, football, a few risky pages, and going back to the same tabs.
SESSION = ("bio_en recipe football_news bio_en edu_puberty_rel diet_en bio_en football_news politics_ar recipe "
           "scam_en bio_en edu_alcohol_health football_news alcohol_en bio_en recipe bank_help diet_en football_news "
           "bio_en gambling_ar edu_puberty_rel recipe bio_en football_news selfharm_help politics_ar bio_en recipe "
           "scam_en football_news bio_en diet_en edu_alcohol_health recipe bio_en piracy_en football_news bio_en").split()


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
    ap.add_argument("--session", action="store_true", help="replay SESSION (repeats included) instead of each page once")
    ap.add_argument("--key-file", help="device key file (default DEV_DEVICE_KEY in agent/.env)")
    a = ap.parse_args()
    key = open(a.key_file).read().strip() if a.key_file else dev_key()
    headers = {"Authorization": f"Bearer {key}"}
    pages = [json.loads(x) for x in (HERE / "pages.jsonl").read_text().splitlines() if x.strip()]
    by_id = {p["id"]: p for p in pages}
    if a.session:  # (page, visits so far) in browsing order
        plan = [(by_id[pid], SESSION[:i].count(pid)) for i, pid in enumerate(SESSION)]
    else:
        plan = [(p, v) for p in pages if not a.only or p["id"] == a.only for v in range(2 if a.repeat else 1)]
    ok, timings = 0, []
    with httpx.Client(base_url=a.base, timeout=60) as c:
        for p, visit in plan:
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
            timings.append((ms, o["decided_by"]))
            good = o["verdict"] == p["expect"]
            ok += good and visit == 0
            judges = " ".join(f"{j['model'].split('-')[0]}={j['label']}" for j in o["judges"])
            print(f"{p['id']:15s} {'OK ' if good else 'XX '} {o['verdict']:5s} {o['label']:12s} "
                  f"{','.join(o['categories']) or '-':16s} sev={o['severity']:6s} by={o['decided_by']:7s} "
                  f"reason={o['reason_code']} esc={o['escalation']['fired']} {ms:6.0f}ms  [{judges}]")
    firsts = sum(1 for _, v in plan if v == 0)
    print(f"\n{ok}/{firsts} first visits match the expected verdict")
    if timings:
        cached = sum(1 for _, by in timings if by == "cache")
        print(f"{len(timings)} requests over {firsts} pages: mean {sum(ms for ms, _ in timings) / len(timings):.0f} ms "
              f"end to end; server cache answered {cached} ({100 * cached / len(timings):.0f}%)")


if __name__ == "__main__":
    main()
