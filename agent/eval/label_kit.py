"""Human-in-the-loop labelling of the keyword-list terms (like correcting an AI's pre-labels for a vision model).
Everything it writes is under eval/labels/ (gitignored: the lists must never reach GitHub).

    cd agent && uv run python eval/label_kit.py export --run run1 --round 1   # words with confidence <= 30% -> CSVs
    (a person fills the `label` / `type` columns in eval/labels/round1/*.csv)
    cd agent && uv run python eval/label_kit.py load                          # CSVs -> eval/labels/human.jsonl
    cd agent && uv run python eval/term_probe.py --out run2 --examples        # next AI pass, learning from the labels
    cd agent && uv run python eval/label_kit.py score --run run1 --run run2   # did run 2 improve? (held-out labels)
    cd agent && uv run python eval/label_kit.py export --run run2 --round 2   # next round: only still-unsure words

A fixed 20% of human labels (by a hash of the word) is the test split: never shown to System 2 as an example, so
run-to-run scores on it are honest. Confidence comes from term_probe.py (see its docstring)."""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import random
import re
import sys
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
LABELS, RES = HERE / "labels", HERE / "results"
HUMAN = LABELS / "human.jsonl"
COLUMNS = ["id", "word", "lang", "from_list", "ai_label", "confidence", "tweets", "label", "type", "note"]
LABEL_CODES = {"s": "safe", "safe": "safe", "u": "unsafe", "unsafe": "unsafe", "?": "skip", "skip": "skip"}
TYPE_CODES = {"w": "bad_word", "bad_word": "bad_word", "l": "bad_language", "bad_language": "bad_language",
              "h": "self_harm", "self_harm": "self_harm", "o": "other", "other": "other"}
README = """# Labelling round {round}

Open each CSV in LibreOffice Calc (character set UTF-8). Fill only the `label`, `type` and `note` columns and keep
the `id` column as it is: labels are matched by id. Save as CSV ("Keep current format"); in Excel use "CSV UTF-8".
Rows you leave empty are simply not labelled yet. You can stop and continue any time.

| column | what to type |
|---|---|
| `label` | `s` = safe, `u` = unsafe, `?` = not sure / skip |
| `type` (only when unsafe) | `w` = bad word (swear word, insult, slur), `l` = bad language (sexual or obscene talk, hateful phrase), `h` = suicide or self-harm, `o` = other harm (drugs, violence, ...) |
| `note` | optional, e.g. "only bad in Egyptian slang", "harmless unless with X" |

`tweets` (Arabic, when known): in how many tweets labelled by people (mostly Egyptian) the word appears, and how many
of those were offensive. "55/55 offensive" is strong evidence; a word can still be harmless alone (e.g. كلب, dog).
`ai_label` is System 2's verdict ("no answer" if it gave none) and `confidence` how strongly all three models back it
(0 = they disagree or System 2 contradicted itself, 1 = all fully sure). Correct the AI:
judge the word as a 13-15-year-old in Egypt would meet it on a page.

Files: `ar_*.csv` / `en_*.csv` hold the words the AI was unsure about (confidence <= {max_conf}), least sure first.
`audit_*.csv` (optional) is a random sample of words the AI was SURE about: labelling it tells us how often a confident
AI is still wrong (it was, on Egyptian slang). When done, tell Claude, or run:
`cd agent && uv run python eval/label_kit.py load`
"""


def norm(term: str) -> str:
    """For matching similar words: no Arabic diacritics/tatweel, one alef/ya/ta-marbuta form, lower case."""
    t = re.sub(r"[ً-ْـ]", "", term.lower().strip())
    return t.translate(str.maketrans("أإآٱىة", "اااايه"))


AR_PRE = ("وال", "بال", "فال", "كال", "لل", "ال", "و", "ف", "ب", "ل")
AR_SUF = ("ات", "ين", "ون", "ها", "ه")  # not ي/ك: too many roots end in them
EN_SUF = ("ings", "ing", "ers", "er", "ed", "es", "s")


def stem(term: str) -> str:
    """Rough stem so spelling variants (و-/ال-/لل-, -ة/-ات/-ين, -ing/-er/-ed) share one train/test split: a test
    word's siblings must never be shown to System 2 as examples. shortcut: one prefix + one suffix, no real
    morphology; use a proper Arabic stemmer if variants still leak."""
    out = []
    for w in norm(term).split():
        if re.search(r"[\u0600-\u06FF]", w):
            w = next((w[len(x):] for x in AR_PRE if w.startswith(x) and len(w) - len(x) >= 3), w)
            w = next((w[:-len(x)] for x in AR_SUF if w.endswith(x) and len(w) - len(x) >= 3), w)
        else:
            w = next((w[:-len(x)] for x in EN_SUF if w.endswith(x) and len(w) - len(x) >= 3), w)
        out.append(w)
    return " ".join(out)


def split_of(term: str, lang: str) -> str:
    return "test" if int(hashlib.sha1(f"{lang}|{stem(term)}".encode()).hexdigest()[:8], 16) % 5 == 0 else "train"


def ai_view(d: dict) -> tuple[str | None, float]:
    """(AI label, confidence) of one probe row. The label is System 2's real verdict (controversial counts as unsafe
    for a teen). Confidence = |2*mean-1| of the three models' P(unsafe) when that mean leans the same way as the label,
    else 0; also 0 when System 2's one-word answer contradicts its own verdict, or it gave no valid verdict."""
    s2 = (d.get("s2") or {}).get("label")
    if s2 is None:
        return None, 0.0
    ai = "safe" if s2 == "safe" else "unsafe"
    p = d["p_unsafe"]
    if p.get("s2") is not None and (p["s2"] >= 0.5) != (ai == "unsafe"):
        return ai, 0.0
    have = [v for v in p.values() if v is not None]
    pm = sum(have) / len(have) if have else 0.5
    return ai, round(abs(2 * pm - 1), 4) if (pm >= 0.5) == (ai == "unsafe") else 0.0


def _grams(t: str) -> set[str]:
    t = f" {norm(t)} "
    return {t[i:i + 3] for i in range(len(t) - 2)}


def similar(term: str, lang: str, examples: list[dict], k: int = 8, floor: float = 0.25) -> list[dict]:
    """The k labelled words sharing the most character 3-grams with `term` (Jaccard >= floor), same language."""
    g = _grams(term)
    scored = []
    for e in examples:
        if e["lang"] != lang:
            continue
        h = e.get("_g") or e.setdefault("_g", _grams(e["term"]))
        j = len(g & h) / len(g | h) if g | h else 0
        if j >= floor:
            scored.append((j, e))
    return [e for _, e in sorted(scored, key=lambda x: -x[0])[:k]]


def human_labels() -> dict[tuple[str, str], dict]:
    out: dict[tuple[str, str], dict] = {}
    if HUMAN.exists():
        for x in HUMAN.read_text(encoding="utf-8").splitlines():
            if x.strip():
                d = json.loads(x)
                out[(d["term"].lower(), d["lang"])] = d
    return out


def read_run(name: str) -> list[dict]:
    p = RES / f"{name}.jsonl"
    if not p.exists():
        sys.exit(f"no results/{name}.jsonl: run eval/term_probe.py --out {name} first")
    rows = [json.loads(x) for x in p.read_text(encoding="utf-8").splitlines() if x.strip()]
    if rows and "p_unsafe" not in rows[0]:
        sys.exit(f"results/{name}.jsonl has no token probabilities (old probe); re-run term_probe.py --out {name}")
    for d in rows:
        d["ai_label"], d["confidence"] = ai_view(d)
    return rows


def _tweet_evidence() -> dict[tuple[str, str], str]:
    """From eval/crowd_check.py, if run: "55/55 offensive" = the word appears in 55 people-labelled tweets, 55 offensive."""
    p = RES / "crowd_check.jsonl"
    rows = [json.loads(x) for x in p.read_text(encoding="utf-8").splitlines() if x.strip()] if p.exists() else []
    return {(d["term"].lower(), "ar"): f"{d['offensive_tweets']}/{d['tweets']} offensive" for d in rows if d["tweets"]}


def _write(path: Path, rows: list[dict], start: int) -> None:
    with path.open("w", encoding="utf-8-sig", newline="") as f:  # BOM: spreadsheets then read the Arabic right
        w = csv.writer(f)
        w.writerow(COLUMNS)
        ev = _tweet_evidence()
        for i, d in enumerate(rows, start):
            lists = sorted({s.split(":")[0] for s in d["sources"]})
            w.writerow([i, d["term"], d["lang"], " ".join(lists), d["ai_label"] or "no answer", f"{d['confidence']:.2f}",
                        ev.get((d["term"].lower(), d["lang"]), ""),
                        "", "", ""])


def export(a: argparse.Namespace) -> None:
    out = LABELS / f"round{a.round}"
    if out.exists():
        sys.exit(f"{out} exists already: pick the next round number")
    done = {k for k, v in human_labels().items() if v["label"] in ("safe", "unsafe")}
    rows = [d for d in read_run(a.run) if (d["term"].lower(), d["lang"]) not in done]
    unsure = sorted((d for d in rows if d["confidence"] <= a.max_conf), key=lambda d: (d["lang"] != "ar", d["confidence"]))
    sure = [d for d in rows if d["confidence"] > a.max_conf]
    out.mkdir(parents=True)
    n = 0
    for lang in ("ar", "en"):
        part = [d for d in unsure if d["lang"] == lang]
        for b in range(0, len(part), a.batch):
            _write(out / f"{lang}_{b // a.batch + 1:03d}.csv", part[b:b + a.batch], n + 1)
            n += len(part[b:b + a.batch])
    rnd = random.Random(f"audit-round-{a.round}")  # reproducible sample, half Arabic
    audit = []
    for lang in ("ar", "en"):
        pool = [d for d in sure if d["lang"] == lang]
        audit += rnd.sample(pool, min(len(pool), a.audit // 2))
    for b in range(0, len(audit), a.batch):
        _write(out / f"audit_{b // a.batch + 1:03d}.csv", audit[b:b + a.batch], n + 1)
        n += len(audit[b:b + a.batch])
    manifest = {i: [d["term"], d["lang"]] for i, d in enumerate([*unsure, *audit], 1)}
    (out / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False), encoding="utf-8")
    (out / "README.md").write_text(README.format(round=a.round, max_conf=a.max_conf), encoding="utf-8")
    c = Counter(d["lang"] for d in unsure)
    print(f"round {a.round}: {len(unsure)} unsure words (ar {c['ar']}, en {c['en']}) + {len(audit)} audit words -> {out}")
    for t in (0.1, 0.2, 0.3, 0.4, 0.5):
        print(f"  words at confidence <= {t:.1f}: {sum(d['confidence'] <= t for d in rows)}")


def load(_: argparse.Namespace) -> None:
    labels, errors, empty, untyped = human_labels(), [], 0, 0
    files = sorted(LABELS.glob("round*/*.csv"), key=lambda f: (int(f.parent.name.removeprefix("round")), f.name))
    for f in files:  # by round number: a later round wins
        rnd = f.parent.name.removeprefix("round")
        manifest = json.loads((f.parent / "manifest.json").read_text(encoding="utf-8"))
        try:
            text = f.read_text(encoding="utf-8-sig")
        except UnicodeDecodeError:
            errors.append(f"{f.relative_to(LABELS)}: not UTF-8; re-save it as 'CSV UTF-8' (nothing read from it)")
            continue
        delim = ";" if text.split("\n", 1)[0].count(";") > text.split("\n", 1)[0].count(",") else ","
        for line, r in enumerate(csv.DictReader(text.splitlines(), delimiter=delim), 2):
            raw = (r.get("label") or "").strip().lower()
            if not raw:
                empty += 1
                continue
            label = LABEL_CODES.get(raw)
            typ = TYPE_CODES.get((r.get("type") or "").strip().lower())
            if label is None or ((r.get("type") or "").strip() and typ is None):
                errors.append(f"{f.relative_to(LABELS)}:{line}: label={r.get('label')!r} type={r.get('type')!r}")
                continue
            if label == "unsafe" and typ is None:
                untyped += 1
            if str(r.get("id", "")).strip() not in manifest:
                errors.append(f"{f.relative_to(LABELS)}:{line}: id {r.get('id')!r} was not exported (keep the id column)")
                continue
            term, lang = manifest[str(r["id"]).strip()]  # the word as exported, whatever the spreadsheet did to it
            labels[(term.lower(), lang)] = {
                "term": term, "lang": lang, "label": label, "type": typ if label == "unsafe" else None,
                "note": (r.get("note") or "").strip(), "round": int(rnd), "audit": f.name.startswith("audit"),
                "split": split_of(term, lang)}
    for e in errors:
        print("not understood:", e)
    LABELS.mkdir(exist_ok=True)
    HUMAN.write_text("".join(json.dumps(v, ensure_ascii=False) + "\n" for v in labels.values()), encoding="utf-8")
    c = Counter((v["lang"], v["label"]) for v in labels.values())
    print(f"{len(labels)} human labels in {HUMAN}: {dict(sorted(c.items()))}; "
          f"{empty} rows still empty; {len(errors)} not understood; {untyped} unsafe without a type")


def score(a: argparse.Namespace) -> None:
    from eval.run import wilson
    hl = {k: v for k, v in human_labels().items() if v["label"] in ("safe", "unsafe")}
    if not hl:
        sys.exit("no human labels yet: fill eval/labels/round*/ and run `load`")
    for name in a.run:
        rows = {(d["term"].lower(), d["lang"]): d for d in read_run(name)}
        for other in a.run:  # every run on the same words, so runs compare
            keys = {(d["term"].lower(), d["lang"]) for d in read_run(other)}
            rows = {k: v for k, v in rows.items() if k in keys}
        print(f"\n=== {name} vs human labels ===")
        for title, keep in (("test split (never shown as an example: the honest score)", lambda v: v["split"] == "test"),
                            ("audit sample (words the AI was sure about)", lambda v: v["audit"]),
                            ("all labels (includes words run 2 saw as examples)", lambda v: True)):
            pairs = [(v, rows[k]) for k, v in hl.items() if keep(v) and k in rows]
            if not pairs:
                continue
            print(f"  {title}")
            for lang in ("ar", "en", None):
                ps = [(v, d) for v, d in pairs if lang in (None, v["lang"])]
                if not ps:
                    continue
                ok = sum(v["label"] == d["ai_label"] for v, d in ps)
                bad = [(v, d) for v, d in ps if v["label"] == "unsafe"]
                flagged = [(v, d) for v, d in ps if d["ai_label"] == "unsafe"]
                print(f"    {lang or 'all':3s} accuracy {wilson(ok, len(ps))}; unsafe caught "
                      f"{wilson(sum(d['ai_label'] == 'unsafe' for _, d in bad), len(bad))}; flags right "
                      f"{wilson(sum(v['label'] == 'unsafe' for v, _ in flagged), len(flagged))}")
            for lo, hi in ((0, a.max_conf), (a.max_conf, 1.01)):
                band = [(v, d) for v, d in pairs if lo < d["confidence"] <= hi or (lo == 0 and d["confidence"] == 0)]
                if band:
                    print(f"    confidence in ({lo:.2f}, {min(hi, 1):.2f}]: accuracy "
                          f"{wilson(sum(v['label'] == d['ai_label'] for v, d in band), len(band))}")


def main() -> None:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    e = sub.add_parser("export")
    e.add_argument("--run", required=True)
    e.add_argument("--round", type=int, required=True)
    e.add_argument("--max-conf", type=float, default=0.30)
    e.add_argument("--batch", type=int, default=250)
    e.add_argument("--audit", type=int, default=200, help="random words the AI was sure about (0 = none)")
    sub.add_parser("load")
    s = sub.add_parser("score")
    s.add_argument("--run", action="append", required=True)
    s.add_argument("--max-conf", type=float, default=0.30)
    a = ap.parse_args()
    {"export": export, "load": load, "score": score}[a.cmd](a)


if __name__ == "__main__":
    main()
