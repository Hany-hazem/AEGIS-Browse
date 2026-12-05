"""Stats engine (brief B4.1, Flow 2): numbers from stored daily reports, baseline from the teen's own weeks."""
from conftest import DEV_KEY, parent_headers


def report(day, late=0, study=60, pages=10, cache=5, blocks=None, final=True):
    hours = [0] * 24
    hours[16] = 120
    hours[23] = late
    return {"schema_version": "2.1", "date": day, "final": final, "screen_time_min_by_hour": hours,
            "minutes_by_kind": {"study": study, "leisure": 60}, "pages_checked": pages, "local_cache_hits": cache,
            "verdicts": {"allow": pages - 1, "block": 1}, "blocks_by_category": blocks or {"scam": 1},
            "counts_only": {"news_politics": 2}, "trackers_blocked": 7}


def test_week_stats_and_baseline(client):
    from aegis.settings import get_settings
    dev = get_settings().dev_device_id
    for d in range(1, 29):  # 4 baseline weeks before the week of 30 Nov: Nov 2..29, one late night a week
        day = f"2026-11-{d:02d}"
        assert client.post("/v1/reports/daily", json=report(day, late=30 if d % 7 == 0 else 0), headers=DEV_KEY).status_code == 200
    for d in ("2026-11-30", "2026-12-01", "2026-12-02"):  # this week: 3 late nights in a row
        client.post("/v1/reports/daily", json=report(d, late=45, study=30), headers=DEV_KEY)
    r = client.get(f"/v1/stats?device_id={dev}&period=week&date=2026-12-02", headers=parent_headers())
    assert r.status_code == 200, r.text
    st = r.json()
    assert st["period"] == {"kind": "week", "from": "2026-11-30", "to": "2026-12-06"}
    assert st["days_reported"] == 3 and st["screen_time_min"]["after_midnight_nights"] == 3
    assert st["screen_time_min"]["by_day"][:4] == [165, 165, 165, 0] and len(st["screen_time_min"]["by_day"]) == 7
    assert st["minutes_by_kind"]["study"] == 90 and st["protection"]["phishing_blocked"] == 3
    assert st["evaluator"] == {"pages_checked": 30, "blocked": 3, "injection_attempts": 0, "cache_hit_share": 0.333}
    b = st["baseline"]
    assert b["weeks"] == 4 and b["after_midnight_nights"] == 1.0 and b["study_min"] == 420.0


def test_stats_are_parent_only_and_family_scoped(client):
    from aegis.settings import get_settings
    dev = get_settings().dev_device_id
    assert client.get(f"/v1/stats?device_id={dev}", headers=DEV_KEY).status_code in (401, 403)
    assert client.get(f"/v1/stats?device_id={dev}", headers=parent_headers("other-family")).status_code == 404
    empty = client.get(f"/v1/stats?device_id={dev}&period=day&date=2026-01-01", headers=parent_headers()).json()
    assert empty["days_reported"] == 0 and empty["baseline"]["weeks"] == 0
