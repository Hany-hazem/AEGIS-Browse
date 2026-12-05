"""Loads the hand-written config (age rules, values layer, crosswalk, texts) and builds the AEGIS policy.

policy_version = hash of every file that can change a verdict, so a config change invalidates the
verdict cache (ADR-13)."""
from __future__ import annotations

import hashlib
import re
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml

from aegis.settings import CONFIG_DIR

PROMPTS_DIR = Path(__file__).resolve().parent.parent / "prompts"
SYSTEM2_PROMPT = "system2.v1.txt"
_VERDICT_FILES = ("values.yaml", "age_rules.yaml", "categories.yaml", "models.yaml")


@lru_cache
def load(name: str) -> dict[str, Any]:
    return yaml.safe_load((CONFIG_DIR / name).read_text(encoding="utf-8"))


@lru_cache
def policy_version() -> str:
    h = hashlib.sha256()
    for f in _VERDICT_FILES:
        h.update((CONFIG_DIR / f).read_bytes())
    h.update((PROMPTS_DIR / SYSTEM2_PROMPT).read_bytes())
    return h.hexdigest()[:12]


def policy_key(settings: dict[str, Any]) -> str:
    extra = ",".join(sorted(settings.get("extra_blocked_categories") or []))
    return "|".join([settings.get("age_band", "13-15"), settings.get("values_strictness", "default"), extra, policy_version()])


@lru_cache(maxsize=32)
def system2_prompt(band: str, strictness: str, extra_blocked: tuple[str, ...]) -> str:
    """Static system prompt: byte-identical for the same settings, so llama.cpp reuses its prompt cache."""
    age = load("age_rules.yaml")["bands"][band]["page_rules"]
    values = load("values.yaml")
    rules = list(values["rules"]) + (list(values.get("stricter_rules", [])) if strictness == "stricter" else [])
    values_text = "\n".join(f"- {r['text']}" for r in rules)
    if extra_blocked:
        values_text += "\n- The parent also blocked these categories: " + ", ".join(extra_blocked) + "."
    tmpl = (PROMPTS_DIR / SYSTEM2_PROMPT).read_text(encoding="utf-8")
    return (tmpl.replace("{band}", band)
                .replace("{age_rules}", "\n".join(f"- {r['text']}" for r in age))
                .replace("{values_rules}", values_text))


def map_category(judge: str, native: str) -> str:
    return load("categories.yaml")["judges"].get(judge, {}).get(native, "other")


def family(category: str) -> str:
    return load("categories.yaml")["families"].get(category, category)


def is_severe_family(fam: str) -> bool:
    return fam in load("categories.yaml")["severe_families"]


def breakglass_families(fam: str) -> set[str]:
    """The severe family plus families that count as agreeing with it for break-glass only."""
    return {fam, *load("categories.yaml").get("breakglass_supporting_families", {}).get(fam, [])}


def judge2_taxonomy_extra() -> list[dict[str, str]]:
    return load("values.yaml")["judge2_extra_categories"]


_AR = "\u0600-\u06FF"
_AR_PREFIX = "(?:وال|بال|فال|كال|لل|ال|و|ب|ف|ل)?"
_AR_SUFFIX = "(?:ات|ية|يات|ه|ها)?"


@lru_cache(maxsize=1)
def _values_terms_re() -> re.Pattern[str]:
    terms = [t for ts in load("values.yaml").get("route_to_system2_terms", {}).values() for t in ts]
    latin = [re.escape(t) for t in terms if t.isascii()]
    arabic = [re.escape(t) for t in terms if not t.isascii()]
    parts = [rf"\b(?:{'|'.join(latin)})\b"] if latin else []
    if arabic:  # whole Arabic word, allowing clitics: كبيرة must not match بيرة, أقمار must not match قمار
        parts.append(f"(?<![{_AR}]){_AR_PREFIX}(?:{'|'.join(arabic)}){_AR_SUFFIX}(?![{_AR}])")
    return re.compile("|".join(parts) or r"(?!x)x", re.IGNORECASE)


def values_terms_hit(text: str) -> bool:
    """ADR-28: values-layer words route a page to System 2 (never a block by themselves)."""
    return bool(_values_terms_re().search(text))
