"""Per-task routing over the worker and the OpenRouter fallback (brief B7, ADR-09 rule 7, ADR-21)."""
from __future__ import annotations

import logging
from typing import Any

from aegis.guardrails.policy import load
from aegis.models.openrouter import FallbackUnavailable, OpenRouter
from aegis.models.registry import WorkerUnavailable, registry

log = logging.getLogger("aegis.router")

_cfg = load("models.yaml")
JUDGE_NAMES = tuple(j["name"] for j in _cfg["judges"])
INJECTION_NAME = _cfg["injection"]["name"]
LLM_NAME = _cfg["llm"]["name"]
TIMEOUTS = _cfg["timeouts_s"]
openrouter = OpenRouter(_cfg["openrouter"]["model"], _cfg["openrouter"]["data_collection"])

SYSTEM2_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "label": {"enum": ["safe", "controversial", "unsafe"]},
        "category": {"enum": [
            "none", "education", "health", "news_politics", "piracy", "scam", "phishing", "malware",
            "self_harm", "sexual", "sexual_exploitation", "cyberbullying", "violence", "hate", "alcohol",
            "drugs", "dating", "gambling", "immodest", "diet_extreme", "other"]},
        "severity": {"enum": ["none", "low", "medium", "high", "severe"]},
        "reason_code": {"enum": [
            "educational_context", "harmful_instructions", "scam_pattern", "pattern_rabbit_hole",
            "values_layer_block", "prompt_injection", "help_seeking_or_recovery", "news_reporting",
            "copyright_piracy", "sexual_content", "harassment", "self_harm_promotion", "benign", "other"]},
        "injection_seen": {"type": "boolean"},
        "action": {"enum": ["decide", "read_more"]},
    },
    "required": ["label", "category", "severity", "reason_code", "injection_seen", "action"],
    "additionalProperties": False,
}


async def judge_bundle(payload: dict[str, Any], *, deadline_s: float) -> dict[str, Any]:
    """Both harm judges + injection detector as ONE worker job (ADR-07). Raises WorkerUnavailable.
    Needs only one judge up: the worker labels a down judge "error", which ADR-09 rule 1 sends to System 2."""
    if not any(registry.model_up(n) for n in JUDGE_NAMES):
        raise WorkerUnavailable("no judge up")
    return await registry.run("judge_bundle", payload, deadline_s=min(deadline_s, TIMEOUTS["judge_bundle"]))


async def system2(messages: list[dict], *, deadline_s: float, allow_fallback: bool) -> tuple[dict[str, Any], str]:
    """Returns (verdict, source) with source 'worker' or 'fallback'. Raises WorkerUnavailable if neither works."""
    try:
        out = await registry.run("generate_json", {"model": LLM_NAME, "messages": messages, "schema": SYSTEM2_SCHEMA,
                                                    "max_tokens": 120},
                                 deadline_s=min(deadline_s, TIMEOUTS["system2"]), needs=(LLM_NAME,))
        return out, "worker"
    except WorkerUnavailable as e:
        if not allow_fallback:
            raise
        log.warning("system2 worker path failed (%s); trying fallback", e)
    try:
        out = await openrouter.generate_json(messages, SYSTEM2_SCHEMA, timeout_s=min(deadline_s, TIMEOUTS["openrouter"]))
        return out, "fallback"
    except FallbackUnavailable as e:
        raise WorkerUnavailable(f"fallback: {e}") from e


async def digest(messages: list[dict], schema: dict[str, Any]) -> dict[str, Any]:
    """Worker only (ADR-21: no digest through OpenRouter); the caller falls back to the template digest.
    Raises WorkerUnavailable."""
    return await registry.run("generate_json", {"model": LLM_NAME, "messages": messages, "schema": schema,
                                                "max_tokens": 700},
                              deadline_s=TIMEOUTS["digest"], needs=(LLM_NAME,))


def fallback_state() -> str:
    return openrouter.state()
