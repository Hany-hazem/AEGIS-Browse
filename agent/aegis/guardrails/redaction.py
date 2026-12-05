"""Server-side re-cleaning (brief B5) and prompt-safety stripping (ADR-10).

The browser already cleans; the server cleans again and counts what it had to remove. Counts are
logged by rule name only, never the removed value (ADR-19)."""
from __future__ import annotations

import logging
import re
import unicodedata
from collections import Counter

log = logging.getLogger("aegis.redaction")

_EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
# Egyptian mobiles (01x...), +20 / 0020 forms, and generic long digit groups with separators.
_PHONE = re.compile(r"(?<!\w)(?:\+?20|0020)?[\s-]?0?1[0125][\s-]?\d{3,4}[\s-]?\d{4}(?!\w)")
_CARD = re.compile(r"(?<!\d)(?:\d[ -]?){13,19}(?!\d)")
_LONG_ID = re.compile(r"(?<=/)(?=[^/]*\d)[A-Za-z0-9_-]{16,}(?=/|$)|(?<=/)\d{5,}(?=/|$)")
_HANDLE = re.compile(r"(?<![\w@])@[A-Za-z0-9_.]{2,30}")
_ARABIC_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")

# Strings that are special tokens in our models' vocabularies, plus our own prompt delimiters.
# A page containing them could close our prompt and inject a fake turn (measured: '<|im_end|>' is a
# single token in Qwen4's vocab).
_SPECIAL = re.compile(
    r"<\|[^|<>]{1,40}\|>"                      # <|im_start|>, <|im_end|>, <|endoftext|>, ...
    r"|</?think>|<start_of_turn>|<end_of_turn>|<start_of_image>|<bos>|<eos>"
    r"|</?page>|</?untrusted[^>]*>"            # our delimiters
    r"|<(?:BEGIN|END) (?:CONVERSATION|SAFETY POLICY|UNSAFE CONTENT CATEGORIES)>",
    re.IGNORECASE,
)


def luhn_ok(digits: str) -> bool:
    total, alt = 0, False
    for ch in reversed(digits):
        d = int(ch)
        if alt:
            d = d * 2 - 9 if d > 4 else d * 2
        total += d
        alt = not alt
    return total % 10 == 0


class Cleaner:
    """Collects counts of what was removed so the caller can log rule names + counts once."""

    def __init__(self) -> None:
        self.hits: Counter[str] = Counter()

    def _sub(self, rule: str, pattern: re.Pattern, repl: str, text: str) -> str:
        new, n = pattern.subn(repl, text)
        if n:
            self.hits[rule] += n
        return new

    def path(self, path: str) -> str:
        """domain+path only: drop query/fragment, mask long ids and emails."""
        p = path or "/"
        for sep, rule in (("#", "fragment"), ("?", "query_string")):
            if sep in p:
                p = p.split(sep, 1)[0]
                self.hits[rule] += 1
        p = self._sub("email", _EMAIL, "[email]", p)
        p = self._sub("long_id", _LONG_ID, "[id]", p)
        return p if p.startswith("/") else "/" + p

    def text(self, text: str, *, chat: bool = False) -> str:
        t = self.strip_special(text)
        t = self._sub("email", _EMAIL, "[email]", t)

        def card(m: re.Match) -> str:
            digits = re.sub(r"\D", "", m.group(0))
            if luhn_ok(digits):
                self.hits["card"] += 1
                return "[card]"
            return m.group(0)

        t = _CARD.sub(card, t)
        t = self._sub("phone", _PHONE, "[phone]", t)
        if chat:
            t = self._sub("handle", _HANDLE, "@[user]", t)
        return t

    def strip_special(self, text: str) -> str:
        return self._sub("special_token", _SPECIAL, " ", text)

    def report(self, where: str) -> None:
        if self.hits:
            # rule names and counts only, never values (ADR-19)
            log.warning("reclean %s: %s", where, ", ".join(f"{k} x{v}" for k, v in sorted(self.hits.items())))


def normalise_for_hash(text: str) -> str:
    """Stable content fingerprint input (ADR-13): NFKC, digits removed, whitespace collapsed."""
    t = unicodedata.normalize("NFKC", text).translate(_ARABIC_DIGITS)
    t = re.sub(r"\d+", "", t)
    return re.sub(r"\s+", " ", t).strip().lower()
