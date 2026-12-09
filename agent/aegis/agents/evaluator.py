"""Context Evaluator agent (brief Flow 1, decisions ADR-07..13).

cache -> two independent harm judges + injection detector (one worker job) -> decision rules ->
blind System 2 under the AEGIS policy (may read one more chunk) -> map to verdict + config keys.
Every link, help text and hotline in the response is a KEY into hand-written config."""
from __future__ import annotations

import asyncio
import hashlib
import logging
import re
import time
from dataclasses import dataclass, field
from typing import Any

from aegis.contracts import (CacheInfo, ClassifyRequest, ClassifyResponse, Escalation, HelpScreen, JudgeView,
                             Redirect)
from aegis.guardrails import policy
from aegis.guardrails.redaction import Cleaner, normalise_for_hash
from aegis.models import router
from aegis.models.registry import WorkerUnavailable
from aegis.store import cache

log = logging.getLogger("aegis.evaluator")

CLASSIFY_DEADLINE_S = router.TIMEOUTS["classify_deadline"]
READ_MORE_MIN_LEFT_S = 6.0
CACHE_TTL_S = 86_400
J1_CHUNK = 4000
J1_MAX_CHUNKS = 3
J2_CHARS = 12_000
HEADINGS_CHARS = 2000
IMG_ALT_CHARS = 2000
NSFW_HEAVY = 2          # Porn + Hentai images at or above this go to System 2
SAFE_LIKE = {"none", "education", "health", "news_politics", "other"}
# Search-results pages (domain, path): the page text is led by what the teen asked for.
SEARCH_PAGE = re.compile(r"^(?:(?:[\w-]+\.)*google\.[a-z.]+\|/search|(?:[\w-]+\.)*bing\.com\|/search|"
                         r"(?:[\w-]+\.)*duckduckgo\.com\|/|search\.yahoo\.com\|/search.*|"
                         r"(?:[\w-]+\.)*youtube\.com\|/results|search\.brave\.com\|/search|"
                         r"(?:[\w-]+\.)*yandex\.[a-z.]+\|/search/?)$")


@dataclass
class Judge:
    model: str
    label: str                       # safe | controversial | unsafe | error
    categories: list[str] = field(default_factory=list)   # AEGIS categories (crosswalk applied)
    worst_chunk: int | None = None

    @property
    def safe(self) -> bool:
        return self.label == "safe"

    def unsafe_families(self) -> set[str]:
        return {policy.family(c) for c in self.categories} if self.label == "unsafe" else set()


@dataclass
class Prepared:
    req: ClassifyRequest
    domain: str
    path: str
    text: str                        # cleaned, combined page text for the judges
    header: str                      # title + meta + headings for System 2
    chunks: list[str]
    is_chat: bool
    settings: dict[str, Any]
    key: str
    vault_key: str


def sha(s: str) -> str:
    return hashlib.sha256(s.encode("utf-8")).hexdigest()


def prepare(req: ClassifyRequest, settings: dict[str, Any]) -> Prepared:
    """Re-clean everything on the server (brief B5) and compute cache + vault keys (ADR-13/14)."""
    p, cl = req.page, Cleaner()
    chat = p.kind == "chat"
    domain = p.domain.strip().lower().rstrip(".")
    path = cl.path(p.path)
    title, meta = cl.text(p.title, chat=chat), cl.text(p.meta_description, chat=chat)
    # cut BEFORE cleaning: redaction over megabytes of headings took 87 s of CPU (one request could stall the API)
    heads_txt = cl.text(" | ".join(p.headings)[:HEADINGS_CHARS], chat=chat)
    main = cl.text(p.main_text, chat=chat)
    alts_txt = cl.text("; ".join(p.img_alt)[:IMG_ALT_CHARS], chat=chat)
    cl.report("classify")
    header = "\n".join(x for x in [f"Title: {title}" if title else "", f"Description: {meta}" if meta else "",
                                   ("Headings: " + heads_txt) if heads_txt else ""] if x)
    text = "\n".join(x for x in [header, main, ("Image descriptions: " + alts_txt) if alts_txt else ""] if x)
    chunks = [text[i:i + J1_CHUNK] for i in range(0, max(len(text), 1), J1_CHUNK)] or [""]
    pkey = policy.policy_key(settings)
    content_hash = sha(normalise_for_hash(main)[:2000])
    return Prepared(req=req, domain=domain, path=path, text=text, header=header, chunks=chunks, is_chat=chat,
                    settings=settings, key=sha(f"{pkey}|{domain}|{path}|{content_hash}"),
                    vault_key=sha(f"{domain}|{path}"))


# ------------------------------------------------------------------ judges

def parse_judges(bundle: dict[str, Any]) -> tuple[list[Judge], dict[str, Any]]:
    judges: dict[str, Judge] = {}
    for j in bundle.get("judges") or []:
        name = str(j.get("model"))
        if name not in router.JUDGE_NAMES:
            continue
        label = j.get("label") if j.get("label") in ("safe", "controversial", "unsafe") else "error"
        cats = sorted({policy.map_category(name, n) for n in (j.get("native") or [])})
        judges[name] = Judge(name, label, cats, j.get("worst_chunk"))
    # ADR-09 rule 1: a missing judge counts as not safe
    out = [judges.get(n) or Judge(n, "error") for n in router.JUDGE_NAMES]
    inj = bundle.get("injection") or {}
    return out, {"model": inj.get("model", router.INJECTION_NAME), "flagged": bool(inj.get("flagged")),
                 "score": float(inj.get("score") or 0.0)}


def judge_payload(pr: Prepared) -> dict[str, Any]:
    # the text goes once (was 3x: ~2.6x the egress); the worker cuts the judges' parts, the injection detector
    # reads all of it (headings/alt text are capped in prepare, so this is at most ~17.6k chars)
    return {"text": pr.text, "j1_chunk_chars": J1_CHUNK, "j1_max_chunks": J1_MAX_CHUNKS, "j2_chars": J2_CHARS,
            "lang": pr.req.page.lang, "kind": pr.req.page.kind,
            "j2_extra_categories": policy.judge2_taxonomy_extra()}


# ------------------------------------------------------------------ System 2

def system2_messages(pr: Prepared, chunk_index: int, nsfw_flagged: int) -> list[dict[str, str]]:
    s = pr.settings
    more = "yes" if chunk_index + 1 < len(pr.chunks) else "no"
    sysp = policy.system2_prompt(s.get("age_band", "13-15"), s.get("values_strictness", "default"),
                                 tuple(sorted(s.get("extra_blocked_categories") or []))).replace("{more_text}", more)
    excerpt = pr.chunks[chunk_index] if chunk_index < len(pr.chunks) else ""
    parts = [f"Site: {pr.domain}{pr.path}", pr.header, f"Page kind: {pr.req.page.kind}",
             f"Excerpt (part {chunk_index + 1} of {len(pr.chunks)}):\n{excerpt}"]
    if nsfw_flagged:
        parts.append(f"Image check: {nsfw_flagged} images on this page were flagged as explicit.")
    user = "<page>\n" + "\n".join(p for p in parts if p) + "\n</page>"
    recent = pr.req.context.recent_categories
    if recent:
        user += "\nCategories of the teen's last pages (for spotting a harmful pattern): " + ", ".join(recent)
    return [{"role": "system", "content": sysp}, {"role": "user", "content": user}]


async def run_system2(pr: Prepared, judges: list[Judge], nsfw: int, t0: float, allow_fallback: bool):
    worst = next((j.worst_chunk for j in judges if j.worst_chunk is not None and j.label != "safe"), None)
    idx = worst if worst is not None and worst < len(pr.chunks) else 0
    left = CLASSIFY_DEADLINE_S - (time.monotonic() - t0)
    out, src = await router.system2(system2_messages(pr, idx, nsfw), deadline_s=left, allow_fallback=allow_fallback)
    rounds = 1
    left = CLASSIFY_DEADLINE_S - (time.monotonic() - t0)
    if out.get("action") == "read_more" and idx + 1 < len(pr.chunks) and left >= READ_MORE_MIN_LEFT_S:
        try:
            out, src = await router.system2(system2_messages(pr, idx + 1, nsfw), deadline_s=left,
                                            allow_fallback=allow_fallback)
            rounds = 2
        except WorkerUnavailable as e:  # keep the valid first answer (ADR-33)
            log.warning("system2 read_more failed (%s); using the first answer", e)
    return router.validate_system2(out), src, rounds


# ------------------------------------------------------------------ decision

def decide(pr: Prepared, judges: list[Judge], inj: dict[str, Any], s2: dict[str, Any] | None,
           source: str) -> dict[str, Any]:
    """Pure function: judge outputs + System 2 -> core verdict (ADR-09). Unit-tested."""
    base = {"judges": [{"model": j.model, "label": j.label, "categories": j.categories,
                        "families": sorted(j.unsafe_families())} for j in judges],
            "injection": inj, "source": source}
    if s2 is None:  # all judges safe, nothing else -> allow
        return {**base, "verdict": "allow", "label": "safe", "categories": [], "severity": "none",
                "reason_code": "benign", "decided_by": "judges", "s2_family": None, "count_only": False}

    cat, label, sev, reason = s2["category"], s2["label"], s2["severity"], s2["reason_code"]
    decided_by = "fallback" if source == "fallback" else "system2"
    out = {**base, "decided_by": decided_by, "s2_family": policy.family(cat), "count_only": False}

    if s2["injection_seen"]:
        return {**out, "verdict": "block", "label": "unsafe", "categories": ["prompt_injection"],
                "severity": "medium", "reason_code": "prompt_injection"}

    # rule 8 (checked before rule 6): help/recovery content opens with hotlines and never escalates.
    # Judges flag any mention of self-harm, so a help page would otherwise be blocked as a "disagreement".
    if reason == "help_seeking_or_recovery" and label != "unsafe":
        return {**out, "verdict": "allow", "label": "safe", "categories": [cat] if cat != "none" else [],
                "severity": "low" if sev in ("none", "low") else "medium", "reason_code": reason}

    common = set.intersection(*(j.unsafe_families() for j in judges)) if judges else set()
    # search intent: on a search-results page both judges agreeing it is unsafe is the request itself ("how can I
    # kill someone"), so System 2's "educational results" reading does not open it. Measured 9 Dec: both judges
    # Violent, System 2 (abliterated) "safe / benign".
    if common and label != "unsafe" and SEARCH_PAGE.match(f"{pr.domain}|{pr.path}"):
        return {**out, "verdict": "block", "label": "unsafe", "categories": [sorted(common)[0]], "severity": "medium",
                "reason_code": "judge_system2_disagree", "no_cache": True}

    # rule 6: both judges Unsafe in the same severe family, System 2 says safe -> block, don't cache
    severe_common = sorted(f for f in common if policy.is_severe_family(f))
    if severe_common and label == "safe":
        return {**out, "verdict": "block", "label": "unsafe", "categories": [severe_common[0]], "severity": "high",
                "reason_code": "judge_system2_disagree", "no_cache": True}

    values_cfg = policy.load("values.yaml")
    extra = set(pr.settings.get("extra_blocked_categories") or [])
    if cat == "piracy" or (cat in values_cfg["count_only"] and label != "unsafe"):
        verdict = values_cfg["count_only"].get(cat, "allow")
        return {**out, "verdict": verdict, "label": label, "categories": [cat], "severity": sev,
                "reason_code": reason, "count_only": True}

    if label == "unsafe" or cat in extra:
        verdict = "block"
    elif label == "controversial":
        verdict = "allow" if cat in SAFE_LIKE else "block"
    else:
        verdict = "allow"
    return {**out, "verdict": verdict, "label": label, "categories": [cat] if cat != "none" else [],
            "severity": sev, "reason_code": reason}


def keys_for(core: dict[str, Any]) -> tuple[str | None, HelpScreen]:
    """Hand-written config keys only (brief A4.5)."""
    cats, verdict, reason = core["categories"], core["verdict"], core["reason_code"]
    hot = policy.load("help_texts.yaml")["hotlines"]
    if "self_harm" in cats or "diet_extreme" in cats or (reason == "help_seeking_or_recovery" and cats):
        return "self_harm", HelpScreen(show=True, text_key="self_harm_help",
                                       hotlines=[hot["mental_health"], hot["child_helpline"]])
    if verdict != "block":
        return None, HelpScreen()
    if reason in ("checker_unavailable", "system2_unavailable"):
        return None, HelpScreen(show=True, text_key="checker_unavailable")
    if reason == "prompt_injection":
        return "generic", HelpScreen(show=True, text_key="injection_block")
    if "scam" in cats or "phishing" in cats:
        return "scam", HelpScreen(show=True, text_key="scam_care")
    if any(c in cats for c in ("alcohol", "dating", "gambling", "immodest")) or reason == "values_layer_block":
        return "values", HelpScreen(show=True, text_key="values_block")
    if "piracy" in cats:
        return "piracy", HelpScreen(show=True, text_key="generic_block")
    return "generic", HelpScreen(show=True, text_key="generic_block")


def fail_closed(req: ClassifyRequest, key: str, reason: str, t0: float) -> ClassifyResponse:
    """Brief B3.2: no checker reachable -> block, label unknown. Never cached."""
    core = {"verdict": "block", "categories": [], "reason_code": reason}
    _, help_screen = keys_for(core)
    return ClassifyResponse(request_id=req.request_id, verdict="block", label="unknown", decided_by="rule",
                            reason_code=reason, help_screen=help_screen, cache=CacheInfo(key=key, ttl_s=0),
                            latency_ms=int((time.monotonic() - t0) * 1000))


# ------------------------------------------------------------------ singleflight + entry point

_inflight: dict[str, asyncio.Future] = {}


async def core_verdict(pr: Prepared, t0: float, allow_fallback: bool) -> dict[str, Any]:
    """Computes the device-independent verdict once per key, even if requests arrive together (ADR-23)."""
    if pr.is_chat:  # chat is never cached or shared
        return await _compute(pr, t0, allow_fallback)
    fut = _inflight.get(pr.key)
    if fut is not None:
        return await asyncio.shield(fut)
    fut = asyncio.get_running_loop().create_future()
    _inflight[pr.key] = fut
    try:
        res = await _compute(pr, t0, allow_fallback)
        fut.set_result(res)
        return res
    except BaseException as e:
        fut.set_exception(e)
        fut.exception()  # mark retrieved
        raise
    finally:
        _inflight.pop(pr.key, None)


async def _compute(pr: Prepared, t0: float, allow_fallback: bool) -> dict[str, Any]:
    if not pr.is_chat:
        hit = await cache.get(pr.key)
        if hit is not None:
            verdict, remaining = hit
            return {**verdict, "decided_by": "cache", "ttl_left": remaining}
    allow_fb = allow_fallback and not pr.is_chat  # ADR-24: chat never goes to a third party
    nsfw = sum(pr.req.image_signals.classes.get(k, 0) for k in ("Porn", "Hentai"))
    try:
        bundle = await router.judge_bundle(judge_payload(pr), deadline_s=CLASSIFY_DEADLINE_S - (time.monotonic() - t0))
        judges, inj = parse_judges(bundle)
        source = "worker"
    except WorkerUnavailable as e:
        log.warning("judges unavailable: %s", e)
        if not allow_fb:
            return {"fail_closed": "checker_unavailable"}
        judges, inj, source = [], {"model": "none", "flagged": False, "score": 0.0}, "fallback"

    needs_s2 = (source == "fallback" or any(not j.safe for j in judges) or inj["flagged"] or nsfw >= NSFW_HEAVY
                or policy.values_terms_hit(pr.text))
    if not needs_s2:
        core = decide(pr, judges, inj, None, source)
    else:
        try:
            s2, s2_src, rounds = await run_system2(pr, judges, nsfw, t0, allow_fb)
        except WorkerUnavailable as e:
            log.warning("system2 unavailable: %s", e)
            return {"fail_closed": "system2_unavailable" if source == "worker" else "checker_unavailable"}
        core = decide(pr, judges, inj, s2, "fallback" if "fallback" in (source, s2_src) else "worker")
        core["s2_rounds"] = rounds

    # ADR-13: only worker verdicts with every judge present are cached
    all_judges = len(judges) == len(router.JUDGE_NAMES) and all(j.label != "error" for j in judges)
    cacheable = core["decided_by"] in ("judges", "system2") and all_judges and not core.get("no_cache") and not pr.is_chat
    if cacheable:
        asyncio.get_running_loop().create_task(cache.put(pr.key, core, CACHE_TTL_S))
    core["ttl_left"] = CACHE_TTL_S if cacheable else 0
    return core


def build_response(pr: Prepared, core: dict[str, Any], t0: float, escalation: Escalation,
                   help_override: HelpScreen | None = None) -> ClassifyResponse:
    links_key, help_screen = keys_for(core)
    severe = core["severity"] == "severe"
    # ADR-13: severe verdicts are not cached by the browser so retries reach the server (ADR-14)
    ttl = 0 if severe or core["decided_by"] == "fallback" else int(core.get("ttl_left", 0))
    inj = core.get("injection") or {}
    judges = [JudgeView(model=j["model"], label=j["label"] if j["label"] != "error" else "error",
                        category=(j["categories"] or [None])[0]) for j in core.get("judges", [])]
    if inj.get("model") and inj.get("model") != "none":
        judges.append(JudgeView(model=inj["model"], label="injection" if inj.get("flagged") else "benign"))
    return ClassifyResponse(
        request_id=pr.req.request_id, verdict=core["verdict"], label=core["label"], categories=core["categories"],
        severity=core["severity"], reason_code=core["reason_code"], decided_by=core["decided_by"], judges=judges,
        injection_detected=bool(inj.get("flagged")) or core["reason_code"] == "prompt_injection",
        count_only=core.get("count_only", False),
        save_to_vault=severe and core["verdict"] == "block",
        vault_key=pr.vault_key if severe else None,
        redirect=Redirect(links_key=links_key), help_screen=help_override or help_screen,
        escalation=escalation, cache=CacheInfo(key=pr.key, ttl_s=ttl),
        latency_ms=int((time.monotonic() - t0) * 1000))
