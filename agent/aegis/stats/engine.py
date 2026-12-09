"""Stats/summary engine (brief B1.5, B4.1, Flow 2). No AI: numbers from stored daily reports only.

The baseline is the teen's OWN previous weeks (up to 4, fewer while history is short), scaled to the
length of the asked period, so a week is compared with an average week and a day with an average day."""
from __future__ import annotations

import calendar
from collections import Counter
from datetime import date, timedelta
from typing import Any

from sqlalchemy import select

from aegis.contracts import Baseline, EvaluatorStats, PeriodRange, Protection, ScreenTime, Stats
from aegis.guardrails import policy
from aegis.store.db import DailyReportRow, session, siblings

BASELINE_WEEKS = 4
LATE_NIGHT_MIN_MINUTES = 10   # [ASSUMPTION] a "late night" needs at least this much use after the band's hour


def period_range(kind: str, day: date) -> tuple[date, date]:
    if kind == "day":
        return day, day
    if kind == "week":  # ISO week, Monday to Sunday (contract example 2026-11-30 .. 2026-12-06)
        start = day - timedelta(days=day.weekday())
        return start, start + timedelta(days=6)
    if kind == "month":
        return day.replace(day=1), day.replace(day=calendar.monthrange(day.year, day.month)[1])
    if kind == "year":
        return date(day.year, 1, 1), date(day.year, 12, 31)
    raise ValueError(kind)


def late_night_hour(age_band: str) -> int:
    hhmm = policy.load("age_rules.yaml")["bands"][age_band]["digest_rules"]["late_night_after"]
    return int(hhmm.split(":")[0])


def late_minutes(report: dict[str, Any], start_hour: int) -> int:
    """Minutes after the band's late-night hour, plus 00:00-04:59 of the same report day."""
    hours = report.get("screen_time_min_by_hour") or [0] * 24
    late = range(start_hour, 24) if start_hour > 0 else range(0, 0)
    return sum(hours[h] for h in late) + sum(hours[h] for h in range(0, 5))


def _add(a: Any, b: Any) -> Any:
    """Sum two daily reports field by field (numbers, per-key dicts, per-hour lists); other values: the first."""
    if isinstance(a, bool) or isinstance(b, bool):
        return a
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        return a + b
    if isinstance(a, dict) and isinstance(b, dict):
        return {k: _add(a[k], b[k]) if k in a and k in b else a.get(k, b.get(k)) for k in a.keys() | b.keys()}
    if isinstance(a, list) and isinstance(b, list) and len(a) == len(b):
        return [_add(x, y) for x, y in zip(a, b)]
    return a


def load_reports(device_id: str, start: date, end: date) -> dict[date, dict[str, Any]]:
    """The child's day across all of their devices (a second computer adds to the same day)."""
    with session() as s:
        rows = s.scalars(select(DailyReportRow).where(DailyReportRow.device_id.in_(siblings(device_id)),
                                                      DailyReportRow.date >= start, DailyReportRow.date <= end)).all()
    out: dict[date, dict[str, Any]] = {}
    for r in rows:
        out[r.date] = _add(out[r.date], r.report) if r.date in out else r.report
    return out


def _summary(reports: list[dict[str, Any]], start_hour: int) -> dict[str, Any]:
    c: Counter = Counter()
    kinds: Counter = Counter()
    counts_only: Counter = Counter()
    blocks: Counter = Counter()
    for r in reports:
        st = sum(r.get("screen_time_min_by_hour") or [])
        c["screen"] += st
        c["late_nights"] += late_minutes(r, start_hour) >= LATE_NIGHT_MIN_MINUTES
        kinds.update(r.get("minutes_by_kind") or {})
        counts_only.update(r.get("counts_only") or {})
        blocks.update(r.get("blocks_by_category") or {})
        for k in ("pages_checked", "injection_attempts", "images_blurred", "escalations", "permissions_denied",
                  "trackers_blocked", "local_cache_hits", "list_hits"):
            c[k] += int(r.get(k) or 0)
        c["blocked"] += int((r.get("verdicts") or {}).get("block", 0))
    return {"c": c, "kinds": kinds, "counts_only": counts_only, "blocks": blocks}


def baseline(device_id: str, before: date, period_days: int, start_hour: int) -> Baseline:
    start = before - timedelta(weeks=BASELINE_WEEKS)
    reps = load_reports(device_id, start, before - timedelta(days=1))
    if not reps:
        return Baseline(weeks=0, after_midnight_nights=0, study_min=0, leisure_min=0, screen_time_min=0)
    days = len(reps)
    s = _summary(list(reps.values()), start_hour)
    per = period_days / days  # per-day average scaled to the asked period
    weeks = len({d - timedelta(days=d.weekday()) for d in reps})
    return Baseline(weeks=min(weeks, BASELINE_WEEKS),
                    after_midnight_nights=round(s["c"]["late_nights"] * per, 1),
                    study_min=round(s["kinds"]["study"] * per, 1),
                    leisure_min=round(s["kinds"]["leisure"] * per, 1),
                    screen_time_min=round(s["c"]["screen"] * per, 1))


def compute(device_id: str, kind: str, day: date, age_band: str) -> Stats:
    start, end = period_range(kind, day)
    hour = late_night_hour(age_band)
    reps = load_reports(device_id, start, end)
    s = _summary(list(reps.values()), hour)
    c = s["c"]
    if kind == "year":  # by month for a year
        by = [sum(sum(r.get("screen_time_min_by_hour") or []) for d, r in reps.items() if d.month == m)
              for m in range(1, 13)]
    else:
        by = [sum((reps.get(start + timedelta(days=i)) or {}).get("screen_time_min_by_hour") or [])
              for i in range((end - start).days + 1)]
    answered = c["pages_checked"] + c["local_cache_hits"] + c["list_hits"]
    return Stats(
        period=PeriodRange(kind=kind, start=start, to=end), days_reported=len(reps),
        screen_time_min=ScreenTime(total=c["screen"], by_day=by, after_midnight_nights=c["late_nights"]),
        minutes_by_kind={k: s["kinds"].get(k, 0) for k in ("study", "leisure", "other")},
        protection=Protection(phishing_blocked=s["blocks"]["phishing"] + s["blocks"]["scam"],
                              malware_blocked=s["blocks"]["malware"], trackers_blocked=c["trackers_blocked"],
                              permissions_denied=c["permissions_denied"], images_blurred=c["images_blurred"]),
        # cache share = pages the browser answered from its own verdict cache / all page decisions
        evaluator=EvaluatorStats(pages_checked=c["pages_checked"], blocked=c["blocked"],
                                 injection_attempts=c["injection_attempts"],
                                 cache_hit_share=round(c["local_cache_hits"] / answered, 3) if answered else 0.0),
        counts_only={k: s["counts_only"].get(k, 0) for k in ("news_politics", "piracy")},
        blocks_by_category=dict(s["blocks"]), escalations=c["escalations"],
        baseline=baseline(device_id, start, (end - start).days + 1, hour))
