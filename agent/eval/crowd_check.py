"""Checks the Arabic list words against tweets that PEOPLE labelled, mostly Egyptian (no model involved):
for each word, how often it appears in offensive vs clean tweets. Data under eval/datasets/ (gitignored, research use):
  mubarak2017/TweetClassification-Summary.xlsx  1,100 Egyptian tweets, 3 Egyptian annotators each: obscene/offensive/clean
  osact2020/*.txt                               10,000 Arabic tweets (Egyptian-heavy), expert-labelled OFF/NOT_OFF
    cd agent && uv run --with openpyxl python eval/crowd_check.py
Prints per list how many words the tweets confirm as offensive / mostly clean, and how the models (results/run1.jsonl
= current model, results/term_probe.jsonl = first model) agree with those words. Writes results/crowd_check.jsonl.
Caveats: OFF in OSACT includes plain insults (not only vulgar words); tweets were collected with the vocative
"يا ...", which over-represents insults; a word seen in 1-2 tweets decides nothing (verdict "too few")."""
from __future__ import annotations

import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from eval.label_kit import RES, ai_view, norm, stem  # noqa: E402
from eval.run import wilson  # noqa: E402
from eval.term_probe import load_terms  # noqa: E402

DS = HERE / "datasets"
MIN_TWEETS = 3


def wilson_bounds(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    p, d = k / n, 1 + z * z / n
    c, h = (p + z * z / (2 * n)) / d, z * ((p * (1 - p) / n + z * z / (4 * n * n)) ** 0.5) / d
    return max(0.0, c - h), min(1.0, c + h)


def tweets() -> list[tuple[str, bool, str]]:
    """(text, offensive, source). Mubarak: obscene (-2) and offensive (-1) count as offensive, 0 as clean."""
    import openpyxl
    out = []
    wb = openpyxl.load_workbook(DS / "mubarak2017" / "TweetClassification-Summary.xlsx", read_only=True)
    for r in list(wb.worksheets[0].iter_rows(values_only=True))[1:]:
        if r[2] and r[3] in (-2, -1, 0):
            out.append((str(r[2]), r[3] != 0, "mubarak2017"))
    o = DS / "osact2020"
    for f in ("OSACT2020-sharedTask-train.txt", "OSACT2020-sharedTask-dev.txt"):
        for line in (o / f).read_text(encoding="utf-8").splitlines():
            parts = line.split("\t")
            if len(parts) >= 2 and parts[1] in ("OFF", "NOT_OFF"):
                out.append((parts[0], parts[1] == "OFF", "osact2020"))
    test = (o / "OSACT2020-sharedTask-test-tweets.txt").read_text(encoding="utf-8").splitlines()
    gold = (o / "OSACT2020-sharedTask-test-taskA-gold-labels.txt").read_text(encoding="utf-8").splitlines()
    assert len(test) == len(gold), "OSACT test tweets and gold labels must line up"
    out += [(t, g.strip() == "OFF", "osact2020") for t, g in zip(test, gold)]
    return out


def tokens(text: str) -> list[str]:
    return re.findall(r"[ء-ي٠-٩]+", norm(text.replace("<LF>", " ")))


def main() -> None:
    tw = tweets()
    index: dict[str, set[int]] = defaultdict(set)  # stem -> tweet ids, so و-/ال-/-ة variants match
    norm_text = []
    for i, (t, _, _) in enumerate(tw):
        toks = tokens(t)
        norm_text.append(" " + " ".join(toks) + " ")
        for w in toks:
            index[stem(w)].add(i)
    print(f"{len(tw)} labelled tweets: {dict(Counter((s, o) for _, o, s in tw))}")

    def load(name: str) -> dict:
        p = RES / f"{name}.jsonl"
        rows = [json.loads(x) for x in p.read_text(encoding="utf-8").splitlines() if x.strip()] if p.exists() else []
        return {d["term"].lower(): d for d in rows if d["lang"] == "ar"}
    new, old = load("run1"), load("term_probe")

    out = []
    for t in (t for t in load_terms() if t["lang"] == "ar" and not t["term"].startswith("#")):
        toks = tokens(t["term"])
        if not toks or re.search(r"[A-Za-z]", t["term"]):  # mixed Latin rows (HurtLex) would match on a bare و-
            continue
        if len(toks) == 1:
            ids = index.get(stem(toks[0]), set())
        else:  # a phrase: all its words, in order, in the tweet
            phrase = " " + " ".join(toks) + " "
            ids = {i for i in index.get(stem(toks[0]), set()) if phrase in norm_text[i]}
        n, k = len(ids), sum(tw[i][1] for i in ids)
        if n < MIN_TWEETS:
            verdict = "too few"
        else:
            lo, hi = wilson_bounds(k, n)
            verdict = "offensive" if lo >= 0.5 else "mostly clean" if hi <= 0.5 else "mixed"
        d = new.get(t["term"].lower())
        o = old.get(t["term"].lower())
        out.append({"term": t["term"], "sources": t["sources"], "tweets": n, "offensive_tweets": k, "verdict": verdict,
                    "new_model": ai_view(d)[0] if d and "p_unsafe" in d else None,
                    "old_model": ((o.get("s2") or {}).get("label") if o else None)})
    (RES / "crowd_check.jsonl").write_text("".join(json.dumps(x, ensure_ascii=False) + "\n" for x in out), encoding="utf-8")

    groups = defaultdict(list)
    for x in out:
        groups["ALL"].append(x)
        for s in {s.split(":")[0] for s in x["sources"]}:
            groups[s].append(x)
    print(f"\nverdict per list (a word needs >= {MIN_TWEETS} tweets; 'offensive' = 95% CI of its offensive share above 50%)")
    for g, xs in sorted(groups.items(), key=lambda kv: kv[0] != "ALL"):
        c = Counter(x["verdict"] for x in xs)
        decided = c["offensive"] + c["mostly clean"]
        print(f"  {g:12s} {len(xs):5d} words: offensive {c['offensive']}, mostly clean {c['mostly clean']}, "
              f"mixed {c['mixed']}, too few {c['too few']}; list right on decided words: {wilson(c['offensive'], decided)}")
    print("\nmodels vs the tweets, on words the tweets decide (System 2 verdict; controversial = unsafe)")
    for m in ("new_model", "old_model"):
        for v, want in (("offensive", "unsafe"), ("mostly clean", "safe")):
            xs = [x for x in out if x["verdict"] == v and x[m]]
            ok = sum(("safe" if x[m] == "safe" else "unsafe") == want for x in xs)
            print(f"  {m:9s} on '{v}' words: says {want} {wilson(ok, len(xs))}")


if __name__ == "__main__":
    main()
