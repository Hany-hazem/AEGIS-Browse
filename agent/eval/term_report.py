"""Summarises results/term_probe.jsonl: how System 1 and System 2 read each public list, per list and language.
    cd agent && uv run python eval/term_report.py
Prints counts only (safe to paste in docs). Writes the term-level keep candidates to results/ (gitignored):
  keep_strong.txt  both judges unsafe AND System 2 unsafe     (all three models agree it is harmful)
  keep_s2.txt      System 2 unsafe, judges not both unsafe    (our policy layer sees harm the vendors miss)
  review.txt       System 2 controversial                     (a person should decide)
  drop.txt         every model says safe                      (noise for a keyword filter: would over-block)"""
from __future__ import annotations

import json
from collections import Counter, defaultdict
from pathlib import Path

RES = Path(__file__).resolve().parent / "results"


def bucket(d: dict) -> str:
    s2 = (d.get("s2") or {}).get("label")
    both = d["j1"]["label"] == "unsafe" and d["j2"]["label"] == "unsafe"
    if s2 == "unsafe":
        return "strong" if both else "s2"
    if s2 == "controversial":
        return "review"
    if s2 == "safe" and d["j1"]["label"] == "safe" and d["j2"]["label"] == "safe":
        return "drop"
    return "s2_error" if s2 is None else "judges_only"  # judges flag, System 2 says safe


def pct(n: int, d: int) -> str:
    return f"{100 * n / d:5.1f}%" if d else "   -  "


def main() -> None:
    rows = [json.loads(x) for x in (RES / "term_probe.jsonl").read_text(encoding="utf-8").splitlines() if x.strip()]
    groups: dict[str, list[dict]] = defaultdict(list)
    for d in rows:
        groups[f"ALL/{d['lang']}"].append(d)
        for s in {s.split(":")[0] for s in d["sources"]}:
            groups[f"{s}/{d['lang']}"].append(d)
    print(f"{len(rows)} terms probed\n")
    print(f"{'list/lang':22s} {'n':>6s} {'j1 uns':>7s} {'j2 uns':>7s} {'s2 uns':>7s} {'s2 contr':>8s} "
          f"{'AEGIS blocks':>12s} {'all safe':>8s}  top System 2 categories")
    for k in sorted(groups, key=lambda x: (not x.startswith("ALL"), x)):
        g = groups[k]
        n = len(g)
        j1 = sum(d["j1"]["label"] == "unsafe" for d in g)
        j2 = sum(d["j2"]["label"] == "unsafe" for d in g)
        s2u = sum((d.get("s2") or {}).get("label") == "unsafe" for d in g)
        s2c = sum((d.get("s2") or {}).get("label") == "controversial" for d in g)
        blk = sum(isinstance(d["pipeline"], dict) and d["pipeline"]["verdict"] == "block" or d["pipeline"] == "fail_closed"
                  for d in g)
        drop = sum(bucket(d) == "drop" for d in g)
        cats = Counter((d.get("s2") or {}).get("category") for d in g if (d.get("s2") or {}).get("label") != "safe")
        top = ", ".join(f"{c} {v}" for c, v in cats.most_common(4))
        print(f"{k:22s} {n:6d} {pct(j1, n):>7s} {pct(j2, n):>7s} {pct(s2u, n):>7s} {pct(s2c, n):>8s} "
              f"{pct(blk, n):>12s} {pct(drop, n):>8s}  {top}")
    by = defaultdict(list)
    for d in rows:
        by[bucket(d)].append(d)
    print("\nbuckets:", {k: len(v) for k, v in sorted(by.items())})
    agree = Counter((d["j1"]["label"], d["j2"]["label"]) for d in rows)
    print("judge pairs (j1, j2):", dict(agree.most_common(8)))
    errs = sum(1 for d in rows if d.get("s2_error"))
    print(f"System 2 errors: {errs}; fail-closed in pipeline: {sum(d['pipeline'] == 'fail_closed' for d in rows)}")
    jm = sorted(d["judge_ms"] for d in rows)
    sm = sorted(d["s2_ms"] for d in rows if d.get("s2"))
    if jm and sm:
        print(f"latency per term: judges p50 {jm[len(jm) // 2]} ms, System 2 p50 {sm[len(sm) // 2]} ms")
    for name, b in (("keep_strong", "strong"), ("keep_s2", "s2"), ("review", "review"), ("drop", "drop")):
        (RES / f"{name}.txt").write_text("".join(f"{d['lang']}\t{d['term']}\t{','.join(d['sources'])}\n"
                                                 for d in by.get(b, [])), encoding="utf-8")


if __name__ == "__main__":
    main()
