"""Per-task routing over the worker and the OpenRouter fallback (brief B7, ADR-09 rule 7, ADR-21)."""
from __future__ import annotations

import asyncio
import logging
import time
from collections import deque
from collections.abc import Callable
from typing import Any

from aegis.guardrails.policy import load
from aegis.models.openrouter import FallbackUnavailable, OpenRouter
from aegis.models.registry import NotAFault, WorkerUnavailable, registry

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


class Breaker:
    """Brief B7: 3 backend failures within 60 s open it for 30 s; while open the backend is skipped (ADR-33).
    Failures are not cleared when it opens, so one more failure right after the 30 s reopens it."""
    FAILS, WINDOW_S, OPEN_S = 3, 60.0, 30.0

    def __init__(self) -> None:
        self.fails: deque[float] = deque()
        self.open_until = 0.0

    def is_open(self) -> bool:
        return time.monotonic() < self.open_until

    def fail(self) -> None:
        now = time.monotonic()
        self.fails.append(now)
        while now - self.fails[0] > self.WINDOW_S:
            self.fails.popleft()
        if len(self.fails) >= self.FAILS:
            self.open_until = now + self.OPEN_S

    def ok(self) -> None:
        self.fails.clear()
        self.open_until = 0.0


# judges and the LLM fail separately on the worker (separate llama.cpp servers); digest shares the LLM's breaker
breakers = {"judges": Breaker(), "llm": Breaker(), "openrouter": Breaker()}
SYSTEM2_RETRY_MIN_LEFT_S = 2.0


async def _worker(key: str, task: str, payload: dict[str, Any], *, deadline_s: float,
                  needs: tuple[str, ...] = (), validate: Callable[[dict], dict] | None = None) -> dict[str, Any]:
    b = breakers[key]
    if b.is_open():
        raise NotAFault(f"{key} breaker open")
    try:
        out = await registry.run(task, payload, deadline_s=deadline_s, needs=needs)
    except NotAFault:
        raise
    except WorkerUnavailable:
        b.fail()
        raise
    if validate:
        try:
            out = validate(out)
        except WorkerUnavailable:  # bad output is a fault too (ADR-33), so check it before clearing
            b.fail()
            raise
    b.ok()
    return out


def validate_system2(out: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(out, dict):  # valid JSON but not an object (Gemma has no strict schema)
        raise WorkerUnavailable("system2 invalid output")
    props = SYSTEM2_SCHEMA["properties"]
    for k in ("label", "category", "severity", "reason_code", "action"):
        if out.get(k) not in props[k]["enum"]:
            raise WorkerUnavailable(f"system2 invalid {k}")
    out["injection_seen"] = bool(out.get("injection_seen"))
    return out


async def judge_bundle(payload: dict[str, Any], *, deadline_s: float) -> dict[str, Any]:
    """Both harm judges + injection detector as ONE worker job (ADR-07). Raises WorkerUnavailable.
    Needs only one judge up: the worker labels a down judge "error", which ADR-09 rule 1 sends to System 2."""
    if not any(registry.model_up(n) for n in JUDGE_NAMES):
        raise WorkerUnavailable("no judge up")
    return await _worker("judges", "judge_bundle", payload, deadline_s=min(deadline_s, TIMEOUTS["judge_bundle"]))


async def system2(messages: list[dict], *, deadline_s: float, allow_fallback: bool) -> tuple[dict[str, Any], str]:
    """Returns (verdict, source) with source 'worker' or 'fallback'. Raises WorkerUnavailable if neither works.
    B10 rule 1: a failed or invalid worker answer gets one retry if >= 2 s are left (not after a timeout:
    the model is busy or hung), then the fallback."""
    t0 = time.monotonic()
    for attempt in (1, 2):
        left = deadline_s - (time.monotonic() - t0)
        try:
            out = await _worker("llm", "generate_json", {"model": LLM_NAME, "messages": messages,
                                                         "schema": SYSTEM2_SCHEMA, "max_tokens": 120},
                                deadline_s=min(left, TIMEOUTS["system2"]), needs=(LLM_NAME,), validate=validate_system2)
            return out, "worker"
        except WorkerUnavailable as e:
            err = e
            # the hub's wait_for or the worker's own deadline ("generate_json failed: ReadTimeout")
            timed_out = isinstance(e.__cause__, asyncio.TimeoutError) or "Timeout" in str(e)
            if attempt == 2 or isinstance(e, NotAFault) or timed_out or \
                    deadline_s - (time.monotonic() - t0) < SYSTEM2_RETRY_MIN_LEFT_S:
                break
            log.warning("system2 worker answer failed (%s); retrying once", e)
    if not allow_fallback:
        raise err
    log.warning("system2 worker path failed (%s); trying fallback", err)
    b = breakers["openrouter"]
    if b.is_open():
        raise NotAFault("openrouter breaker open")
    left = deadline_s - (time.monotonic() - t0)  # what the worker attempts left of the classify budget
    if left <= 0.1:
        raise NotAFault("no time left for fallback")
    budget = min(left, TIMEOUTS["openrouter"])
    try:  # httpx's timeout is per phase (connect, each read): wait_for caps the whole call
        out = await asyncio.wait_for(openrouter.generate_json(messages, SYSTEM2_SCHEMA, timeout_s=budget), budget)
    except asyncio.TimeoutError as e:
        b.fail()  # a timeout is a real fault (ADR-33)
        raise WorkerUnavailable("fallback: timed out") from e
    except FallbackUnavailable as e:
        if str(e) not in ("disabled", "quota_exhausted", "rate_limited"):  # those are not faults: no call or own pause
            b.fail()
        raise WorkerUnavailable(f"fallback: {e}") from e
    try:
        out = validate_system2(out)
    except WorkerUnavailable as e:  # bad output is a fault (ADR-33): Gemma has no strict schema
        b.fail()
        raise WorkerUnavailable(f"fallback: {e}") from e
    b.ok()
    return out, "fallback"


async def digest(messages: list[dict], schema: dict[str, Any]) -> dict[str, Any]:
    """Worker only (ADR-21: no digest through OpenRouter); the caller falls back to the template digest.
    Raises WorkerUnavailable."""
    return await _worker("llm", "generate_json", {"model": LLM_NAME, "messages": messages, "schema": schema,
                                                  "max_tokens": 1400},  # sentences in two languages
                         deadline_s=TIMEOUTS["digest"], needs=(LLM_NAME,))


ASK_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {"refused": {"type": "boolean"}, "answer": {"type": "string", "maxLength": 900}},
    "required": ["refused", "answer"],
    "additionalProperties": False,
}


ASK_TIMEOUT_S = 8.0  # in code, not models.yaml: that file is in policy_version, so editing it empties the verdict cache


async def ask(messages: list[dict]) -> dict[str, Any]:
    """Ask AEGIS (/v1/ask). Worker only: a teen's own question never goes to OpenRouter (same rule as digest, ADR-21).
    Raises WorkerUnavailable."""
    def valid(out: dict) -> dict:
        if not isinstance(out, dict) or not isinstance(out.get("answer"), str):
            raise WorkerUnavailable("ask invalid output")
        return {"refused": bool(out.get("refused")), "answer": out["answer"]}
    return await _worker("llm", "generate_json", {"model": LLM_NAME, "messages": messages, "schema": ASK_SCHEMA,
                                                  "max_tokens": 300},
                         deadline_s=ASK_TIMEOUT_S, needs=(LLM_NAME,), validate=valid)


def fallback_state() -> str:
    return openrouter.state()
