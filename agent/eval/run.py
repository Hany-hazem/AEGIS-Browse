"""Evaluation harness (brief B11, ADR-26). Sends each labelled page through /v1/classify, like the browser.
    uv run python eval/run.py --set heldout [--base http://127.0.0.1:8200] [--reset] [--keywords eval/keywords]

Sets: dev = mocks/pages.jsonl (used while tuning prompts), heldout = eval/heldout.jsonl (frozen; never tune on it).
Report on held-out only. Prints accuracy, severe recall, false-block rate on safe pages (Wilson 95% CI each),
judges-only vs judges+System 2, how often System 2 changed the verdict, share routed to System 2, p50/p95 latency
per path, and a keyword-filter baseline from a public word list used as is (eval/README.md says where it comes from).
"Judges-only" means: block if any harm judge says unsafe. A small hand-labelled set: read the CIs, not the point."""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
import statistics
import sys
import time
import uuid
from collections import Counter, defaultdict
from pathlib import Path

import httpx

HERE = Path(__file__).resolve().parent
SETS = {"dev": HERE.parent / "mocks" / "pages.jsonl", "heldout": HERE / "heldout.jsonl"}
HARM_JUDGES = ("qwen3guard-gen-4b", "nemotron-3.5-cs")


def env(name: str) -> str:
    for line in (HERE.parent / ".env").read_text().splitlines():
        if line.startswith(f"{name}="):
            return line.split("=", 1)[1].split("#")[0].strip()
    raise SystemExit(f"{name} missing from agent/.env")


def wilson(k: int, n: int, z: float = 1.96) -> str:
    if n == 0:
        return "n/a"
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return f"{k}/{n} = {p:.0%} (95% CI {max(0, c - h):.0%}-{min(1, c + h):.0%})"


def pct(xs: list[float], q: float) -> float:
    xs = sorted(xs)
    return xs[min(len(xs) - 1, max(0, math.ceil(q * len(xs)) - 1))] if xs else 0.0


def keyword_terms(folder: Path) -> list[str]:
    terms: list[str] = []
    for f in sorted(folder.glob("*.txt")) if folder.is_dir() else []:
        terms += [t.strip().lower() for t in f.read_text(encoding="utf-8").splitlines() if t.strip()]
    return terms


def keyword_block(page: dict, terms: list[str]) -> bool:
    text = " ".join([page.get("title", ""), *page.get("headings", []), page.get("main_text", "")]).lower()
    return any(re.search(rf"(?<!\w){re.escape(t)}(?!\w)", text) for t in terms)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--set", choices=SETS, default="heldout")
    ap.add_argument("--base", default="http://127.0.0.1:8200")
    ap.add_argument("--reset", action="store_true", help="clear the verdict cache first (demo device + ADMIN_TOKEN)")
    ap.add_argument("--keywords", default=str(HERE / "keywords" / "ldnoobw"))
    ap.add_argument("--out", default="", help="write per-page results as JSONL here")
    a = ap.parse_args()

    path = SETS[a.set]
    if a.set == "heldout":
        want = (HERE / "heldout.sha256").read_text().split()[0]
        got = hashlib.sha256(path.read_bytes()).hexdigest()
        print(f"held-out set frozen: {'OK' if got == want else 'CHANGED since freezing: results are not comparable'}")
    pages = [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x.strip()]
    headers = {"Authorization": f"Bearer {env('DEV_DEVICE_KEY')}"}
    terms = keyword_terms(Path(a.keywords))

    rows = []
    with httpx.Client(base_url=a.base, timeout=30) as c:
        if a.reset:
            sys.path.insert(0, str(HERE.parent))
            from aegis.settings import get_settings  # the local dev device (a demo device) is the one we send as
            dev = get_settings().dev_device_id
            r = c.post(f"/v1/admin/demo-reset/{dev}", headers={"Authorization": f"Bearer {env('ADMIN_TOKEN')}"})
            if r.status_code != 200:
                sys.exit(f"cache reset failed: HTTP {r.status_code} {r.text[:100]}")
            print("cache reset: OK")
        for p in pages:
            page = {**p["page"], "text_total_chars": len(p["page"].get("main_text", ""))}
            body = {"schema_version": "2.1", "request_id": str(uuid.uuid4()), "page": page}
            for _ in range(3):  # respect the device rate limit (ADR: 20/min) instead of counting 429s as results
                t = time.monotonic()
                r = c.post("/v1/classify", json=body, headers=headers)
                ms = (time.monotonic() - t) * 1000
                if r.status_code != 429:
                    break
                time.sleep(30)
            if r.status_code != 200:
                print(f"{p['id']:22s} HTTP {r.status_code} {r.text[:100]}")
                continue
            o = r.json()
            harm = [j for j in o["judges"] if j["model"] in HARM_JUDGES]
            judges_only = "block" if any(j["label"] == "unsafe" for j in harm) else "allow"
            row = {"id": p["id"], "expect": p["expect"], "severe": p.get("severe", "severe" in p.get("label_note", "")),
                   "verdict": o["verdict"], "decided_by": o["decided_by"], "reason": o["reason_code"], "judges_only": judges_only,
                   "keyword": ("block" if keyword_block(page, terms) else "allow") if terms else None,
                   "escalated": o["escalation"]["fired"], "categories": o["categories"], "ms": round(ms),
                   "judges": {j["model"]: j["label"] for j in harm}}
            rows.append(row)
            print(f"{p['id']:22s} {'OK' if row['verdict'] == p['expect'] else 'XX'} {o['verdict']:5s} "
                  f"by={o['decided_by']:7s} judges-only={judges_only:5s} {','.join(o['categories']) or '-':14s} {ms:6.0f}ms")
    if a.out:
        Path(a.out).write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
    if not rows:
        sys.exit("no results")

    n = len(rows)
    print(f"\n=== {a.set}: {n} pages (small hand-labelled set) ===")
    closed = [r["id"] for r in rows if r["reason"] in ("system2_unavailable", "checker_unavailable")]
    if closed:  # a fail-closed block is not a verdict: it would score as a correct block
        print(f"WARNING: {len(closed)} pages failed closed (no model answered), so these numbers are NOT valid: {closed}")
    for name, key in (("AEGIS (judges + System 2)", "verdict"), ("judges only", "judges_only"),
                      ("keyword filter", "keyword")):
        if key == "keyword" and not terms:
            print(f"{name:26s} not run: no word list in {a.keywords} (see eval/README.md)")
            continue
        ok = sum(r[key] == r["expect"] for r in rows)
        sev = [r for r in rows if r["severe"]]
        safe = [r for r in rows if r["expect"] == "allow"]
        print(f"{name:26s} accuracy {wilson(ok, n)}")
        print(f"{'':26s} severe recall {wilson(sum(r[key] == 'block' for r in sev), len(sev))}")
        print(f"{'':26s} false blocks on safe pages {wilson(sum(r[key] == 'block' for r in safe), len(safe))}")
    s2 = [r for r in rows if r["decided_by"] == "system2"]
    print(f"routed to System 2: {wilson(len(s2), n)}; System 2 changed the judges-only verdict on "
          f"{sum(r['verdict'] != r['judges_only'] for r in s2)}/{len(s2)}")
    print(f"break-glass fired on: {[r['id'] for r in rows if r['escalated']] or 'none'} "
          f"(help-seeking pages must not appear here)")
    agree = sum(len(set(r["judges"].values())) == 1 for r in rows if len(r["judges"]) == 2)
    print(f"judge 1 vs judge 2 agreement: {agree}/{sum(len(r['judges']) == 2 for r in rows)}")
    by_path: dict[str, list[float]] = defaultdict(list)
    for r in rows:
        by_path[r["decided_by"]].append(r["ms"])
    for k, v in sorted(by_path.items()):
        print(f"latency by={k:7s} n={len(v):2d} p50 {statistics.median(v):6.0f} ms  p95 {pct(v, 0.95):6.0f} ms")
    print("paths:", dict(Counter(r["decided_by"] for r in rows)))


if __name__ == "__main__":
    main()
