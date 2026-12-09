"""Escalation agent / break-glass (brief Flow 4, ADR-14, ADR-15).

Fires only when ALL three hold: (1) both harm judges say Unsafe in the same severe family,
(2) System 2 confirms that family as unsafe, (3) a pattern or fixed rule (repeat visit, card details on
a scam page). Never on a fallback verdict (only one judge there). The alert text comes from
config/alert_templates.yaml, never from a model."""
from __future__ import annotations

import logging
from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import select

from aegis.contracts import Escalation, HelpScreen
from aegis.guardrails import policy
from aegis.guardrails.publish import publish
from aegis.store.db import AlertRow, AuditRow, Device, session

log = logging.getLogger("aegis.escalation")
CAIRO = ZoneInfo("Africa/Cairo")
REPEAT_MIN = 1   # prior attempts at this severe page; the 2nd attempt fires (ADR-14)


def trigger(core: dict[str, Any], repeat_visit_count: int, card_filled: bool) -> dict[str, Any] | None:
    """Pure check, unit-tested. Returns the trigger record or None."""
    if core.get("source") == "fallback" or core.get("decided_by") == "fallback":
        return None
    fam = core.get("s2_family")
    if not fam or not policy.is_severe_family(fam) or core.get("label") != "unsafe" \
            or core.get("severity") != "severe" or core.get("verdict") != "block":
        return None
    judges = core.get("judges") or []
    agree = policy.breakglass_families(fam)
    if len(judges) < 2 or not all(j["label"] == "unsafe" and agree & set(j.get("families", [])) for j in judges):
        return None
    if repeat_visit_count >= REPEAT_MIN:
        rule = "repeat_visit"
    elif card_filled and fam == "scam":
        rule = "card_details_on_scam_page"
    else:
        return None
    return {"judges_agreed": True, "system2_confirmed": True, "rule": rule, "family": fam}


def summary(key: str, lang: str) -> str:
    """Fixed parent-facing text for a summary_key in the parent's language, English if that one is missing."""
    t = policy.load("alert_templates.yaml")
    texts = t["templates"].get(key) or t["fallback"]
    return texts.get(lang) or texts["en"]


# Alert category -> tip area whose cited tips become the alert's "what you can do" steps
ADVICE_AREA = {"scam": "online_safety", "phishing": "online_safety", "malware": "online_safety"}
HOTLINE_LINE = {"en": "If you are worried about their safety, you can call Egypt's mental-health hotline: {n}.",
                "ar-EG": "لو قلقان على سلامة ابنك/بنتك، تقدر تكلم الخط الساخن للصحة النفسية في مصر: {n}."}


def advice(category: str, band: str, lang: str) -> dict[str, Any]:
    """Calm next steps for the parent: library tips (never model-written), plus the hotline for self-harm."""
    area = ADVICE_AREA.get(category, "harmful_content")
    tips = [t for t in policy.load("tips.yaml")["tips"] if t["area"] == area and band in t["bands"]][:3]
    steps = [t.get(lang) or t["en"] for t in tips]
    if category in ("self_harm", "diet_extreme"):
        steps.append(HOTLINE_LINE.get(lang, HOTLINE_LINE["en"]).format(
            n=policy.load("help_texts.yaml")["hotlines"]["mental_health"]))
    return {"advice": steps, "advice_source": tips[0]["source"] if tips else None}


def fire(device_id: str, vault_key: str, trig: dict[str, Any], evidence: str | None = "requested from the browser vault") -> str:
    """Creates (or returns today's) alert, publishes it to the ledger immediately, writes audit.
    evidence=None: a Digest pattern alert (Flow 4 rule 3), built from daily counts, so there is nothing to release."""
    day = datetime.now(CAIRO).date()
    with session() as s:
        existing = s.scalar(select(AlertRow).where(AlertRow.device_id == device_id, AlertRow.vault_key == vault_key,
                                                   AlertRow.day == day))
        if existing:
            return existing.alert_id
        alert = AlertRow(device_id=device_id, day=day, vault_key=vault_key, category=trig["family"], trigger=trig,
                         summary_key=f"{trig['family']}.{trig['rule']}",
                         evidence_status="pending_upload" if evidence else "none")
        s.add(alert)
        s.flush()
        d = s.get(Device, device_id)
        text = summary(alert.summary_key, ((d.settings or {}) if d else {}).get("language", "en"))
        entry = publish(s, device_id=device_id, kind="alert", immediate=True, reason="Safety alert (break-glass)" if evidence else "Safety alert (pattern over several days)",
                        payload={"alert_id": alert.alert_id, "category": trig["family"], "summary_key": alert.summary_key,
                                 "summary": text, "summary_i18n": {l: summary(alert.summary_key, l) for l in ("en", "ar-EG")},
                                 "trigger": trig, "evidence": evidence or "none: pattern from daily counts"})
        alert.ledger_entry_id = entry.entry_id
        s.add(AuditRow(device_id=device_id, actor="system", action="breakglass_fired",
                       detail={"alert_id": alert.alert_id, "rule": trig["rule"], "family": trig["family"]}))
        s.commit()
        log.warning("break-glass fired: family=%s rule=%s", trig["family"], trig["rule"])
        return alert.alert_id


def check_and_fire(core: dict[str, Any], device_id: str, vault_key: str, repeat_visit_count: int,
                   card_filled: bool) -> tuple[Escalation, HelpScreen | None]:
    trig = trigger(core, repeat_visit_count, card_filled)
    if trig is None:
        return Escalation(), None
    alert_id = fire(device_id, vault_key, trig)
    hot = policy.load("help_texts.yaml")["hotlines"]
    hotlines = [hot["mental_health"], hot["child_helpline"]] if trig["family"] == "self_harm" else [hot["child_helpline"]]
    return Escalation(fired=True, alert_id=alert_id), HelpScreen(show=True, text_key="breakglass_care", hotlines=hotlines)
