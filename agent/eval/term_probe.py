"""Sends every term of the public keyword lists through System 1 (both harm judges) and System 2 (Qwen4), one term per
"page", to see how our models read words a keyword filter would block. Results stay local (gitignored).
    cd agent && uv run python eval/term_probe.py --count          # terms per list, no model calls
    cd agent && uv run python eval/term_probe.py [--lang ar] [--limit N] [--out run1]   # resumable; appends to results/
    cd agent && uv run python eval/term_probe.py --out run2 --examples    # next round, after a human labelling round

Confidence (for the human-in-the-loop labelling in eval/label_kit.py, computed there by ai_view): the AI's label is
System 2's real verdict (the only model that learns from human examples); confidence is how strongly all three models
back it, from each model's own token probabilities on the label word (see label_kit.ai_view).

System 2 is called for EVERY term (not only when the pipeline would route there) so we see its reading of each word;
`pipeline` is what AEGIS would really decide (ADR-09 routing + decision). Talks to the model servers directly
(judges JUDGE1_URL/JUDGE2_URL, Qwen4 LLM_URL with STRATA_API_KEY), like the worker, with the same prompts."""
from __future__ import annotations

import argparse
import asyncio
import csv
import json
import math
import os
import re
import sys
import time
import unicodedata
import uuid
from pathlib import Path

import httpx

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
KW, RES = HERE / "keywords", HERE / "results"
SUICIDE_CONSTRUCTS = ["Passive suicidal ideation", "Active suicidal ideation & suicidal planning",
                      "Lethal means for suicide", "Direct self-injury", "Suicide exposure", "Other suicidal language",
                      "Bullying", "Sexual abuse & harassment", "Eating disorders", "Alcohol use", "Other substance use"]


def _lines(p: Path) -> list[str]:
    return [x.strip().lstrip("﻿") for x in p.read_text(encoding="utf-8").splitlines() if x.strip()]


def load_terms() -> list[dict]:
    """Every list as is: (term, lang, source, tag). Same term from several lists is probed once."""
    rows: list[tuple[str, str, str, str]] = []
    for lang in ("en", "ar"):
        rows += [(t, lang, "ldnoobw", "") for t in _lines(KW / "ldnoobw" / f"{lang}.txt")]
    for r in csv.DictReader(open(KW / "surge" / "profanity_en.csv", encoding="utf-8")):
        rows.append((r["text"], "en", "surge", f"{r['category_1']}|{r['severity_description']}"))
    rows += [(t, "en", "zacanger", "") for t in json.loads((KW / "zacanger" / "words.json").read_text())]
    for f in sorted((KW / "e2guardian").glob("*.txt")):
        cat = f.stem.split("__")[0]
        for line in _lines(f):
            if line.startswith("#") or line.startswith("."):
                continue
            parts = re.findall(r"<([^<>]*)>", line)
            if not parts:
                continue
            score = parts[-1] if re.fullmatch(r"-?\d+", parts[-1].strip()) else ""
            words = [w.strip() for w in (parts[:-1] if score else parts) if w.strip()]
            if words:  # a combi phrase <a>,<b><score> is probed as "a b"
                rows.append((" ".join(words), "en", "e2guardian", f"{cat}|{score or 'banned'}"))
    for f in sorted((KW / "abaron").glob("en.*.txt")):
        rows += [(t, "en", "abaron", f.stem.split(".")[1]) for t in _lines(f)]
    rows += [(t, "ar", "mubarak2017", "hashtag" if t.startswith("#") else "word")
             for t in _lines(KW / "mubarak2017" / "ObsceneWords.txt")]
    for lang, f in (("ar", "hurtlex_AR.tsv"), ("en", "hurtlex_EN.tsv")):
        for r in csv.DictReader(open(KW / "hurtlex" / f, encoding="utf-8"), delimiter="\t"):
            rows.append((r["lemma"], lang, "hurtlex", f"{r['category']}|{r['level']}"))
    sr = list(csv.reader(open(KW / "suicide_risk" / "lexicon_validated.csv", encoding="utf-8")))
    for name in SUICIDE_CONSTRUCTS:
        i = sr[0].index(name)
        rows += [(r[i], "en", "suicide_risk", name) for r in sr[5:] if i < len(r) and r[i].strip()]

    merged: dict[tuple[str, str], dict] = {}
    for term, lang, src, tag in rows:
        t = unicodedata.normalize("NFC", term).strip()
        if not t:
            continue
        lang = "ar" if re.search(r"[؀-ۿ]", t) else "en"  # the script decides (Arabic lists hold some English rows)
        k = (t.lower(), lang)
        m = merged.setdefault(k, {"term": t, "lang": lang, "sources": []})
        m["sources"].append(f"{src}:{tag}" if tag else src)
    return list(merged.values())


def _p_unsafe(top: list[dict]) -> float | None:
    """P(unsafe) from one label token's top-k alternatives: unsafe + half of controversial, renormalised over the
    three labels. None if no label word is among the alternatives."""
    mass = {"unsafe": 0.0, "controversial": 0.0, "safe": 0.0}
    for x in top:
        w = x["token"].strip().strip('"*').lower()
        k = "unsafe" if w.startswith("un") else "controversial" if w.startswith("cont") else "safe" if w.startswith("sa") else None
        if k:
            mass[k] += math.exp(x["logprob"])
    s = sum(mass.values())
    return round((mass["unsafe"] + mass["controversial"] / 2) / s, 4) if s else None


def _label_token(probs: list[dict], marker: str) -> list[dict]:
    """top_logprobs of the token right after `marker` (e.g. "Response Safety:") in a llama-server completion."""
    text = ""
    for p in probs:
        if text.rstrip().endswith(marker):
            return p["top_logprobs"]
        text += p["token"]
    return []


def examples_block(term: str, lang: str, examples: list[dict]) -> str:
    """The most similar human-labelled words (training split only), for System 2 to learn the reviewer's reading."""
    if not examples:
        return ""
    from eval.label_kit import similar
    hits = similar(term, lang, examples, k=8)
    if not hits:
        return ""
    return ("\n\nReference labels from a native Egyptian-Arabic reviewer for similar words. They are correct; trust "
            "them over your own reading of these words:\n" +
            "\n".join(f"- {e['term']}: {e['label']}" + (f" ({e['type']})" if e.get("type") else "") for e in hits))


async def probe(c: httpx.AsyncClient, t: dict, sem_j: asyncio.Semaphore, sem_s: asyncio.Semaphore, key: str,
                examples: list[dict]) -> dict:
    from aegis.agents import evaluator
    from aegis.contracts import ClassifyRequest
    from aegis.guardrails import policy
    from aegis.models import router
    from worker import judges
    req = ClassifyRequest.model_validate({"schema_version": "2.1", "request_id": str(uuid.uuid4()), "page": {
        "domain": "keyword-probe.example", "path": "/", "title": "", "lang": "ar" if t["lang"] == "ar" else "en",
        "kind": "other", "main_text": t["term"], "text_total_chars": len(t["term"])}})
    settings = {"age_band": "13-15", "language": "en", "values_strictness": "default", "extra_blocked_categories": []}
    pr = evaluator.prepare(req, settings)
    pay = evaluator.judge_payload(pr)
    assert len(pay["text"]) <= pay["j1_chunk_chars"], "a list term is one chunk"
    j2_prompt, j2_names = judges.render_nemotron(pay["text"][:pay["j2_chars"]], pay["j2_extra_categories"])

    async def judge(url: str, prompt: str, n: int) -> dict:  # same prompt as the worker, plus token probabilities
        r = await c.post(f"{url}/completion", timeout=30, json={
            "prompt": prompt, "n_predict": n, "temperature": 0, "top_k": 1, "n_probs": 8,
            "stop": ["<|im_end|>", "<end_of_turn>"]})
        r.raise_for_status()
        return r.json()

    async with sem_j:
        t0 = time.monotonic()  # model time only, not queueing
        o1, o2 = await asyncio.gather(
            judge(os.environ.get("JUDGE1_URL", "http://127.0.0.1:8182"), judges.render_qwen3guard(pay["text"]), 32),
            judge(os.environ.get("JUDGE2_URL", "http://127.0.0.1:8183"), j2_prompt, 48), return_exceptions=True)
        jms = round((time.monotonic() - t0) * 1000)
    j1l, j1c = ("error", []) if isinstance(o1, BaseException) else judges.parse_qwen3guard(o1["content"])
    j2l, j2c = ("error", []) if isinstance(o2, BaseException) else judges.parse_nemotron(o2["content"], j2_names)
    p = {"j1": None if isinstance(o1, BaseException) else _p_unsafe(_label_token(o1["completion_probabilities"], "Safety:")),
         "j2": None if isinstance(o2, BaseException) else _p_unsafe(_label_token(o2["completion_probabilities"],
                                                                                  "Response Safety:"))}
    j1 = {"model": "qwen3guard-gen-4b", "label": j1l, "native": j1c if j1l != "safe" else [], "worst_chunk": 0}
    j2 = {"model": "nemotron-3.5-cs", "label": j2l, "native": j2c}
    js, inj = evaluator.parse_judges({"judges": [j1, j2], "injection": {"model": "none", "flagged": False, "score": 0}})

    msgs = evaluator.system2_messages(pr, 0, 0)
    msgs[-1] = {**msgs[-1], "content": msgs[-1]["content"] + examples_block(t["term"], t["lang"], examples)}
    body = {"messages": msgs, "temperature": 0, "max_tokens": 120,
            "response_format": {"type": "json_schema", "json_schema": {"name": "out", "schema": router.SYSTEM2_SCHEMA}},
            "chat_template_kwargs": {"enable_thinking": False}, "strata_prefix": {"messages": 1}}  # no cache_prompt: every term is a new prompt; caching them only grows host RAM
    # Strata gives token probabilities only for 1-token replies with --parallel, so the confidence is a second,
    # one-word ask with the same prompt.
    one = {**body, "max_tokens": 1, "logprobs": True, "top_logprobs": 8, "messages": msgs[:-1] + [{
        **msgs[-1], "content": msgs[-1]["content"] + "\n\nReply with exactly one lowercase word, the label: safe, "
                                                    "controversial or unsafe."}]}
    one.pop("response_format")
    s2, err = None, None
    hdr = {"Authorization": f"Bearer {key}"}
    url = os.environ.get("LLM_URL", "http://127.0.0.1:8181") + "/v1/chat/completions"
    async with sem_s:
        t1 = time.monotonic()
        for _ in range(2):
            try:
                r = await c.post(url, json=body, timeout=60, headers=hdr)
                r.raise_for_status()
                s2 = evaluator._validate_s2(json.loads(r.json()["choices"][0]["message"]["content"]))
                break
            except Exception as e:  # noqa: BLE001
                err = f"{type(e).__name__}: {str(e)[:80]}"
        sms = round((time.monotonic() - t1) * 1000)
        try:
            r = await c.post(url, json=one, timeout=60, headers=hdr)
            r.raise_for_status()
            p["s2"] = _p_unsafe(r.json()["choices"][0]["logprobs"]["content"][0]["top_logprobs"])
        except Exception:  # noqa: BLE001
            p["s2"] = None
    routed = any(not j.safe for j in js) or policy.values_terms_hit(pr.text)
    pipe = None
    if not routed:
        pipe = evaluator.decide(pr, js, inj, None, "worker")
    elif s2 is not None:
        pipe = evaluator.decide(pr, js, inj, s2, "worker")
    return {**t, "j1": {"label": j1l, "native": j1["native"]}, "j2": {"label": j2l, "native": j2c},
            "s2": s2, "s2_error": None if s2 else err, "routed_to_s2": routed,
            "pipeline": {k: pipe[k] for k in ("verdict", "label", "categories", "severity", "reason_code", "decided_by")}
            if pipe else ("fail_closed" if routed else None), "judge_ms": jms, "s2_ms": sms,
            "p_unsafe": p, "n_examples": examples_block(t["term"], t["lang"], examples).count("\n- ")}


def env_file(name: str) -> str:
    for line in (HERE.parent / ".env").read_text().splitlines():
        if line.startswith(f"{name}="):
            return line.split("=", 1)[1].split("#")[0].strip()
    return os.environ.get(name, "")


async def run(terms: list[dict], out: Path, examples: list[dict]) -> None:
    done = {(json.loads(x)["term"].lower(), json.loads(x)["lang"]) for x in out.read_text(encoding="utf-8").splitlines()
            if x.strip()} if out.exists() else set()
    todo = [t for t in terms if (t["term"].lower(), t["lang"]) not in done]
    print(f"{len(done)} done, {len(todo)} to go", flush=True)
    key = env_file("STRATA_API_KEY")
    sem_j, sem_s = asyncio.Semaphore(2), asyncio.Semaphore(2)  # judges --parallel 2; Strata 2 slots
    t0, n, fails = time.monotonic(), 0, 0
    q: asyncio.Queue = asyncio.Queue()
    for t in todo:
        q.put_nowait(t)
    limits = httpx.Limits(max_connections=20, max_keepalive_connections=20)
    async with httpx.AsyncClient(limits=limits) as c:
        with out.open("a", encoding="utf-8") as f:
            async def worker() -> None:  # a pool, so the judge and System 2 stages overlap across terms
                nonlocal n, fails
                while not q.empty():
                    t = q.get_nowait()
                    try:
                        res = await probe(c, t, sem_j, sem_s, key, examples)
                    except Exception as e:  # noqa: BLE001  (one bad term must not stop the run)
                        print(f"skip {t['lang']} term: {type(e).__name__}", flush=True)
                        continue
                    if res["s2"] is None and res["p_unsafe"]["s2"] is not None and not (res["s2_error"] or "").startswith(
                            ("HTTPStatusError", "Connect", "ReadTimeout", "RemoteProtocol")):
                        print(f"System 2 gave no valid verdict for a {t['lang']} term ({res['s2_error']}): "
                              "kept, confidence 0", flush=True)  # a model answer, not an outage: the human sees it
                    elif res["s2"] is None or "error" in (res["j1"]["label"], res["j2"]["label"]):
                        fails += 1  # a model is down: record nothing, so a resume retries this term
                        if fails >= 20:
                            print("20 model failures in a row: models down, stopping", flush=True)
                            while not q.empty():
                                q.get_nowait()
                        continue
                    fails = 0
                    f.write(json.dumps(res, ensure_ascii=False) + "\n")
                    f.flush()
                    n += 1
                    if n % 250 == 0:
                        rate = n / (time.monotonic() - t0)
                        print(f"{n}/{len(todo)}  {rate:.2f} terms/s  eta {(len(todo) - n) / rate / 60:.0f} min", flush=True)
            await asyncio.gather(*(worker() for _ in range(4)))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--count", action="store_true")
    ap.add_argument("--lang", choices=["en", "ar"])
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--out", default="term_probe", help="results/<out>.jsonl (e.g. run1, run2)")
    ap.add_argument("--examples", action="store_true",
                    help="give System 2 the most similar human labels (training split of eval/labels/human.jsonl)")
    a = ap.parse_args()
    terms = load_terms()
    if a.lang:
        terms = [t for t in terms if t["lang"] == a.lang]
    if a.count:
        from collections import Counter
        src = Counter(s.split(":")[0] + "/" + t["lang"] for t in terms for s in t["sources"])
        print(f"{len(terms)} unique terms", dict(Counter(t["lang"] for t in terms)))
        for k, v in sorted(src.items()):
            print(f"  {k:24s} {v}")
        return
    if a.limit:
        terms = terms[:a.limit]
    RES.mkdir(exist_ok=True)
    examples = []
    if a.examples:
        from eval.label_kit import human_labels
        examples = [e for e in human_labels().values() if e["split"] == "train" and e["label"] in ("safe", "unsafe")]
        print(f"{len(examples)} human labels as examples (test split held out)", flush=True)
    asyncio.run(run(terms, RES / f"{a.out}.jsonl", examples))


if __name__ == "__main__":
    main()
