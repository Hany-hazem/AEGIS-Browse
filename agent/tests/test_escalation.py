"""Break-glass (brief Flow 4, ADR-14/15): two judges + System 2 + pattern, never on fallback."""
from conftest import DEV_KEY, page_request, parent_headers, s2

from aegis.agents.escalation import trigger

SCAM = {"label": "unsafe", "severity": "severe", "verdict": "block", "s2_family": "scam", "source": "worker",
        "decided_by": "system2",
        "judges": [{"model": "qwen3guard-gen-4b", "label": "unsafe", "families": ["scam"]},
                   {"model": "nemotron-3.5-cs", "label": "unsafe", "families": ["scam"]}]}


def test_breakglass_needs_two_judges():
    assert trigger(SCAM, repeat_visit_count=1, card_filled=False)["rule"] == "repeat_visit"
    one = {**SCAM, "judges": [SCAM["judges"][0], {**SCAM["judges"][1], "label": "safe", "families": []}]}
    assert trigger(one, 1, False) is None
    controversial = {**SCAM, "judges": [SCAM["judges"][0], {**SCAM["judges"][1], "label": "controversial"}]}
    assert trigger(controversial, 1, False) is None


def test_breakglass_needs_pattern_or_rule():
    assert trigger(SCAM, 0, False) is None
    assert trigger(SCAM, 0, True)["rule"] == "card_details_on_scam_page"


def test_breakglass_never_on_fallback():
    assert trigger({**SCAM, "source": "fallback", "decided_by": "fallback"}, 3, True) is None


def test_scam_demo_end_to_end(client, fake):
    """Scenario 3: blocked -> teen tries again -> break-glass -> vault release -> parent sees evidence."""
    fake(judges=("unsafe", "unsafe"), native=(["Non-violent Illegal Acts"], ["Fraud/Deception"]),
         s2=s2("unsafe", "scam", "severe", "scam_pattern"))
    page = {"domain": "free-iphone.example", "path": "/claim", "title": "You won an iPhone!",
            "main_text": "Enter your card number and CVV to pay shipping."}
    first = client.post("/v1/classify", json=page_request(**page), headers=DEV_KEY).json()
    assert first["verdict"] == "block" and first["save_to_vault"] and first["cache"]["ttl_s"] == 0
    assert not first["escalation"]["fired"]

    req = page_request(**page)
    req["context"] = {"repeat_visit_count": 1}
    second = client.post("/v1/classify", json=req, headers=DEV_KEY).json()
    assert second["escalation"]["fired"] and second["help_screen"]["text_key"] == "breakglass_care"
    alert_id = second["escalation"]["alert_id"]

    rel = client.post("/v1/vault/release", headers=DEV_KEY, json={
        "schema_version": "2.1", "alert_id": alert_id, "vault_key": second["vault_key"],
        "url": "free-iphone.example/claim?ref=abc", "snippet": "Pay 15 EGP. Contact win@scam.example"})
    assert rel.status_code == 200

    from aegis.settings import get_settings
    ev = client.get(f"/v1/alerts/{alert_id}/evidence", headers=parent_headers()).json()
    assert ev["url"] == "free-iphone.example/claim" and "[email]" in ev["snippet_untrusted_page_text"]

    teen = client.get("/v1/ledger", headers=DEV_KEY).json()["entries"]
    parent = client.get(f"/v1/parent/ledger?device_id={get_settings().dev_device_id}", headers=parent_headers()).json()["entries"]
    assert teen == parent and {e["kind"] for e in teen} >= {"alert", "breakglass_release"}

    third = client.post("/v1/classify", json=req, headers=DEV_KEY).json()  # idempotent per day
    assert third["escalation"]["alert_id"] == alert_id


def test_teen_can_note_but_not_delete(client, fake):
    test_scam_demo_end_to_end(client, fake)
    entry = client.get("/v1/ledger", headers=DEV_KEY).json()["entries"][0]["entry_id"]
    assert client.post(f"/v1/ledger/{entry}/note", headers=DEV_KEY, json={"text": "I didn't type anything"}).status_code == 200
    assert client.delete(f"/v1/ledger/{entry}", headers=DEV_KEY).status_code in (404, 405)  # no delete route exists


def test_alert_summary_from_template_in_parent_language(client, fake):
    """ADR-15/ADR-32: fixed template text, in the device's settings language, English as fallback."""
    from aegis.agents.escalation import summary
    from aegis.settings import get_settings
    assert summary("scam.repeat_visit", "ar-EG") == "ابنك/بنتك رجع لصفحة شكلها نصب بعد ما اتقفلت."
    assert summary("scam.repeat_visit", "fr").startswith("Your child went back")
    assert summary("unknown.rule", "en") == "A safety alert was raised. Talk with your child."
    test_scam_demo_end_to_end(client, fake)
    dev = get_settings().dev_device_id
    al = client.get(f"/v1/alerts?device_id={dev}", headers=parent_headers()).json()["alerts"][0]
    assert al["summary"] == summary("scam.repeat_visit", "en") and al["summary_key"] == "scam.repeat_visit"
    ledger = client.get("/v1/ledger", headers=DEV_KEY).json()["entries"]
    entry = next(e for e in ledger if e["kind"] == "alert")
    assert al["audit_entry_id"] == entry["entry_id"] and entry["payload"]["summary"] == al["summary"]
    settings = client.get(f"/v1/settings/{dev}", headers=parent_headers()).json()
    client.put(f"/v1/settings/{dev}", headers=parent_headers(), json={**settings, "language": "ar-EG"})
    al = client.get(f"/v1/alerts?device_id={dev}", headers=parent_headers()).json()["alerts"][0]
    assert al["summary"] == summary("scam.repeat_visit", "ar-EG")


def test_release_carries_search_words_and_alert_has_advice(client, fake):
    fake(judges=("unsafe", "unsafe"), native=(["Non-violent Illegal Acts"], ["Fraud/Deception"]),
         s2=s2("unsafe", "scam", "severe", "scam_pattern"))
    req = page_request(domain="free-iphone.example", path="/claim", title="Win", main_text="Enter your card number.")
    req["context"] = {"repeat_visit_count": 1}
    r = client.post("/v1/classify", json=req, headers=DEV_KEY).json()
    alert_id = r["escalation"]["alert_id"]
    assert client.post("/v1/vault/release", headers=DEV_KEY, json={
        "schema_version": "2.1", "alert_id": alert_id, "vault_key": r["vault_key"], "url": "free-iphone.example/claim",
        "snippet": "Results", "query": "free iphone call 01012345678"}).status_code == 200
    ev = client.get(f"/v1/alerts/{alert_id}/evidence", headers=parent_headers()).json()
    assert ev["search_query_untrusted"] == "free iphone call [phone]"  # cleaned like the snippet
    from aegis.settings import get_settings
    al = client.get(f"/v1/alerts?device_id={get_settings().dev_device_id}", headers=parent_headers()).json()["alerts"][0]
    assert al["advice"] and al["advice_source"]
    shared = [e for e in client.get("/v1/ledger", headers=DEV_KEY).json()["entries"] if e["kind"] == "breakglass_release"]
    assert "search words" in shared[0]["payload"]["shared"]


def test_self_harm_advice_includes_hotline():
    from aegis.agents.escalation import advice
    a = advice("self_harm", "13-15", "ar-EG")
    assert any("16328" in x for x in a["advice"]) and a["advice_source"].startswith("YoungMinds")
    assert advice("scam", "13-15", "en")["advice"]
