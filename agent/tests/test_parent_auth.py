"""Tests for Task 2 parent auth, device listing, pairing, and dashboard-facing endpoints."""
from aegis.api import parent_auth
from aegis.api.parent_auth import MAX_ATTEMPTS_PER_MIN, REGISTER_PER_MIN_PER_IP, _verify
from aegis.settings import get_settings


def test_register_login_and_pair_flow(client):
    reg = client.post("/v1/auth/register", json={
        "email": "Parent@Example.com ",
        "password": "correct-horse-battery",
        "display_name": "  Nadia  ",
    })
    assert reg.status_code == 200
    body = reg.json()
    assert body["display_name"] == "Nadia"
    assert "token" in body
    headers = {"Authorization": f"Bearer {body['token']}"}

    # Duplicate email (any case) returns 409
    dup = client.post("/v1/auth/register", json={
        "email": "PARENT@example.com",
        "password": "another-password",
    })
    assert dup.status_code == 409

    # Whitespace-only display_name rejected with 422
    blank_name = client.post("/v1/auth/register", json={
        "email": "other@example.com",
        "password": "correct-horse-battery",
        "display_name": "   ",
    })
    assert blank_name.status_code == 422

    # Initially no devices
    assert client.get("/v1/devices", headers=headers).json() == {"devices": []}

    # Start pairing from browser, confirm as parent
    code = client.post("/v1/pair/start").json()["code"]
    conf = client.post("/v1/pair/confirm", headers=headers, json={"code": code, "consent_version": "2026-12-v1"})
    assert conf.status_code == 200
    dev_id = conf.json()["device_id"]

    # Family device list now includes the paired device
    devs = client.get("/v1/devices", headers=headers).json()["devices"]
    assert len(devs) == 1
    assert devs[0]["device_id"] == dev_id
    assert devs[0]["active"] is True
    assert devs[0]["consent_version"] == "2026-12-v1"

    # Update settings and verify ledger records both pairing and settings change
    st = client.get(f"/v1/settings/{dev_id}", headers=headers).json()
    put = client.put(f"/v1/settings/{dev_id}", headers=headers, json={**st, "language": "ar-EG", "values_strictness": "stricter"})
    assert put.status_code == 200
    assert set(put.json()["changed"]) == {"language", "values_strictness"}

    ledger = client.get(f"/v1/parent/ledger?device_id={dev_id}", headers=headers).json()["entries"]
    assert len(ledger) == 2
    assert all(e["kind"] == "settings_change" for e in ledger)

    # Login returns a working token; wrong password returns 401
    bad = client.post("/v1/auth/login", json={"email": "parent@example.com", "password": "wrong-password"})
    assert bad.status_code == 401
    good = client.post("/v1/auth/login", json={"email": "parent@example.com", "password": "correct-horse-battery"})
    assert good.status_code == 200
    assert "token" in good.json()


def test_login_rate_limit_and_no_input_echo(client):
    client.post("/v1/auth/register", json={"email": "limit@example.com", "password": "supersecretpassword"})
    bad_pw = "secret-password-canary"
    bad_req = client.post("/v1/auth/register", json={"email": "not-an-email", "password": bad_pw, "extra": 1})
    assert bad_req.status_code == 422
    assert bad_pw not in bad_req.text

    for _ in range(MAX_ATTEMPTS_PER_MIN):
        r = client.post("/v1/auth/login", json={"email": "limit@example.com", "password": "wrong"})
        assert r.status_code == 401
    blocked = client.post("/v1/auth/login", json={"email": "limit@example.com", "password": "supersecretpassword"})
    assert blocked.status_code == 429


def test_register_is_rate_limited_per_ip(client):
    ip_hdr = {"X-Forwarded-For": "198.51.100.1, 203.0.113.42"}
    for i in range(REGISTER_PER_MIN_PER_IP):
        r = client.post("/v1/auth/register", headers=ip_hdr, json={
            "email": f"u{i}@example.com",
            "password": "correct-horse-battery",
        })
        assert r.status_code == 200
    blocked = client.post("/v1/auth/register", headers=ip_hdr, json={
        "email": "overflow@example.com",
        "password": "correct-horse-battery",
    })
    assert blocked.status_code == 429


def test_missing_parent_jwt_secret_returns_503_and_verify_checks_scheme(client, monkeypatch):
    assert _verify("pw", "bcrypt$16384$8$1$AAAA$BBBB") is False
    monkeypatch.setattr(get_settings(), "parent_jwt_secret", "")
    assert client.post("/v1/auth/register", json={"email": "a@b.co", "password": "password123"}).status_code == 503
    assert client.post("/v1/auth/login", json={"email": "a@b.co", "password": "password123"}).status_code == 503
    parent_auth.clear_throttles()
