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


def test_totp_rfc6238_verify_and_replay_protection():
    from aegis.api import totp
    # RFC 6238 Appendix B test vector for SHA1 secret "12345678901234567890" at t=59 (step 1) -> 94287082 (6 digits: 287082)
    b32 = "GEZDGNBVGY3TQOJQGEZDGNBVGY3TQOJQ"
    assert totp.totp_at(b32, 1) == "287082"
    assert totp.verify_totp(b32, "287082", now_ts=59) == 1
    assert totp.verify_totp(b32, "287 082", now_ts=65, window=1) == 1
    assert totp.verify_totp(b32, "287082", now_ts=59, last_step=1) is None


def test_totp_setup_login_recovery_and_disable_flow(client, monkeypatch):
    import time as _time
    from aegis.api import totp
    reg = client.post("/v1/auth/register", json={"email": "totp@example.com", "password": "initial-password"})
    assert reg.status_code == 200
    hdr = {"Authorization": f"Bearer {reg.json()['token']}"}

    st0 = client.get("/v1/auth/totp/status", headers=hdr).json()
    assert st0 == {"enabled": False, "recovery_codes_remaining": 0, "has_account": True}
    assert client.post("/v1/auth/totp/enable", headers=hdr, json={"code": "123456"}).status_code == 400

    setup = client.post("/v1/auth/totp/setup", headers=hdr)
    assert setup.status_code == 200
    secret = setup.json()["secret"]
    assert setup.json()["otpauth_uri"].startswith("otpauth://totp/")

    assert client.post("/v1/auth/totp/enable", headers=hdr, json={"code": "000000"}).status_code == 401

    step0 = int(_time.time() // 30)
    code0 = totp.totp_at(secret, step0)
    en = client.post("/v1/auth/totp/enable", headers=hdr, json={"code": code0})
    assert en.status_code == 200 and en.json()["enabled"] is True
    recovery = en.json()["recovery_codes"]
    assert len(recovery) == 8

    # Can't re-run setup while enabled
    assert client.post("/v1/auth/totp/setup", headers=hdr).status_code == 409

    # Step 1 of 2FA login: returns challenge_token, NOT a session token
    l1 = client.post("/v1/auth/login", json={"email": "totp@example.com", "password": "initial-password"})
    assert l1.status_code == 200
    assert l1.json()["totp_required"] is True and "token" not in l1.json()
    ch = l1.json()["challenge_token"]

    # Challenge token cannot be used as a parent session token
    assert client.get("/v1/devices", headers={"Authorization": f"Bearer {ch}"}).status_code == 401

    # Replay of step0 is rejected; step0 + 1 (within +-1 window) succeeds
    assert client.post("/v1/auth/login/totp", json={"challenge_token": ch, "code": code0}).status_code == 401
    code1 = totp.totp_at(secret, step0 + 1)
    l2 = client.post("/v1/auth/login/totp", json={"challenge_token": ch, "code": code1})
    assert l2.status_code == 200 and "token" in l2.json() and l2.json()["recovery_used"] is False
    assert client.get("/v1/devices", headers={"Authorization": f"Bearer {l2.json()['token']}"}).status_code == 200

    # Recovery code login works once, decrements remaining count, then cannot be reused
    l3_ch = client.post("/v1/auth/login", json={"email": "totp@example.com", "password": "initial-password"}).json()["challenge_token"]
    rec_login = client.post("/v1/auth/login/totp", json={"challenge_token": l3_ch, "code": recovery[0]})
    assert rec_login.status_code == 200 and rec_login.json()["recovery_used"] is True
    assert client.get("/v1/auth/totp/status", headers=hdr).json()["recovery_codes_remaining"] == 7
    assert client.post("/v1/auth/login/totp", json={"challenge_token": l3_ch, "code": recovery[0]}).status_code == 401

    # Disable requires password + valid TOTP/recovery code
    assert client.post("/v1/auth/totp/disable", headers=hdr, json={"password": "wrong", "code": recovery[1]}).status_code == 401
    assert client.post("/v1/auth/totp/disable", headers=hdr, json={"password": "initial-password", "code": "999999"}).status_code == 401
    dis = client.post("/v1/auth/totp/disable", headers=hdr, json={"password": "initial-password", "code": recovery[1]})
    assert dis.status_code == 200 and dis.json()["enabled"] is False
    assert client.post("/v1/auth/login", json={"email": "totp@example.com", "password": "initial-password"}).status_code == 200


def test_password_change_with_and_without_totp(client):
    import time as _time
    from aegis.api import totp
    reg = client.post("/v1/auth/register", json={"email": "chg@example.com", "password": "password-one"})
    hdr = {"Authorization": f"Bearer {reg.json()['token']}"}

    assert client.post("/v1/auth/password/change", headers=hdr, json={
        "current_password": "wrong", "new_password": "password-two",
    }).status_code == 401
    assert client.post("/v1/auth/password/change", headers=hdr, json={
        "current_password": "password-one", "new_password": "password-two",
    }).status_code == 200
    assert client.post("/v1/auth/login", json={"email": "chg@example.com", "password": "password-one"}).status_code == 401
    assert client.post("/v1/auth/login", json={"email": "chg@example.com", "password": "password-two"}).status_code == 200

    # Enable TOTP, verify change requires TOTP/recovery code
    secret = client.post("/v1/auth/totp/setup", headers=hdr).json()["secret"]
    step = int(_time.time() // 30)
    rec = client.post("/v1/auth/totp/enable", headers=hdr, json={"code": totp.totp_at(secret, step)}).json()["recovery_codes"]
    assert client.post("/v1/auth/password/change", headers=hdr, json={
        "current_password": "password-two", "new_password": "password-three",
    }).status_code == 401
    assert client.post("/v1/auth/password/change", headers=hdr, json={
        "current_password": "password-two", "new_password": "password-three", "totp_code": rec[0],
    }).status_code == 200
    l_res = client.post("/v1/auth/login", json={"email": "chg@example.com", "password": "password-three", "totp_code": rec[1]})
    assert l_res.status_code == 200 and "token" in l_res.json()


def test_password_forgot_email_reset_and_retention(client, monkeypatch):
    from datetime import timedelta
    from aegis.api import email as email_mod
    from aegis.store import retention
    from aegis.store.db import ParentRow, PasswordResetToken, now, session
    from sqlalchemy import select

    client.post("/v1/auth/register", json={"email": "reset@example.com", "password": "old-password-1"})
    sent: list[tuple[str, str]] = []
    monkeypatch.setattr(email_mod, "is_configured", lambda: True)
    monkeypatch.setattr(email_mod, "send_password_reset", lambda to, url: sent.append((to, url)) or True)

    # Unknown email still returns 200 without sending
    unk = client.post("/v1/auth/password/forgot", json={"email": "nobody@example.com"})
    assert unk.status_code == 200 and unk.json()["ok"] is True and sent == []

    ok = client.post("/v1/auth/password/forgot", json={"email": "reset@example.com"})
    assert ok.status_code == 200 and ok.json() == {"ok": True, "email_configured": True}
    assert len(sent) == 1 and "?reset_token=" in sent[0][1]
    token = sent[0][1].split("?reset_token=", 1)[1]

    assert client.post("/v1/auth/password/reset", json={"token": "bad-token-value-123456", "new_password": "new-password-2"}).status_code == 400
    assert client.post("/v1/auth/password/reset", json={"token": token, "new_password": "new-password-2"}).status_code == 200
    # Reusing the same token fails
    assert client.post("/v1/auth/password/reset", json={"token": token, "new_password": "new-password-3"}).status_code == 400
    assert client.post("/v1/auth/login", json={"email": "reset@example.com", "password": "new-password-2"}).status_code == 200

    # Retention purges used and expired reset tokens, keeps valid active ones
    with session() as s:
        pid = s.scalar(select(ParentRow.parent_id).where(ParentRow.email == "reset@example.com"))
        s.add(PasswordResetToken(token_hash="expired_tok", parent_id=pid, expires_at=now() - timedelta(minutes=1), used=False))
        s.add(PasswordResetToken(token_hash="live_tok", parent_id=pid, expires_at=now() + timedelta(minutes=10), used=False))
        s.commit()
    retention.purge()
    with session() as s:
        assert [r.token_hash for r in s.query(PasswordResetToken).all()] == ["live_tok"]


def test_password_reset_via_totp_and_rate_limit(client):
    import time as _time
    from aegis.api import totp
    client.post("/v1/auth/register", json={"email": "nototp@example.com", "password": "password-1234"})
    reg = client.post("/v1/auth/register", json={"email": "rtotp@example.com", "password": "password-1234"})
    hdr = {"Authorization": f"Bearer {reg.json()['token']}"}
    secret = client.post("/v1/auth/totp/setup", headers=hdr).json()["secret"]
    step = int(_time.time() // 30)
    rec = client.post("/v1/auth/totp/enable", headers=hdr, json={"code": totp.totp_at(secret, step)}).json()["recovery_codes"]

    # Account without TOTP cannot use reset-totp
    assert client.post("/v1/auth/password/reset-totp", json={
        "email": "nototp@example.com", "code": "123456", "new_password": "password-new",
    }).status_code == 401

    # Reset via TOTP (step + 1) succeeds
    r1 = client.post("/v1/auth/password/reset-totp", json={
        "email": "rtotp@example.com", "code": totp.totp_at(secret, step + 1), "new_password": "password-5678",
    })
    assert r1.status_code == 200
    assert client.post("/v1/auth/login", json={
        "email": "rtotp@example.com", "password": "password-5678", "totp_code": rec[0],
    }).status_code == 200

    # Reset via recovery code also works, and wrong tries hit 429
    r2 = client.post("/v1/auth/password/reset-totp", json={
        "email": "rtotp@example.com", "code": rec[1], "new_password": "password-9999",
    })
    assert r2.status_code == 200
    for _ in range(MAX_ATTEMPTS_PER_MIN):
        client.post("/v1/auth/password/reset-totp", json={
            "email": "rtotp@example.com", "code": "000000", "new_password": "password-0000",
        })
    assert client.post("/v1/auth/password/reset-totp", json={
        "email": "rtotp@example.com", "code": rec[2], "new_password": "password-0000",
    }).status_code == 429


def test_profile_get_and_update_name_and_email(client):
    client.post("/v1/auth/register", json={"email": "other@example.com", "password": "other-password-1"})
    reg = client.post("/v1/auth/register", json={
        "email": "me@example.com", "password": "me-password-1", "display_name": "Original Family",
    })
    hdr = {"Authorization": f"Bearer {reg.json()['token']}"}

    me = client.get("/v1/auth/me", headers=hdr)
    assert me.status_code == 200
    body = me.json()
    assert body["has_account"] is True
    assert body["email"] == "me@example.com"
    assert body["display_name"] == "Original Family"
    assert body["totp_enabled"] is False
    assert body["recovery_codes_remaining"] == 0
    assert body["created_at"]

    # Update display name
    up_name = client.patch("/v1/auth/me", headers=hdr, json={"display_name": "  Updated Family  "})
    assert up_name.status_code == 200
    assert up_name.json()["display_name"] == "Updated Family"
    assert client.get("/v1/auth/me", headers=hdr).json()["display_name"] == "Updated Family"
    l1 = client.post("/v1/auth/login", json={"email": "me@example.com", "password": "me-password-1"})
    assert l1.status_code == 200 and l1.json()["display_name"] == "Updated Family"

    # Email change requires current_password
    assert client.patch("/v1/auth/me", headers=hdr, json={"email": "newme@example.com"}).status_code == 401
    assert client.patch("/v1/auth/me", headers=hdr, json={
        "email": "newme@example.com", "current_password": "wrong-password",
    }).status_code == 401

    # Email conflict rejected even with valid password
    assert client.patch("/v1/auth/me", headers=hdr, json={
        "email": "other@example.com", "current_password": "me-password-1",
    }).status_code == 409

    # Valid email change succeeds and updates login credentials
    up_email = client.patch("/v1/auth/me", headers=hdr, json={
        "email": "NEWME@example.com", "current_password": "me-password-1",
    })
    assert up_email.status_code == 200
    assert up_email.json()["email"] == "newme@example.com"
    assert client.post("/v1/auth/login", json={"email": "me@example.com", "password": "me-password-1"}).status_code == 401
    assert client.post("/v1/auth/login", json={"email": "newme@example.com", "password": "me-password-1"}).status_code == 200
