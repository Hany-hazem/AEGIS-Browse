"""Child profiles: the parent names each child; a child's devices share settings, ledger, alerts, stats and digest."""
from conftest import parent_headers
from test_stats import report


def pair(client, family=None, **child):
    st = client.post("/v1/pair/start?platform=win").json()
    r = client.post("/v1/pair/confirm", headers=parent_headers(family),
                    json={"code": st["code"], "consent_version": "v1", **child})
    assert r.status_code == 200, r.text
    return st["device_id"], {"Authorization": f"Bearer {st['device_key']}"}, r.json()["child_id"]


def test_second_device_joins_the_same_child(client):
    d1, k1, omar = pair(client, child_name="Omar", age_band="16-17")
    d2, k2, same = pair(client, child_id=omar)
    assert same == omar
    kids = client.get("/v1/children", headers=parent_headers()).json()["children"]
    o = next(k for k in kids if k["child_id"] == omar)
    assert o["name"] == "Omar" and o["age_band"] == "16-17" and {d["device_id"] for d in o["devices"]} == {d1, d2}
    assert all(d["platform"] == "win" for d in o["devices"])

    # one day on each computer adds up; the teen sees the same ledger on both
    client.post("/v1/reports/daily", json=report("2026-12-02", pages=10), headers=k1)
    client.post("/v1/reports/daily", json=report("2026-12-02", pages=5, blocks={"self_harm": 2}), headers=k2)
    st = client.get(f"/v1/stats?device_id={d1}&period=day&date=2026-12-02", headers=parent_headers()).json()
    assert st["blocks_by_category"]["self_harm"] == 2 and st["blocks_by_category"]["scam"] == 1
    assert client.get("/v1/ledger", headers=k1).json() == client.get("/v1/ledger", headers=k2).json()

    # settings set through either device apply to both
    s = client.get(f"/v1/settings/{d2}", headers=parent_headers()).json()
    assert client.put(f"/v1/settings/{d2}", headers=parent_headers(), json={**s, "language": "ar-EG"}).status_code == 200
    assert client.get(f"/v1/settings/{d1}", headers=parent_headers()).json()["language"] == "ar-EG"


def test_old_style_pairing_gets_a_numbered_child_and_can_be_merged(client):
    d1, _, a = pair(client, child_name="Sara")
    d2, _, b = pair(client)                       # older dashboard: no child chosen
    kids = {k["child_id"]: k for k in client.get("/v1/children", headers=parent_headers()).json()["children"]}
    assert kids[b]["name"].startswith("Child ")
    # the parent moves the reinstall into Sara; the empty profile disappears
    assert client.patch(f"/v1/devices/{d2}", headers=parent_headers(), json={"child_id": a, "label": "New laptop"}).status_code == 200
    kids = {k["child_id"]: k for k in client.get("/v1/children", headers=parent_headers()).json()["children"]}
    assert b not in kids and {d["device_id"] for d in kids[a]["devices"]} == {d1, d2}
    assert client.patch(f"/v1/children/{a}", headers=parent_headers(), json={"name": "Sara H"}).status_code == 200


def test_retired_device_is_signed_out_but_history_stays(client):
    d1, k1, a = pair(client, child_name="Ali")
    d2, k2, _ = pair(client, child_id=a)
    client.post("/v1/reports/daily", json=report("2026-12-02", blocks={"violence": 3}), headers=k1)
    assert client.patch(f"/v1/devices/{d1}", headers=parent_headers(), json={"active": False}).status_code == 200
    assert client.get("/v1/ledger", headers=k1).status_code in (401, 403)
    st = client.get(f"/v1/stats?device_id={d2}&period=day&date=2026-12-02", headers=parent_headers()).json()
    assert st["blocks_by_category"]["violence"] == 3


def test_cannot_pair_into_another_familys_child(client):
    _, _, theirs = pair(client, family="00000000-0000-4000-8000-0000000000f2", child_name="X")
    st = client.post("/v1/pair/start").json()
    r = client.post("/v1/pair/confirm", headers=parent_headers(), json={"code": st["code"], "consent_version": "v1",
                                                                       "child_id": theirs})
    assert r.status_code == 404


def test_dashboard_may_send_patch(client):
    """The rename / move / remove buttons send PATCH from the dashboard's origin: CORS must allow it."""
    from aegis.settings import get_settings
    origin = get_settings().allowed_origins.split(",")[0].strip()
    r = client.options("/v1/children/x", headers={"Origin": origin, "Access-Control-Request-Method": "PATCH"})
    assert r.status_code == 200 and "PATCH" in r.headers["access-control-allow-methods"]
