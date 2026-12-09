"""Digest agent (brief Flow 3, ADR-16, ADR-17). The model chooses; code writes every number.

1. Stats engine → period stats + the teen's own baseline (no AI).
2. Rule engine (code) → candidate signals {signal_id, rule_id, suggested_status, values, change}.
3. Qwen4 (json_schema) picks per signal include/status, one tip_id and 3-4 sentences with NO numbers.
4. Guards: number check (digits incl. Arabic-Indic, number words ar/en/Egyptian), tip must exist for the
   band, handoff only where the rule allows it. One retry, then the template digest (no model).
5. publish() → ledger (pending_send); a handoff becomes an evidence-free escalation alert (Flow 4 rule 3).
Input to the model is counts only, so it cannot leak a URL it never saw."""
from __future__ import annotations

import json
import logging
import re
from datetime import date, timedelta
from pathlib import Path
from typing import Any
from uuid import UUID

from sqlalchemy import select

from aegis.agents import escalation
from aegis.contracts import Digest, DigestArea, DigestText, DigestTip, PeriodRange
from aegis.guardrails import policy
from aegis.guardrails.publish import _URLISH, publish
from aegis.models import router
from aegis.models.registry import WorkerUnavailable
from aegis.stats import engine as stats_engine
from aegis.store.db import AlertRow, LedgerRow, new_id, session, siblings

log = logging.getLogger("aegis.digest")
PROMPT = (Path(__file__).resolve().parent.parent / "prompts" / "digest.v1.txt").read_text(encoding="utf-8")
VALUES_CATEGORIES = ("alcohol", "drugs", "dating", "gambling", "immodest")
# Blocked pages on these topics are always shown to the parent, with a matching tip; one burst in a day is enough
HARMFUL_CATEGORIES = ("self_harm", "diet_extreme", "violence", "sexual", "sexual_exploitation", "hate", "cyberbullying")
SEVERE_PATTERN_DAYS = 3   # [ASSUMPTION] blocks in one severe family on this many days = a pattern (Flow 4 rule 3)
STUDY_DROP = 0.7          # [ASSUMPTION] study under 70% of the usual = yellow
SCREEN_RISE = 1.3         # [ASSUMPTION] screen time over 130% of the usual = yellow

CAT_NAMES = {"en": {"self_harm": "self-harm", "diet_extreme": "extreme dieting", "violence": "violence",
                    "sexual": "sexual content", "sexual_exploitation": "exploitation", "hate": "hate",
                    "cyberbullying": "bullying"},
             "ar-EG": {"self_harm": "إيذاء النفس", "diet_extreme": "رجيم خطير", "violence": "عنف",
                       "sexual": "محتوى جنسي", "sexual_exploitation": "استغلال", "hate": "كراهية",
                       "cyberbullying": "تنمّر"}}

# ---------------------------------------------------------------- change strings (code-rendered numbers)
FAMILY_NAMES = {"en": {"scam": "scam", "self_harm": "self-harm", "sexual_exploitation": "exploitation",
                       "cyberbullying": "bullying"},
                "ar-EG": {"scam": "نصب", "self_harm": "إيذاء النفس", "sexual_exploitation": "استغلال",
                          "cyberbullying": "تنمّر"}}
CHANGE = {  # "label: number" so one string reads right for any count, in both languages
    "en": {"none": "no change", "no_baseline": "no usual pattern yet",
           "late": "nights with late use: {n} (usual: about {b})",
           "late_nobase": "nights with late use: {n} (no usual pattern yet)",
           "study": "study time: {s} min (usual: about {b} min)",
           "screen": "screen time: {s} min (usual: about {b} min)",
           "safety": "pages blocked: {p} scam or phishing, {m} malware",
           "values": "pages blocked by the family-values layer: {n}",
           "news": "news or politics pages opened (counted, not blocked): {n}",
           "piracy": "piracy pages (counted): {n}",
           "severe": "days with blocked {fam} pages: {d}",
           "harmful": "pages blocked on harmful topics: {n} ({cats})",
           "alerts": "safety alerts sent: {n}"},
    "ar-EG": {"none": "مفيش تغيير", "no_baseline": "لسه مفيش نمط معتاد",
              "late": "ليالي فيها سهر على الشاشة: {n} (المعتاد: حوالي {b})",
              "late_nobase": "ليالي فيها سهر على الشاشة: {n} (لسه مفيش نمط معتاد)",
              "study": "وقت المذاكرة: {s} دقيقة (المعتاد: حوالي {b} دقيقة)",
              "screen": "وقت الشاشة: {s} دقيقة (المعتاد: حوالي {b} دقيقة)",
              "safety": "صفحات اتقفلت: {p} نصب أو تصيّد، {m} برامج ضارة",
              "values": "صفحات اتقفلت بسبب قيم العيلة: {n}",
              "news": "صفحات أخبار أو سياسة اتفتحت (بنعدّها بس، مش بنقفلها): {n}",
              "piracy": "صفحات قرصنة (بنعدّها بس): {n}",
              "severe": "أيام اتقفلت فيها صفحات {fam}: {d}",
              "harmful": "صفحات اتقفلت عن مواضيع مؤذية: {n} ({cats})",
              "alerts": "رسايل تنبيه اتبعتت: {n}"},
}


def _fmt(x: float) -> str:
    return str(int(x)) if float(x).is_integer() else f"{x:.1f}"


def signals(stats, band: str, daily: dict[date, dict[str, Any]], lang: str) -> list[dict[str, Any]]:
    """Rule engine. Pure; unit-tested. Every signal carries its own rendered `change` string."""
    T = CHANGE[lang]
    b = stats.baseline
    kind = stats.period.kind
    out: list[dict[str, Any]] = []

    def add(sid, area, rule, status, change, values, include=True, handoff_allowed=False, must_mention=False):
        out.append({"signal_id": sid, "area": area, "rule_id": rule, "suggested_status": status,
                    "suggested_include": include, "handoff_allowed": handoff_allowed, "must_mention": must_mention,
                    "values": values, "change": change})

    nights = stats.screen_time_min.after_midnight_nights
    min_nights = 1 if kind == "day" else 2
    late = nights >= min_nights and nights >= b.after_midnight_nights + 1
    add("sleep_late_night", "sleep_late_night", f"{band}.late_night.v0", "yellow" if late else "green",
        (T["late"] if b.weeks else T["late_nobase"]).format(n=nights, b=_fmt(b.after_midnight_nights))
        if late else T["none"],
        {"nights": nights, "usual": b.after_midnight_nights}, include=late)

    study = stats.minutes_by_kind.get("study", 0)
    if b.weeks == 0 or b.study_min <= 0:
        add("study_leisure", "study_leisure", f"{band}.balance.v0", "green", T["no_baseline"],
            {"study_min": study}, include=False)
    else:
        drop = study < STUDY_DROP * b.study_min
        add("study_leisure", "study_leisure", f"{band}.balance.v0", "yellow" if drop else "green",
            T["study"].format(s=study, b=_fmt(b.study_min)) if drop else T["none"],
            {"study_min": study, "usual": b.study_min}, include=drop)

    screen = stats.screen_time_min.total
    rise = b.weeks > 0 and b.screen_time_min > 0 and screen > SCREEN_RISE * b.screen_time_min
    add("screen_time", "screen_time", f"{band}.screen_time.v0", "yellow" if rise else "green",
        T["screen"].format(s=screen, b=_fmt(b.screen_time_min)) if rise else T["none"],
        {"screen_min": screen, "usual": b.screen_time_min}, include=rise)

    p, m = stats.protection.phishing_blocked, stats.protection.malware_blocked
    add("online_safety", "online_safety", "all.protection.v0", "green",
        T["safety"].format(p=p, m=m) if p + m else T["none"], {"phishing_scam": p, "malware": m}, include=p + m > 0)

    harmful = {c: stats.blocks_by_category.get(c, 0) for c in HARMFUL_CATEGORIES if stats.blocks_by_category.get(c, 0)}
    if harmful:
        n = sum(harmful.values())
        cats = "، ".join if lang == "ar-EG" else ", ".join
        change = T["harmful"].format(n=n, cats=cats(f"{CAT_NAMES[lang][c]} {k}" for c, k in
                                                     sorted(harmful.items(), key=lambda x: -x[1])))
        if stats.escalations:
            change += ("؛ " if lang == "ar-EG" else "; ") + T["alerts"].format(n=stats.escalations)
        add("harmful_content", "harmful_content", "all.harmful.v0", "yellow", change,
            {"blocked": n, "by_category": harmful, "alerts": stats.escalations}, must_mention=True)

    vals = sum(stats.blocks_by_category.get(c, 0) for c in VALUES_CATEGORIES)
    if vals:
        add("values_layer", "values_layer", "all.values.v0", "green", T["values"].format(n=vals), {"blocked": vals})
    for key, sid in (("news_politics", "news_politics_count"), ("piracy", "piracy_count")):
        n = stats.counts_only.get(key, 0)
        if n:  # reported-not-alerted categories (brief B1): counts only, the model may leave them out
            add(sid, "reported_counts", f"all.{key}.v0", "green", T["news" if key == "news_politics" else "piracy"]
                .format(n=n), {"count": n})

    cats = policy.load("categories.yaml")
    for fam in cats["severe_families"]:
        members = {c for c, f in cats["families"].items() if f == fam} | {fam}
        days = sum(1 for r in daily.values() if any((r.get("blocks_by_category") or {}).get(c, 0) for c in members))
        if days >= SEVERE_PATTERN_DAYS:
            add(f"severe_pattern_{fam}", "severe_pattern", f"all.severe_pattern.{fam}.v0", "handoff",
                T["severe"].format(fam=FAMILY_NAMES[lang][fam], d=days), {"family": fam, "days": days},
                handoff_allowed=True)
    return out


# ---------------------------------------------------------------- guards
_DIGIT = re.compile(r"[0-9٠-٩۰-۹]")
_NUM_EN = {"zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "eleven",
           "twelve", "thirteen", "fourteen", "fifteen", "twenty", "thirty", "forty", "fifty", "hundred", "thousand",
           "dozen", "couple", "once", "twice", "thrice", "half", "double", "triple", "percent"}
_NUM_AR = {"صفر", "واحد", "واحدة", "اتنين", "اثنين", "اثنان", "تلات", "تلاتة", "ثلاث", "ثلاثة", "اربع", "أربع", "اربعة",
           "أربعة", "خمس", "خمسة", "ستة", "سبعة", "تمن", "تمانية", "ثمانية", "تسع", "تسعة", "عشر", "عشرة", "عشرين",
           "مية", "مائة", "ميت", "الف", "ألف", "مرتين", "نص", "نصف", "ضعف", "بالمية", "بالمائة"}
_AR_PREFIX = re.compile(r"^(?:وال|بال|لل|ال|و|ب|ف|ل)(?=..)")  # longest first
_TOKEN = re.compile(r"[\w؀-ۿ]+")


def number_problem(sentences: list[str]) -> str | None:
    """Returns why the sentences fail the number check, or None. Every number lives in `areas`, never here."""
    for s in sentences:
        if _DIGIT.search(s):
            return "digit"
        for t in _TOKEN.findall(s.lower()):
            if t in _NUM_EN or t in _NUM_AR or _AR_PREFIX.sub("", t) in _NUM_AR:
                return f"number word '{t}'"
    return None


_GENDER_EN = {"daughter", "son", "boy", "girl", "he", "she", "him", "his", "her", "hers", "himself", "herself"}
_GENDER_AR = {"ابنك", "بنتك", "ولدك", "ابنكم", "بنتكم"}
_BOTH_AR = re.compile(r"ابنك\s*(?:/|أو|او)\s*بنتك")  # the neutral form the prompt asks for


def gender_problem(sentences: list[str]) -> str | None:
    """The teen's gender is unknown: a sentence that names a son or a daughter is rejected (a gendered Arabic verb
    can't be caught here; the prompt handles that)."""
    for s in sentences:
        for t in _TOKEN.findall(_BOTH_AR.sub(" ", s.lower())):
            if t in _GENDER_EN or t in _GENDER_AR or _AR_PREFIX.sub("", t) in _GENDER_AR:
                return f"gendered word '{t}'"
    return None


def tips_for(band: str) -> dict[str, dict[str, Any]]:
    return {t["tip_id"]: t for t in policy.load("tips.yaml")["tips"] if band in t["bands"]}


def schema(sigs: list[dict[str, Any]], tip_ids: list[str]) -> dict[str, Any]:
    return {"type": "object", "properties": {
        "signals": {"type": "array", "minItems": len(sigs), "maxItems": len(sigs), "items": {
            "type": "object", "properties": {"signal_id": {"enum": [s["signal_id"] for s in sigs]},
                                             "include": {"type": "boolean"},
                                             "status": {"enum": ["green", "yellow", "handoff"]}},
            "required": ["signal_id", "include", "status"], "additionalProperties": False}},
        "tip_id": {"enum": tip_ids},
        "sentences": {"type": "array", "minItems": 3, "maxItems": 4,
                      "items": {"type": "string", "minLength": 10, "maxLength": 320}},
        "sentences_translation": {"type": "array", "minItems": 3, "maxItems": 4,
                                  "items": {"type": "string", "minLength": 10, "maxLength": 320}}},
        "required": ["signals", "tip_id", "sentences", "sentences_translation"], "additionalProperties": False}


def check(out: dict[str, Any], sigs: list[dict[str, Any]], tips: dict[str, Any]) -> str | None:
    """All model-output guards. Returns the first problem or None."""
    if not isinstance(out, dict):
        return "not an object"
    if out.get("tip_id") not in tips:
        return "tip_id not in the library for this band"
    sents = out.get("sentences")
    if not isinstance(sents, list) or not 3 <= len(sents) <= 4 or not all(isinstance(x, str) and x.strip() for x in sents):
        return "need 3-4 sentences"
    by_id = {s["signal_id"]: s for s in sigs}
    chosen = out.get("signals") or []
    if not isinstance(chosen, list) or not all(isinstance(c, dict) for c in chosen):
        return "signals must be a list of objects"
    if sorted(str(c.get("signal_id")) for c in chosen) != sorted(by_id):
        return "every signal must be answered once"
    if any(c.get("status") not in ("green", "yellow", "handoff") for c in chosen):
        return "bad status"
    if "sentences_translation" in out:  # the schema asks for it; absent only from older/fake models (template fills in)
        tr = out["sentences_translation"]
        if not isinstance(tr, list) or len(tr) != len(sents) or not all(isinstance(x, str) and x.strip() for x in tr):
            return "sentences_translation must match sentences"
        sents = sents + tr
    if any(_URLISH.search(x) for x in sents):
        return "web address in a sentence"
    return number_problem(sents) or gender_problem(sents)


# ---------------------------------------------------------------- model + template
LANG_NAME = {"en": "English", "ar-EG": "Egyptian Arabic (Masri), written in Arabic script"}
OTHER = {"en": "ar-EG", "ar-EG": "en"}
TEMPLATE = {
    "en": {"calm": "Here is a calm summary of this period, compared with the teen's own usual weeks.",
           "steady": "Things look steady overall, with nothing that needs your attention.",
           "changed": "A few areas changed compared with the usual pattern; the details are listed below.",
           "handoff": "One area shows a repeated safety pattern, so a safety alert was also sent.",
           "harmful": "AEGIS blocked pages on harmful topics this period, which is worth a calm, caring conversation.",
           "tip": "The tip below may help you start a relaxed conversation."},
    "ar-EG": {"calm": "ده ملخص هادي للفترة دي، مقارنةً بالأسابيع المعتادة لابنك أو بنتك.",
              "steady": "الأمور ماشية كويس عموماً، ومفيش حاجة محتاجة قلق.",
              "changed": "في كام حاجة اتغيرت عن المعتاد، والتفاصيل مكتوبة تحت.",
              "handoff": "في حاجة بتتكرر ليها علاقة بالأمان، فاتبعت كمان رسالة تنبيه.",
              "harmful": "AEGIS قفل صفحات عن مواضيع مؤذية في الفترة دي، وده يستاهل كلام هادي وفيه اهتمام.",
              "tip": "النصيحة اللي تحت ممكن تساعدك تبدأ دردشة هادية."},
}


def template_choice(sigs: list[dict[str, Any]], tips: dict[str, Any], lang: str) -> dict[str, Any]:
    """No model: follow the rule suggestions exactly."""
    chosen = [{"signal_id": s["signal_id"], "include": s["suggested_include"], "status": s["suggested_status"]}
              for s in sigs]
    flagged = [s for s in sigs if s["suggested_status"] != "green"]
    flagged.sort(key=lambda s: not s["must_mention"])
    tip = next((t for s in flagged for t in tips if tips[t]["area"] == s["area"]), None) \
        or next((t for t in tips if tips[t]["area"] == "general"), next(iter(tips)))
    T = TEMPLATE[lang]
    body = T["handoff"] if any(s["suggested_status"] == "handoff" for s in sigs) else \
        T["harmful"] if any(s["must_mention"] for s in sigs) else T["changed"] if flagged else T["steady"]
    return {"signals": chosen, "tip_id": tip, "sentences": [T["calm"], body, T["tip"]]}


def messages(sigs: list[dict[str, Any]], tips: dict[str, Any], band: str, lang: str, kind: str,
             retry_note: str | None) -> list[dict[str, str]]:
    system = PROMPT.format(band=band, language=LANG_NAME[lang], other_language=LANG_NAME[OTHER[lang]])
    data = {"period": kind, "age_band": band, "language": lang,
            "signals": [{k: s[k] for k in ("signal_id", "area", "suggested_status", "suggested_include",
                                           "handoff_allowed", "must_mention", "change", "values")} for s in sigs],
            "tips": [{"tip_id": t, "area": v["area"], "text": v[lang]} for t, v in tips.items()]}
    user = json.dumps(data, ensure_ascii=False)
    if retry_note:
        user += f"\n\nYour previous answer was rejected: {retry_note}. Write the sentences again with no digits, " \
                "no number words, and no word that shows the teen's gender."
    return [{"role": "system", "content": system}, {"role": "user", "content": user}]


async def choose(sigs, tips, band, lang, kind) -> tuple[dict[str, Any], str, list[str]]:
    """Returns (choice, generated_by, guard_failures). Never raises."""
    failures: list[str] = []
    note = None
    for _ in range(2):  # first try + one retry (ADR-16)
        try:
            out = await router.digest(messages(sigs, tips, band, lang, kind, note), schema(sigs, list(tips)))
        except WorkerUnavailable as e:
            # also a schema failure (Strata answers 502 structured_output_failed); offline fails at once, so retry is cheap
            failures.append(f"worker: {e}"[:120])
            continue  # ADR-21: never OpenRouter for the digest
        note = check(out, sigs, tips)
        if note is None:
            return out, f"{router.LLM_NAME}@ai-server", failures
        failures.append(note)
    return template_choice(sigs, tips, lang), "template", failures


# ---------------------------------------------------------------- build, store, read
def find(device_id: str, kind: str, start: date | None = None) -> LedgerRow | None:
    """Latest digest ledger row for this period kind (and start, if given)."""
    # shortcut: filters JSON payloads in Python; fine at one device's yearly volume, index it if this grows.
    with session() as s:
        rows = s.scalars(select(LedgerRow).where(LedgerRow.device_id.in_(siblings(device_id)), LedgerRow.kind == "digest")
                         .order_by(LedgerRow.ts.desc())).all()
    for r in rows:
        per = r.payload.get("period", {})
        if per.get("kind") == kind and (start is None or per.get("from") == start.isoformat()):
            return r
    return None


def as_digest(row: LedgerRow) -> Digest:
    return Digest.model_validate({**row.payload, "ledger_entry_id": row.entry_id})


async def generate(device_id: str, kind: str, day: date, settings: dict[str, Any]) -> Digest:
    band, lang = settings["age_band"], settings["language"]
    st = stats_engine.compute(device_id, kind, day, band)
    start, end = st.period.start, st.period.to
    reports = stats_engine.load_reports(device_id, start, end)
    sigs = signals(st, band, reports, lang)
    other = OTHER[lang]
    other_change = {x["signal_id"]: x["change"] for x in signals(st, band, reports, other)}
    tips = tips_for(band)
    choice, by, failures = await choose(sigs, tips, band, lang, kind)

    by_id = {c["signal_id"]: c for c in choice["signals"]}
    areas, omitted, differs, changes_other = [], [], [], []
    handoff_fams = []
    for s in sigs:
        c = by_id[s["signal_id"]]
        status, include = c["status"], c["include"]
        if status == "handoff" and not s["handoff_allowed"]:
            status = "yellow"  # guard: only a rule-backed severe pattern may reach Escalation
        if s["handoff_allowed"] or s["must_mention"]:
            include = True     # guard: a severe pattern or harmful-topic blocks are never silently dropped
        if s["must_mention"] and status == "green":
            status = "yellow"
        if (status, include) != (s["suggested_status"], s["suggested_include"]):
            differs.append({"signal_id": s["signal_id"], "suggested": [s["suggested_status"], s["suggested_include"]],
                            "chosen": [status, include]})
        if not include:
            omitted.append(s["signal_id"])
            continue
        areas.append(DigestArea(area=s["area"], status="red" if status == "handoff" else status, change=s["change"],
                                rule_id=s["rule_id"]))
        changes_other.append(other_change.get(s["signal_id"], s["change"]))
        if status == "handoff":
            handoff_fams.append((s["values"]["family"], s["values"]["days"]))

    must = [s["area"] for s in sigs if s["must_mention"]]
    if must and tips[choice["tip_id"]]["area"] not in must:  # guard: the tip must fit the harmful-topic area
        choice["tip_id"] = next((t for t in tips if tips[t]["area"] in must), choice["tip_id"])
    tip = tips[choice["tip_id"]]
    sentences = [x.strip() for x in choice["sentences"]]
    other_sents = [x.strip() for x in choice.get("sentences_translation") or template_choice(sigs, tips, other)["sentences"]]
    translations = {lang: DigestText(sentences=sentences, changes=[a.change for a in areas], tip_text=tip[lang]),
                    other: DigestText(sentences=other_sents, changes=changes_other, tip_text=tip[other])}
    d = Digest(digest_id=new_id(), period=PeriodRange(kind=kind, start=start, to=end), language=lang, age_band=band,
               areas=areas, handoff_to_escalation=bool(handoff_fams), sentences=sentences, translations=translations,
               tip=DigestTip(tip_id=choice["tip_id"], text=tip[lang], source=tip["source"]),
               omitted_signals=omitted, differs_from_rules=differs, generated_by=by, guard_failures=failures)

    d.alert_ids = [_pattern_alert(device_id, f"digest:{fam}:{start.isoformat()}", fam, n) for fam, n in handoff_fams]
    with session() as s:
        row = publish(s, device_id=device_id, kind="digest", payload=d.model_dump(mode="json", by_alias=True),
                      reason=f"{kind.capitalize()} digest {start.isoformat()}")
        s.commit()
        d.ledger_entry_id = UUID(row.entry_id)
    log.info("digest %s %s by=%s failures=%d handoff=%s", kind, start, by, len(failures), bool(handoff_fams))
    return d


def _pattern_alert(device_id: str, vault_key: str, fam: str, days: int) -> str:
    """One alert per pattern per period, even if the digest is regenerated on a later day."""
    with session() as s:
        old = s.scalar(select(AlertRow.alert_id).where(AlertRow.device_id == device_id, AlertRow.vault_key == vault_key))
    return old or escalation.fire(device_id, vault_key, {"rule": "digest_pattern", "family": fam, "days": days},
                                  evidence=None)


# ---------------------------------------------------------------- ADR-17 event trigger
def previous_period(kind: str, day: date) -> date:
    """A day inside the period that ended just before `day`'s period."""
    start, _ = stats_engine.period_range(kind, day)
    return start - timedelta(days=1)


def due(device_id: str, report_day: date, periods: list[str]) -> list[tuple[str, date]]:
    """Periods that ended before this report's day, have reports, and have no digest yet."""
    out = []
    for kind in periods:
        prev = previous_period(kind, report_day)
        start, end = stats_engine.period_range(kind, prev)
        if find(device_id, kind, start) is None and stats_engine.load_reports(device_id, start, end):
            out.append((kind, prev))
    return out


_inflight: set[tuple[str, str, date]] = set()


async def run_due(device_id: str, items: list[tuple[str, date]], settings: dict[str, Any]) -> None:
    """Background task: one digest per due period; a crash never reaches the report upload."""
    for kind, day in items:
        key = (device_id, kind, stats_engine.period_range(kind, day)[0])
        if key in _inflight or find(device_id, kind, key[2]) is not None:
            continue
        _inflight.add(key)
        try:
            await generate(device_id, kind, day, settings)
        except Exception:  # noqa: BLE001
            log.exception("digest %s for %s failed", kind, day)
        finally:
            _inflight.discard(key)
