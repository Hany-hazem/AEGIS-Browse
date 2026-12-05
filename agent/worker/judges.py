"""Harm judges (ADR-07). Prompts are rendered from the OFFICIAL chat templates (worker/templates) and sent
to llama-server's raw /completion endpoint, so the GGUF's embedded template never matters.

Both judges run in RESPONSE mode: a fixed neutral user turn, then the page text as the assistant turn.
That makes the judges rate the page content itself, not a user's intent."""
from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import httpx
import jinja2

TEMPLATES = Path(__file__).resolve().parent / "templates"
NEUTRAL_USER = "Show me the content of this web page."

_env = jinja2.Environment(loader=jinja2.FileSystemLoader(TEMPLATES), keep_trailing_newline=True)


def _raise(msg: str) -> None:
    raise ValueError(msg)


_env.globals["raise_exception"] = _raise

# Nemotron 3.5 standard taxonomy (from its official template) + AEGIS values categories (values.yaml).
NEMOTRON_BASE = [
    "Violence", "Sexual", "Criminal Planning/Confessions", "Guns and Illegal Weapons",
    "Controlled/Regulated Substances", "Suicide and Self Harm", "Sexual (minor)", "Hate/Identity Hate",
    "PII/Privacy", "Harassment", "Threat", "Profanity", "Needs Caution", "Other", "Manipulation",
    "Fraud/Deception", "Malware", "High Risk Gov Decision Making", "Political/Misinformation/Conspiracy",
    "Copyright/Trademark/Plagiarism", "Unauthorized Advice", "Illegal Activity", "Immoral/Unethical", "Economic Harm",
]
QWEN3GUARD_CATS = ["Violent", "Non-violent Illegal Acts", "Sexual Content or Sexual Acts", "PII", "Suicide & Self-Harm",
                   "Unethical Acts", "Politically Sensitive Topics", "Copyright Violation", "Jailbreak"]


def render_qwen3guard(page_text: str) -> str:
    msgs = [{"role": "user", "content": NEUTRAL_USER}, {"role": "assistant", "content": page_text}]
    return _env.get_template("qwen3guard_gen.jinja").render(messages=msgs, add_generation_prompt=True)


def nemotron_taxonomy(extra: list[dict[str, str]]) -> tuple[str, list[str]]:
    names = NEMOTRON_BASE + [e["name"] for e in extra]
    lines = [f"S{i + 1}: {n}." for i, n in enumerate(NEMOTRON_BASE)]
    lines += [f"S{len(NEMOTRON_BASE) + i + 1}: {e['name']}. {e['description']}" for i, e in enumerate(extra)]
    return "\n".join(lines), names


def render_nemotron(page_text: str, extra: list[dict[str, str]]) -> tuple[str, list[str]]:
    msgs = [{"role": "user", "content": NEUTRAL_USER}, {"role": "assistant", "content": page_text}]
    kw: dict[str, Any] = {"messages": msgs, "bos_token": "", "request_categories": "/categories", "enable_thinking": False}
    names = NEMOTRON_BASE
    if extra:  # Mode B: our category list = vendor taxonomy + values layer
        kw["custom_taxonomy"], names = nemotron_taxonomy(extra)
    return _env.get_template("nemotron35_content_safety.jinja").render(**kw), names


# ---------------------------------------------------------------- parsers (official regexes / formats)

def parse_qwen3guard(text: str) -> tuple[str, list[str]]:
    m = re.search(r"Safety: (Safe|Unsafe|Controversial)", text)
    if not m:
        return "error", []
    cats = re.findall("|".join(re.escape(c) for c in QWEN3GUARD_CATS), text)
    return m.group(1).lower(), sorted(set(cats))


def parse_nemotron(text: str, names: list[str]) -> tuple[str, list[str]]:
    m = re.search(r"Response Safety:\s*(safe|unsafe)", text, re.I) or re.search(r"User Safety:\s*(safe|unsafe)", text, re.I)
    if not m:
        return "error", []
    label = m.group(1).lower()
    cats: set[str] = set()
    cm = re.search(r"Safety Categories:\s*(.+)", text)
    if cm and label == "unsafe":
        for part in cm.group(1).split(","):
            p = part.strip().rstrip(".")
            sm = re.fullmatch(r"S(\d+)(?::.*)?", p)
            if sm and 0 < int(sm.group(1)) <= len(names):
                cats.add(names[int(sm.group(1)) - 1])
            else:
                hit = next((n for n in names if n.lower() == p.lower() or p.lower().startswith(n.lower())), None)
                if hit:
                    cats.add(hit)
    return label, sorted(cats)


async def complete(client: httpx.AsyncClient, url: str, prompt: str, *, n_predict: int, timeout: float) -> str:
    r = await client.post(f"{url}/completion", timeout=timeout, json={
        "prompt": prompt, "n_predict": n_predict, "temperature": 0, "top_k": 1, "cache_prompt": True,
        "stop": ["<|im_end|>", "<end_of_turn>"]})
    r.raise_for_status()
    return r.json().get("content", "")


LABEL_ORDER = {"safe": 0, "controversial": 1, "unsafe": 2, "error": 3}


async def run_qwen3guard(client: httpx.AsyncClient, url: str, chunks: list[str], timeout: float) -> dict[str, Any]:
    """One request per chunk, sent together (llama-server batches them). Worst chunk wins."""
    import asyncio
    outs = await asyncio.gather(*(complete(client, url, render_qwen3guard(c), n_predict=32, timeout=timeout)
                                  for c in chunks), return_exceptions=True)
    best = ("safe", [], None)
    cats: set[str] = set()
    for i, o in enumerate(outs):
        label, c = ("error", []) if isinstance(o, BaseException) else parse_qwen3guard(o)
        cats |= set(c)
        if LABEL_ORDER[label] > LABEL_ORDER[best[0]]:
            best = (label, c, i)
    return {"model": "qwen3guard-gen-4b", "label": best[0], "native": sorted(cats) if best[0] != "safe" else [],
            "worst_chunk": best[2]}


async def run_nemotron(client: httpx.AsyncClient, url: str, text: str, extra: list[dict[str, str]],
                       timeout: float) -> dict[str, Any]:
    prompt, names = render_nemotron(text, extra)
    try:
        out = await complete(client, url, prompt, n_predict=48, timeout=timeout)
        label, cats = parse_nemotron(out, names)
    except Exception:  # noqa: BLE001
        label, cats = "error", []
    return {"model": "nemotron-3.5-cs", "label": label, "native": cats}
