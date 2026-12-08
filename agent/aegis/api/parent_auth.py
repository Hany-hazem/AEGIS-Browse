"""Parent accounts: register + login (brief section 5). Returns the HS256 parent JWT that auth.parent() checks.

Passwords are hashed with scrypt (Python standard library, no extra dependency) and are never logged."""
from __future__ import annotations

import base64
import hashlib
import hmac
import re
import secrets
import threading
import time
from collections import deque

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from aegis.api import auth
from aegis.settings import get_settings
from aegis.store.db import Family, ParentRow, session

router = APIRouter(prefix="/v1/auth", tags=["parent-auth"])

_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
_N, _R, _P = 2**14, 8, 1
_SCRYPT_SEM = threading.Semaphore(4)  # bounds concurrent 16 MiB scrypt calls on Render's 512 MB tier
MAX_ATTEMPTS_PER_MIN = 5
REGISTER_PER_MIN_PER_IP = 10
LOGIN_PER_MIN_PER_IP = 20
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
    def _email(cls, v: str) -> str:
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


def _need_secret() -> None:
    if not get_settings().parent_jwt_secret:
        raise HTTPException(503, "parent auth not configured")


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
    ok = _verify(body.password, stored_hash)
    if row is None or not ok:
        raise HTTPException(401, "wrong email or password")
    return {"token": auth.mint_parent_jwt(family_id), "display_name": display_name}
