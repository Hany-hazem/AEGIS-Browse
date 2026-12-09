"""Digest agent (Flow 3, ADR-16/17): the model chooses, code writes numbers; guards; template; trigger."""
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest
from conftest import DEV_KEY, parent_headers
from test_stats import report

WEEK = "2026-11-30"  # Monday; baseline weeks are 2..29 Nov


def seed(client):
    for d in range(2, 30):
        client.post("/v1/reports/daily", json=report(f"2026-11-{d:02d}", blocks={"malware": 1}), headers=DEV_KEY)
    for d in ("2026-11-30", "2026-12-01", "2026-12-02"):  # 3 late nights + a scam block on 3 days
        client.post("/v1/reports/daily", json=report(d, late=45, blocks={"scam": 1}), headers=DEV_KEY)


def dev():
    from aegis.settings import get_settings
    return get_settings().dev_device_id


def regen(client, lang=None):
    if lang:
        from aegis.store.db import Device, session
        with session() as s:
            d = s.get(Device, dev())
            d.settings = {**(d.settings or {}), "language": lang}
            s.commit()
    r = client.post(f"/v1/digest/regenerate?device_id={dev()}&period=week&date=2026-12-02", headers=parent_headers())
    assert r.status_code == 200, r.text
    return r.json()


def test_number_check():
    from aegis.agents.digest import number_problem
    assert number_problem(["Your child stayed up later than usual.", "استخدام الشاشة كان هادي."]) is None
    assert number_problem(["Up 3 nights."]) == "digit"
    assert number_problem(["سهر ٣ ليالي"]) == "digit"
    assert number_problem(["This happened twice."])
    assert number_problem(["سهر مرتين الأسبوع ده"])
    assert number_problem(["والتلات ليالي"])  # prefix stripped
    assert number_problem(["Someone noticed."]) is None


def test_gender_check():
    from aegis.agents.digest import TEMPLATE, gender_problem
    assert gender_problem(["التصفح كان أغلبه أخبار.", "ممكن تسأل ابنك/بنتك عن السهر.", "Your child seemed fine."]) is None
    assert gender_problem(TEMPLATE["ar-EG"].values()) is None  # "لابنك أو بنتك" is neutral
    assert gender_problem(["حبيت أطمنك إن بنتك كانت بتتصفح أخبار."]) == "gendered word 'بنتك'"
    assert gender_problem(["اسأل لابنك عن السهر."])
    assert gender_problem(["Your daughter stayed up late."])
    assert gender_problem(["She browsed the news."])
    from aegis.agents.digest import check
    sig = [{"signal_id": "a"}]
    ok = {"signals": [{"signal_id": "a", "include": True, "status": "green"}], "tip_id": "t",
          "sentences": ["Fine week here.", "Calm and steady.", "See www.bad.example for more."]}
    assert check(ok, sig, {"t": {}}) == "web address in a sentence"


def test_offline_worker_gives_template_digest_with_handoff_alert(client):
    seed(client)
    d = regen(client)
    assert d["generated_by"] == "template" and d["guard_failures"]
    areas = {a["area"]: a for a in d["areas"]}
    assert areas["sleep_late_night"]["status"] == "yellow" and areas["sleep_late_night"]["change"].startswith("nights with late use: 3 ")
    assert areas["severe_pattern"]["status"] == "red" and areas["severe_pattern"]["change"] == "days with blocked scam pages: 3"
    assert d["handoff_to_escalation"] and len(d["alert_ids"]) == 1
    assert d["period"] == {"kind": "week", "from": WEEK, "to": "2026-12-06"}
    assert d["tip"]["tip_id"] == "late_night_01" and d["tip"]["text"].startswith("Agree together")
    alerts = client.get(f"/v1/alerts?device_id={dev()}", headers=parent_headers()).json()["alerts"]
    assert alerts[0]["evidence"]["status"] == "none" and alerts[0]["trigger"]["rule"] == "digest_pattern"
    rel = client.post("/v1/vault/release", headers=DEV_KEY, json={"schema_version": "2.1", "alert_id": d["alert_ids"][0],
                      "vault_key": f"digest:scam:{WEEK}", "url": "x.com/a", "snippet": "s"})
    assert rel.status_code == 409  # nothing to release for a counts-only alert
    got = client.get(f"/v1/digest?device_id={dev()}&period=week&date=2026-12-02", headers=parent_headers()).json()
    assert got["digest_id"] == d["digest_id"] and got["ledger_entry_id"] == d["ledger_entry_id"]
    kinds = [e["kind"] for e in client.get("/v1/ledger", headers=DEV_KEY).json()["entries"]]
    assert "digest" in kinds and "alert" in kinds
    assert regen(client)["alert_ids"] == d["alert_ids"]  # regenerating does not alert twice


def test_model_retry_after_numbers_and_guards(client, monkeypatch):
    from aegis.models import router
    calls = []

    async def fake(messages, schema):
        calls.append(messages)
        ids = schema["properties"]["signals"]["items"]["properties"]["signal_id"]["enum"]
        status = {i: "green" for i in ids} | {"sleep_late_night": "handoff"}  # handoff not allowed here
        out = {"signals": [{"signal_id": i, "include": i != "online_safety", "status": status[i]} for i in ids],
               "tip_id": "late_night_02",
               "sentences": ["Your child stayed up late on 3 nights.", "b is fine here.", "c is fine too."]}
        if len(calls) == 2:
            out["sentences"] = ["Your child stayed up later than usual.", "Study looks steady.", "Try the tip below."]
        return out

    monkeypatch.setattr(router, "digest", fake)
    seed(client)
    d = regen(client)
    assert len(calls) == 2 and "rejected" in calls[1][1]["content"]
    assert d["generated_by"].startswith("qwen4") and d["guard_failures"] == ["digit"]
    areas = {a["area"]: a for a in d["areas"]}
    assert areas["sleep_late_night"]["status"] == "yellow"          # clamped: no rule-backed handoff
    assert areas["severe_pattern"]["status"] == "green"             # model may soften, never drop it
    assert "online_safety" in d["omitted_signals"]
    assert {x["signal_id"] for x in d["differs_from_rules"]} >= {"online_safety", "severe_pattern_scam"}
    assert not d["handoff_to_escalation"]
    assert "http" not in str(calls) and "late_night_02" == d["tip"]["tip_id"]


def test_bad_model_twice_falls_back_to_template_in_arabic(client, monkeypatch):
    from aegis.models import router

    async def fake(messages, schema):
        return {"signals": [], "tip_id": "made_up", "sentences": ["x"]}

    monkeypatch.setattr(router, "digest", fake)
    seed(client)
    d = regen(client, lang="ar-EG")
    assert d["generated_by"] == "template" and len(d["guard_failures"]) == 2
    assert d["language"] == "ar-EG" and "ليالي" in {a["area"]: a for a in d["areas"]}["sleep_late_night"]["change"]
    assert d["tip"]["text"].startswith("اتفقوا")


def test_first_report_after_period_triggers_digest_once(client):
    today = datetime.now(ZoneInfo("Africa/Cairo")).date()
    monday = today - timedelta(days=today.weekday())
    for i in range(1, 8):  # the whole previous week
        client.post("/v1/reports/daily", json=report((monday - timedelta(days=i)).isoformat()), headers=DEV_KEY)
    h = parent_headers()
    prev_from = (monday - timedelta(days=7)).isoformat()
    assert client.get(f"/v1/digest?device_id={dev()}&period=week&date={prev_from}", headers=h).status_code == 404
    client.post("/v1/reports/daily", json=report(today.isoformat(), final=False), headers=DEV_KEY)
    client.post("/v1/reports/daily", json=report(today.isoformat(), final=False), headers=DEV_KEY)
    wk = client.get(f"/v1/digest?device_id={dev()}&period=week&date={prev_from}", headers=h)
    assert wk.status_code == 200 and wk.json()["period"]["from"] == prev_from
    entries = client.get("/v1/ledger", headers=DEV_KEY).json()["entries"]
    weekly = [e for e in entries if e["kind"] == "digest" and e["payload"]["period"]["kind"] == "week"]
    assert len(weekly) == 1  # second upload does not regenerate


def test_digest_is_parent_only(client):
    assert client.get(f"/v1/digest?device_id={dev()}", headers=DEV_KEY).status_code in (401, 403)
    assert client.post(f"/v1/digest/regenerate?device_id={dev()}", headers=parent_headers("other")).status_code == 404


def test_eval_helpers():
    import importlib.util
    from pathlib import Path
    spec = importlib.util.spec_from_file_location("evalrun", Path(__file__).parent.parent / "eval" / "run.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    assert m.wilson(14, 14).startswith("14/14 = 100% (95% CI 78%")
    assert m.keyword_block({"main_text": "Free beer tonight"}, ["beer"]) and not m.keyword_block({"main_text": "beers"}, ["beer"])
    assert m.keyword_block({"title": "القمار هنا"}, ["القمار"])


def test_tip_library():
    """ADR-37: 30-50 cited bilingual tips, and every rule area has a tip in every band."""
    from aegis.guardrails import policy
    from aegis.agents.digest import gender_problem
    tips = policy.load("tips.yaml")["tips"]
    assert 30 <= len(tips) <= 60 and len({t["tip_id"] for t in tips}) == len(tips)
    for t in tips:
        assert t["en"].strip() and t["ar-EG"].strip() and t["source"].strip() and t["url"].startswith("https://"), t["tip_id"]
        assert not gender_problem([t["en"], t["ar-EG"]]), t["tip_id"]  # the teen's gender is unknown (ADR-16)
    areas = {"sleep_late_night", "study_leisure", "screen_time", "online_safety", "values_layer", "severe_pattern",
             "reported_counts", "harmful_content", "general"}
    for band in ("8-12", "13-15", "16-17"):
        assert {t["area"] for t in tips if band in t["bands"]} == areas, band


def test_digest_carries_both_languages(client, monkeypatch):
    """The dashboard and sidebar show the digest in their own language: the model writes both, guarded alike."""
    from aegis.models import router
    calls = []
    ar = ["الأسبوع كان هادي عموماً.", "المذاكرة ماشية زي المعتاد.", "جرّب النصيحة اللي تحت."]

    async def fake(messages, schema):
        calls.append(messages)
        assert "sentences_translation" in schema["required"] and "Egyptian Arabic" in messages[0]["content"]
        ids = schema["properties"]["signals"]["items"]["properties"]["signal_id"]["enum"]
        out = {"signals": [{"signal_id": i, "include": True, "status": "green"} for i in ids], "tip_id": "late_night_02",
               "sentences": ["A calm week overall.", "Study looks steady.", "Try the tip below."],
               "sentences_translation": ["فيه ٣ ليالي سهر.", ar[1], ar[2]]}
        if len(calls) == 2:
            out["sentences_translation"] = ar
        return out

    monkeypatch.setattr(router, "digest", fake)
    seed(client)
    d = regen(client)
    assert len(calls) == 2 and len(d["guard_failures"]) == 1  # a number in the translation is rejected too
    tr = d["translations"]
    assert tr["ar-EG"]["sentences"] == ar and tr["en"]["sentences"] == d["sentences"]
    assert len(tr["ar-EG"]["changes"]) == len(d["areas"]) and tr["en"]["changes"] == [a["change"] for a in d["areas"]]
    assert all(any("؀" <= ch <= "ۿ" for ch in c) for c in tr["ar-EG"]["changes"])
    assert tr["ar-EG"]["tip_text"] != tr["en"]["tip_text"]


def test_harmful_blocks_in_one_day_are_never_hidden(client, monkeypatch):
    """Twenty self-harm blocks in one afternoon must reach the parent, with a fitting tip, even if the model says 'all fine'."""
    from aegis.models import router

    async def fake(messages, schema):
        ids = schema["properties"]["signals"]["items"]["properties"]["signal_id"]["enum"]
        return {"signals": [{"signal_id": i, "include": False, "status": "green"} for i in ids], "tip_id": "late_night_01",
                "sentences": ["Browsing looked steady.", "Nothing stood out this time.", "Try the tip below."]}

    monkeypatch.setattr(router, "digest", fake)
    client.post("/v1/reports/daily", json=report("2026-12-02", blocks={"self_harm": 20, "violence": 2}), headers=DEV_KEY)
    d = regen(client)
    areas = {a["area"]: a for a in d["areas"]}
    assert areas["harmful_content"]["status"] == "yellow"
    assert areas["harmful_content"]["change"] == "pages blocked on harmful topics: 22 (self-harm 20, violence 2)"
    assert d["tip"]["tip_id"].startswith("harmful_")
    ar = d["translations"]["ar-EG"]
    assert any("إيذاء النفس 20" in c for c in ar["changes"])


def test_template_mentions_harmful_blocks(client, monkeypatch):
    from aegis.models import router
    from aegis.models.registry import WorkerUnavailable

    async def offline(messages, schema):
        raise WorkerUnavailable("offline")

    monkeypatch.setattr(router, "digest", offline)
    client.post("/v1/reports/daily", json=report("2026-12-02", blocks={"self_harm": 3}), headers=DEV_KEY)
    d = regen(client)
    assert d["generated_by"] == "template" and "harmful topics" in d["sentences"][1]
    assert d["tip"]["tip_id"].startswith("harmful_")
