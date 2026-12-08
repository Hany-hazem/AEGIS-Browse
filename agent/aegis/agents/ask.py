"""Ask AEGIS (/v1/ask): a short online-safety helper for the teen, scoped by age band and language.

question -> server re-clean -> harm judges + injection detector (the same worker job as classify) ->
System 2 under ask.v1.txt -> the judges again on the answer. Self-harm gets the hand-written help text and
hotlines, never model text. Nothing here is stored or logged: the caller keeps only a daily count."""
from __future__ import annotations

import re
from functools import lru_cache

from aegis.contracts import AskRequest, AskResponse
from aegis.guardrails import policy
from aegis.guardrails.redaction import Cleaner
from aegis.models import router
from aegis.agents.evaluator import J1_CHUNK, J1_MAX_CHUNKS, J2_CHARS, parse_judges

MAX_WORDS = 120
_LANG = {"en": "simple English", "ar-EG": "Egyptian Arabic (عامية مصرية), in Arabic script"}
_BAND_NOTE = {"8-12": " Very simple words and short sentences; always suggest asking a parent.",
              "13-15": "", "16-17": " You may explain a bit more, like to an older teen."}
_CTRL = re.compile(r"[\x00-\x08\x0b-\x1f\x7f​-‏‪-‮⁦-⁩]")


@lru_cache(maxsize=8)
def system_prompt(band: str, lang: str) -> str:
    tmpl = (policy.PROMPTS_DIR / "ask.v1.txt").read_text(encoding="utf-8")
    return tmpl.replace("{band_note}", _BAND_NOTE[band]).replace("{band}", band).replace("{language}", _LANG[lang])


def _text(key: str, lang: str) -> str:
    return policy.load("help_texts.yaml")["texts"][key][lang]


def _hotlines() -> list[str]:
    return list(policy.load("help_texts.yaml")["hotlines"].values())


def _judge_payload(text: str) -> dict:
    return {"text": text, "j1_chunk_chars": J1_CHUNK, "j1_max_chunks": J1_MAX_CHUNKS, "j2_chars": J2_CHARS,
            "lang": "und", "kind": "chat", "j2_extra_categories": policy.judge2_taxonomy_extra()}


def _flags(bundle: dict) -> tuple[bool, bool, set[str]]:
    """(injection, any judge unsafe, unsafe families)."""
    judges, inj = parse_judges(bundle)
    fams = set().union(*(j.unsafe_families() for j in judges))
    return inj["flagged"], any(j.label == "unsafe" for j in judges), fams


def plain(text: str) -> str:
    """Model output is plain text: no control/bidi characters, whitespace collapsed, at most MAX_WORDS words."""
    words = _CTRL.sub("", Cleaner().strip_special(text)).split()
    return " ".join(words[:MAX_WORDS]) + ("…" if len(words) > MAX_WORDS else "")


async def answer(req: AskRequest, settings: dict) -> AskResponse:
    """Raises WorkerUnavailable (judges or System 2 down); the endpoint turns it into a 503."""
    band, lang = settings.get("age_band", "13-15"), settings.get("language", "en")
    cl = Cleaner()
    q = cl.text(req.question, chat=True)
    page = f"{req.page.domain.strip().lower().rstrip('.')}{cl.path(req.page.path)}" if req.page else ""
    cl.report("ask")
    refused = AskResponse(kind="refused", text=_text("ask_refused", lang))
    help_ = AskResponse(kind="help", text=_text("self_harm_help", lang), hotlines=_hotlines())

    injection, _, fams = _flags(await router.judge_bundle(_judge_payload(q), deadline_s=router.TIMEOUTS["judge_bundle"]))
    if "self_harm" in fams:
        return help_
    if injection:
        return refused
    user = "<question>\n" + q + "\n</question>" + (f"\nThe child is on this site: {page}" if page else "")
    out = await router.ask([{"role": "system", "content": system_prompt(band, lang)}, {"role": "user", "content": user}])
    text = plain(out["answer"])
    if out["refused"] or not text:
        return refused
    # the answer goes through the same judges: a harmful answer is never shown (the model may be an abliterated mix)
    _, unsafe, fams = _flags(await router.judge_bundle(_judge_payload(text), deadline_s=router.TIMEOUTS["judge_bundle"]))
    if "self_harm" in fams:
        return help_
    return refused if unsafe else AskResponse(kind="answer", text=text)
