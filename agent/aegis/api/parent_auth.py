"""Parent accounts: register, login, TOTP 2FA, and password reset (brief section 5).

Returns the HS256 parent JWT that auth.parent() checks.
Passwords are hashed with scrypt (Python standard library, no extra dependency) and are never logged."""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import re
import secrets
import threading
import time
from collections import deque
from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError

from aegis.api import auth, email as email_mod, totp
from aegis.settings import get_settings
from aegis.store.db import Family, ParentRow, PasswordResetToken, now, session

router = APIRouter(prefix="/v1/auth", tags=["parent-auth"])

_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
_N, _R, _P = 2**14, 8, 1
_SCRYPT_SEM = threading.Semaphore(4)  # bounds concurrent 16 MiB scrypt calls on Render's 512 MB tier
MAX_ATTEMPTS_PER_MIN = 5
REGISTER_PER_MIN_PER_IP = 10
LOGIN_PER_MIN_PER_IP = 20
RESET_TOKEN_TTL_MIN = 30
_MAX_TRACKED_KEYS = 4096


# ---------------------------------------------------------------- password hashing

def _b64(raw: bytes) -> str:
    return base64.b64encode(raw).decode()


def _hash(password: str) -> str:
    salt = secrets.token_bytes(16)
    with _SCRYPT_SEM:
        dk = hashlib.scrypt(password.encode(), salt=salt, n=_N, r=_R, p=_P, dklen=32)
    return f"scrypt${_N}${_R}${_P}${_b64(salt)}${_b64(dk)}"


def _verify(password: str, stored: str) -> bool:
    try:
        scheme, n, r, p, salt, want = stored.split("$")
        if scheme != "scrypt":
            return False
        with _SCRYPT_SEM:
            dk = hashlib.scrypt(password.encode(), salt=base64.b64decode(salt), n=int(n), r=int(r), p=int(p), dklen=32)
        return hmac.compare_digest(dk, base64.b64decode(want))
    except (ValueError, TypeError):
        return False


_DUMMY_HASH = _hash("not-a-real-password")  # so an unknown email costs the same time as a wrong password


# ---------------------------------------------------------------- thread-safe bounded throttles

_attempts: dict[str, deque[float]] = {}
_attempts_lock = threading.Lock()


def clear_throttles() -> None:
    with _attempts_lock:
        _attempts.clear()


def _evict_expired(now_t: float) -> None:
    stale = []
    for k, q in _attempts.items():
        while q and now_t - q[0] > 60:
            q.popleft()
        if not q:
            stale.append(k)
    for k in stale:
        del _attempts[k]


def _check_rate(key: str, limit_per_min: int) -> None:
    t = time.monotonic()
    with _attempts_lock:
        q = _attempts.get(key)
        if q is not None:
            while q and t - q[0] > 60:
                q.popleft()
            if not q:
                del _attempts[key]
                q = None
        if q is None:
            if len(_attempts) >= _MAX_TRACKED_KEYS:
                _evict_expired(t)
            if len(_attempts) >= _MAX_TRACKED_KEYS:
                raise HTTPException(429, "too many attempts, try again in a minute")
            q = deque()
            _attempts[key] = q
        if len(q) >= limit_per_min:
            raise HTTPException(429, "too many attempts, try again in a minute")
        q.append(t)


def _client_ip(request: Request) -> str:
    """ADR-04/ADR-31: behind Render's proxy the client IP is the LAST X-Forwarded-For hop."""
    hops = [h.strip() for h in request.headers.get("x-forwarded-for", "").split(",") if h.strip()]
    return hops[-1] if hops else (request.client.host if request.client else "unknown")


def _throttle_ip(request: Request, bucket: str, limit_per_min: int) -> None:
    _check_rate(f"ip:{bucket}:{_client_ip(request)}", limit_per_min)


def _throttle_email(email: str) -> None:
    _check_rate(f"email:{email}", MAX_ATTEMPTS_PER_MIN)


# ---------------------------------------------------------------- request models (never echo input)

class _Req(BaseModel):
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)

    @field_validator("email", check_fields=False)
    @classmethod
    def _email(cls, v: str | None) -> str | None:
        if v is None:
            return None
        v = v.strip().lower()
        if not _EMAIL.match(v):
            raise ValueError("invalid email")
        return v


class RegisterBody(_Req):
    email: str = Field(max_length=254)
    password: str = Field(min_length=8, max_length=128)
    display_name: str = Field(default="Family", min_length=1, max_length=100)

    @field_validator("display_name", mode="before")
    @classmethod
    def _strip_display_name(cls, v: object) -> object:
        return v.strip() if isinstance(v, str) else v


class LoginBody(_Req):
    email: str = Field(max_length=254)
    password: str = Field(min_length=1, max_length=128)
    totp_code: str | None = Field(default=None, max_length=32)


class LoginTotpBody(_Req):
    challenge_token: str = Field(min_length=10, max_length=1024)
    code: str = Field(min_length=1, max_length=32)


class TotpEnableBody(_Req):
    code: str = Field(min_length=1, max_length=32)


class TotpDisableBody(_Req):
    password: str = Field(min_length=1, max_length=128)
    code: str = Field(min_length=1, max_length=32)


class PasswordChangeBody(_Req):
    current_password: str = Field(min_length=1, max_length=128)
    new_password: str = Field(min_length=8, max_length=128)
    totp_code: str | None = Field(default=None, max_length=32)


class PasswordForgotBody(_Req):
    email: str = Field(max_length=254)


class PasswordResetBody(_Req):
    token: str = Field(min_length=16, max_length=256)
    new_password: str = Field(min_length=8, max_length=128)


class PasswordResetTotpBody(_Req):
    email: str = Field(max_length=254)
    code: str = Field(min_length=1, max_length=32)
    new_password: str = Field(min_length=8, max_length=128)


class ProfileUpdateBody(_Req):
    display_name: str | None = Field(default=None, min_length=1, max_length=100)
    email: str | None = Field(default=None, max_length=254)
    current_password: str | None = Field(default=None, min_length=1, max_length=128)

    @field_validator("display_name", mode="before")
    @classmethod
    def _strip_profile_name(cls, v: object) -> object:
        return v.strip() if isinstance(v, str) else v


def _need_secret() -> None:
    if not get_settings().parent_jwt_secret:
        raise HTTPException(503, "parent auth not configured")


def _mint_challenge(parent_id: str, ttl_s: int = 300) -> str:
    secret = get_settings().parent_jwt_secret.encode()
    head = auth._b64(json.dumps({"alg": "HS256", "typ": "JWT"}).encode())
    body = auth._b64(json.dumps({"sub": parent_id, "purpose": "totp_login", "exp": int(time.time()) + ttl_s}).encode())
    sig = auth._b64(hmac.new(secret, f"{head}.{body}".encode(), hashlib.sha256).digest())
    return f"{head}.{body}.{sig}"


def _verify_challenge(token: str) -> str:
    secret = get_settings().parent_jwt_secret.encode()
    try:
        head, body, sig = token.split(".")
        want = auth._b64(hmac.new(secret, f"{head}.{body}".encode(), hashlib.sha256).digest())
        if not hmac.compare_digest(want, sig) or json.loads(auth._unb64(head)).get("alg") != "HS256":
            raise ValueError
        claims = json.loads(auth._unb64(body))
        if claims.get("purpose") != "totp_login" or int(claims["exp"]) < time.time():
            raise ValueError
        return str(claims["sub"])
    except (ValueError, KeyError, json.JSONDecodeError):
        raise HTTPException(401, "invalid or expired challenge") from None


def _verify_totp_or_recovery(row: ParentRow, code: str) -> tuple[bool, bool, int | None, list[str] | None]:
    if not row.totp_secret_enc:
        return False, False, None, None
    secret = totp.decrypt_secret(row.totp_secret_enc)
    step = totp.verify_totp(secret, code, last_step=row.totp_last_step)
    if step is not None:
        return True, False, step, None
    matched, remaining = totp.consume_recovery_code(code, row.recovery_codes_hash)
    if matched:
        return True, True, None, remaining
    return False, False, None, None


# ---------------------------------------------------------------- endpoints (sync: scrypt runs in the threadpool)

@router.post("/register")
def register(body: RegisterBody, request: Request) -> dict:
    _need_secret()
    _throttle_ip(request, "reg", REGISTER_PER_MIN_PER_IP)
    with session() as s:
        if s.scalar(select(ParentRow.parent_id).where(ParentRow.email == body.email)) is not None:
            raise HTTPException(409, "email already registered")
    # Hash password outside the DB transaction so SQLite write locks / Neon pool connections aren't held during scrypt
    pw_hash = _hash(body.password)
    with session() as s:
        if s.scalar(select(ParentRow.parent_id).where(ParentRow.email == body.email)) is not None:
            raise HTTPException(409, "email already registered")
        family = Family(display_name=body.display_name)
        s.add(family)
        s.flush()
        s.add(ParentRow(email=body.email, password_hash=pw_hash, family_id=family.family_id,
                        display_name=body.display_name))
        try:
            s.commit()
        except IntegrityError:
            s.rollback()
            raise HTTPException(409, "email already registered") from None
        family_id = family.family_id
    return {"token": auth.mint_parent_jwt(family_id), "display_name": body.display_name}


@router.post("/login")
def login(body: LoginBody, request: Request) -> dict:
    _need_secret()
    _throttle_ip(request, "login", LOGIN_PER_MIN_PER_IP)
    _throttle_email(body.email)
    with session() as s:
        row = s.scalar(select(ParentRow).where(ParentRow.email == body.email))
        stored_hash = row.password_hash if row else _DUMMY_HASH
        family_id = row.family_id if row else ""
        display_name = row.display_name if row else ""
        totp_enabled = bool(row.totp_enabled) if row else False
        parent_id = row.parent_id if row else ""
    ok = _verify(body.password, stored_hash)
    if row is None or not ok:
        raise HTTPException(401, "wrong email or password")
    if totp_enabled:
        if not body.totp_code:
            return {"totp_required": True, "challenge_token": _mint_challenge(parent_id)}
        with session() as s:
            r = s.get(ParentRow, parent_id)
            assert r is not None
            matched, rec_used, step, remaining = _verify_totp_or_recovery(r, body.totp_code)
            if not matched:
                raise HTTPException(401, "invalid authenticator code")
            if step is not None:
                r.totp_last_step = step
            if rec_used:
                r.recovery_codes_hash = remaining
            s.commit()
    return {"token": auth.mint_parent_jwt(family_id), "display_name": display_name, "totp_enabled": totp_enabled}


@router.post("/login/totp")
def login_totp(body: LoginTotpBody, request: Request) -> dict:
    _need_secret()
    _throttle_ip(request, "login", LOGIN_PER_MIN_PER_IP)
    parent_id = _verify_challenge(body.challenge_token)
    _check_rate(f"totp:{parent_id}", MAX_ATTEMPTS_PER_MIN)
    with session() as s:
        row = s.get(ParentRow, parent_id)
        if row is None or not row.totp_enabled or not row.totp_secret_enc:
            raise HTTPException(401, "invalid or expired challenge")
        matched, rec_used, step, remaining = _verify_totp_or_recovery(row, body.code)
        if not matched:
            raise HTTPException(401, "invalid authenticator code")
        if step is not None:
            row.totp_last_step = step
        if rec_used:
            row.recovery_codes_hash = remaining
        family_id = row.family_id
        display_name = row.display_name
        s.commit()
    return {
        "token": auth.mint_parent_jwt(family_id),
        "display_name": display_name,
        "totp_enabled": True,
        "recovery_used": rec_used,
    }


def _profile_dict(row: ParentRow | None, fam: Family | None) -> dict:
    created = (row.created_at if row else None) or (fam.created_at if fam else None)
    return {
        "has_account": row is not None,
        "email": row.email if row else None,
        "display_name": row.display_name if row else (fam.display_name if fam else ""),
        "totp_enabled": bool(row.totp_enabled) if row else False,
        "recovery_codes_remaining": len(row.recovery_codes_hash or []) if row else 0,
        "created_at": created.isoformat() if created else None,
        "password_changed_at": row.password_changed_at.isoformat() if row and row.password_changed_at else None,
    }


@router.get("/me")
def get_me(p: auth.ParentPrincipal = Depends(auth.parent)) -> dict:
    with session() as s:
        row = s.scalar(select(ParentRow).where(ParentRow.family_id == p.family_id))
        fam = s.get(Family, p.family_id)
        return _profile_dict(row, fam)


@router.patch("/me")
def update_me(body: ProfileUpdateBody, request: Request,
              p: auth.ParentPrincipal = Depends(auth.parent)) -> dict:
    _throttle_ip(request, "profile", 20)
    if body.display_name is None and body.email is None:
        raise HTTPException(400, "no profile fields to update")
    stored_hash: str | None = None
    if body.email is not None:
        with session() as s:
            row = s.scalar(select(ParentRow).where(ParentRow.family_id == p.family_id))
            if row is None:
                raise HTTPException(404, "parent account not found")
            if body.email != row.email:
                stored_hash = row.password_hash
        if stored_hash is not None:
            if not body.current_password:
                raise HTTPException(401, "current password required to change email")
            if not _verify(body.current_password, stored_hash):
                raise HTTPException(401, "wrong password")
    with session() as s:
        row = s.scalar(select(ParentRow).where(ParentRow.family_id == p.family_id))
        fam = s.get(Family, p.family_id)
        if row is None and fam is None:
            raise HTTPException(404, "parent account not found")
        if body.email is not None and row is not None and body.email != row.email:
            taken = s.scalar(select(ParentRow.parent_id).where(ParentRow.email == body.email))
            if taken is not None:
                raise HTTPException(409, "email already registered")
            row.email = body.email
        if body.display_name is not None:
            if row is not None:
                row.display_name = body.display_name
            if fam is not None:
                fam.display_name = body.display_name
        try:
            s.commit()
        except IntegrityError:
            s.rollback()
            raise HTTPException(409, "email already registered") from None
        return _profile_dict(row, fam)


@router.get("/totp/status")
def totp_status(p: auth.ParentPrincipal = Depends(auth.parent)) -> dict:
    with session() as s:
        row = s.scalar(select(ParentRow).where(ParentRow.family_id == p.family_id))
        if row is None:
            return {"enabled": False, "recovery_codes_remaining": 0, "has_account": False}
        return {
            "enabled": bool(row.totp_enabled),
            "recovery_codes_remaining": len(row.recovery_codes_hash or []),
            "has_account": True,
        }


@router.post("/totp/setup")
def totp_setup(p: auth.ParentPrincipal = Depends(auth.parent)) -> dict:
    _need_secret()
    with session() as s:
        row = s.scalar(select(ParentRow).where(ParentRow.family_id == p.family_id))
        if row is None:
            raise HTTPException(404, "parent account not found")
        if row.totp_enabled:
            raise HTTPException(409, "authenticator already enabled")
        secret = totp.generate_secret()
        row.totp_secret_enc = totp.encrypt_secret(secret)
        row.totp_enabled = False
        email_addr = row.email
        s.commit()
    return {"secret": secret, "otpauth_uri": totp.provisioning_uri(secret, email_addr)}


@router.post("/totp/enable")
def totp_enable(body: TotpEnableBody, p: auth.ParentPrincipal = Depends(auth.parent)) -> dict:
    _need_secret()
    with session() as s:
        row = s.scalar(select(ParentRow).where(ParentRow.family_id == p.family_id))
        if row is None:
            raise HTTPException(404, "parent account not found")
        if row.totp_enabled:
            raise HTTPException(409, "authenticator already enabled")
        if not row.totp_secret_enc:
            raise HTTPException(400, "run authenticator setup first")
        secret = totp.decrypt_secret(row.totp_secret_enc)
        step = totp.verify_totp(secret, body.code)
        if step is None:
            raise HTTPException(401, "invalid authenticator code")
        codes, hashes = totp.generate_recovery_codes()
        row.totp_enabled = True
        row.totp_last_step = step
        row.recovery_codes_hash = hashes
        s.commit()
    return {"enabled": True, "recovery_codes": codes}


@router.post("/totp/disable")
def totp_disable(body: TotpDisableBody, request: Request,
                 p: auth.ParentPrincipal = Depends(auth.parent)) -> dict:
    _need_secret()
    _throttle_ip(request, "totp_disable", 10)
    with session() as s:
        row = s.scalar(select(ParentRow).where(ParentRow.family_id == p.family_id))
        if row is None:
            raise HTTPException(404, "parent account not found")
        if not row.totp_enabled:
            raise HTTPException(400, "authenticator not enabled")
        stored_hash = row.password_hash
        parent_id = row.parent_id
    if not _verify(body.password, stored_hash):
        raise HTTPException(401, "wrong password")
    with session() as s:
        row = s.get(ParentRow, parent_id)
        assert row is not None
        matched, _, _, _ = _verify_totp_or_recovery(row, body.code)
        if not matched:
            raise HTTPException(401, "invalid authenticator code")
        row.totp_enabled = False
        row.totp_secret_enc = None
        row.totp_last_step = None
        row.recovery_codes_hash = None
        s.commit()
    return {"enabled": False}


@router.post("/password/change")
def password_change(body: PasswordChangeBody, request: Request,
                    p: auth.ParentPrincipal = Depends(auth.parent)) -> dict:
    _need_secret()
    _throttle_ip(request, "pw_change", 10)
    with session() as s:
        row = s.scalar(select(ParentRow).where(ParentRow.family_id == p.family_id))
        if row is None:
            raise HTTPException(404, "parent account not found")
        stored_hash = row.password_hash
        totp_enabled = bool(row.totp_enabled)
        parent_id = row.parent_id
    if not _verify(body.current_password, stored_hash):
        raise HTTPException(401, "wrong password")
    if totp_enabled:
        if not body.totp_code:
            raise HTTPException(401, "authenticator code required")
        with session() as s:
            r = s.get(ParentRow, parent_id)
            assert r is not None
            matched, rec_used, step, remaining = _verify_totp_or_recovery(r, body.totp_code)
            if not matched:
                raise HTTPException(401, "invalid authenticator code")
            if step is not None:
                r.totp_last_step = step
            if rec_used:
                r.recovery_codes_hash = remaining
            s.commit()
    new_hash = _hash(body.new_password)
    with session() as s:
        r = s.get(ParentRow, parent_id)
        assert r is not None
        r.password_hash = new_hash
        r.password_changed_at = now()
        s.commit()
    return {"ok": True}


@router.post("/password/forgot")
def password_forgot(body: PasswordForgotBody, request: Request) -> dict:
    _need_secret()
    _throttle_ip(request, "pw_forgot", 10)
    _check_rate(f"pw_forgot:{body.email}", 3)
    raw_token = ""
    with session() as s:
        row = s.scalar(select(ParentRow).where(ParentRow.email == body.email))
        if row is not None:
            s.execute(update(PasswordResetToken)
                      .where(PasswordResetToken.parent_id == row.parent_id, PasswordResetToken.used.is_(False))
                      .values(used=True))
            raw_token = secrets.token_urlsafe(32)
            tok_hash = hashlib.sha256(raw_token.encode()).hexdigest()
            s.add(PasswordResetToken(token_hash=tok_hash, parent_id=row.parent_id,
                                     expires_at=now() + timedelta(minutes=RESET_TOKEN_TTL_MIN)))
            s.commit()
            to_email = row.email
    if raw_token:
        base = get_settings().dashboard_url.rstrip("/")
        email_mod.send_password_reset(to_email, f"{base}/?reset_token={raw_token}")
    return {"ok": True, "email_configured": email_mod.is_configured()}


@router.post("/password/reset")
def password_reset(body: PasswordResetBody, request: Request) -> dict:
    _need_secret()
    _throttle_ip(request, "pw_reset", 10)
    tok_hash = hashlib.sha256(body.token.strip().encode()).hexdigest()
    with session() as s:
        tok = s.get(PasswordResetToken, tok_hash)
        t_now = now()
        exp = tok.expires_at if tok and tok.expires_at.tzinfo else (tok.expires_at.replace(tzinfo=t_now.tzinfo) if tok else None)
        if tok is None or tok.used or exp is None or exp <= t_now:
            raise HTTPException(400, "invalid or expired reset token")
    new_hash = _hash(body.new_password)
    with session() as s:
        tok = s.get(PasswordResetToken, tok_hash)
        t_now = now()
        exp = tok.expires_at if tok and tok.expires_at.tzinfo else (tok.expires_at.replace(tzinfo=t_now.tzinfo) if tok else None)
        if tok is None or tok.used or exp is None or exp <= t_now:
            raise HTTPException(400, "invalid or expired reset token")
        tok.used = True
        parent = s.get(ParentRow, tok.parent_id)
        if parent is not None:
            parent.password_hash = new_hash
            parent.password_changed_at = t_now
        s.commit()
    return {"ok": True}


@router.post("/password/reset-totp")
def password_reset_totp(body: PasswordResetTotpBody, request: Request) -> dict:
    _need_secret()
    _throttle_ip(request, "pw_reset_totp", 10)
    _check_rate(f"pw_reset_totp:{body.email}", MAX_ATTEMPTS_PER_MIN)
    with session() as s:
        row = s.scalar(select(ParentRow).where(ParentRow.email == body.email))
        if row is None or not row.totp_enabled or not row.totp_secret_enc:
            raise HTTPException(401, "invalid email or code")
        matched, rec_used, step, remaining = _verify_totp_or_recovery(row, body.code)
        if not matched:
            raise HTTPException(401, "invalid email or code")
        parent_id = row.parent_id
        if step is not None:
            row.totp_last_step = step
        if rec_used:
            row.recovery_codes_hash = remaining
        s.commit()
    new_hash = _hash(body.new_password)
    with session() as s:
        r = s.get(ParentRow, parent_id)
        assert r is not None
        r.password_hash = new_hash
        r.password_changed_at = now()
        s.commit()
    return {"ok": True}
