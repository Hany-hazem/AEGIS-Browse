"""Parent accounts: register + login (brief section 5). Returns the HS256 parent JWT that auth.parent() checks.

Passwords are hashed with scrypt (Python standard library, no extra dependency) and are never logged."""
from __future__ import annotations

import base64
import hashlib
import hmac
import re
import secrets
import time
from collections import defaultdict, deque
from datetime import datetime

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import ForeignKey, String, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Mapped, mapped_column

from aegis.api import auth, parent_auth
from aegis.settings import get_settings
from aegis.store.db import Base, Family, new_id, now, session

router = APIRouter(prefix="/v1/auth", tags=["parent-auth"])

_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
_N, _R, _P = 2**14, 8, 1
MAX_ATTEMPTS_PER_MIN = 5


class ParentRow(Base):
    """One parent account = one family (brief section 5). Registered on import, created by create_all."""
    __tablename__ = "parents"
    parent_id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    email: Mapped[str] = mapped_column(String(254), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(200))
    family_id: Mapped[str] = mapped_column(ForeignKey("families.family_id"))
    display_name: Mapped[str] = mapped_column(String(100), default="Family")
    created_at: Mapped[datetime] = mapped_column(default=now)


# ---------------------------------------------------------------- password hashing

def _b64(raw: bytes) -> str:
    return base64.b64encode(raw).decode()


def _hash(password: str) -> str:
    salt = secrets.token_bytes(16)
    dk = hashlib.scrypt(password.encode(), salt=salt, n=_N, r=_R, p=_P, dklen=32)
    return f"scrypt${_N}${_R}${_P}${_b64(salt)}${_b64(dk)}"


def _verify(password: str, stored: str) -> bool:
    try:
        _, n, r, p, salt, want = stored.split("$")
        dk = hashlib.scrypt(password.encode(), salt=base64.b64decode(salt), n=int(n), r=int(r), p=int(p), dklen=32)
        return hmac.compare_digest(dk, base64.b64decode(want))
    except (ValueError, TypeError):
        return False


_DUMMY_HASH = _hash("not-a-real-password")  # so an unknown email costs the same time as a wrong password


# ---------------------------------------------------------------- login throttle (5 tries / minute / email)

_attempts: dict[str, deque] = defaultdict(deque)


def _throttle(email: str) -> None:
    t = time.monotonic()
    q = _attempts[email]
    while q and t - q[0] > 60:
        q.popleft()
    if len(q) >= MAX_ATTEMPTS_PER_MIN:
        raise HTTPException(429, "too many attempts, try again in a minute")
    q.append(t)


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


class LoginBody(_Req):
    email: str = Field(max_length=254)
    password: str = Field(min_length=1, max_length=128)


def _need_secret() -> None:
    if not get_settings().parent_jwt_secret:
        raise HTTPException(503, "parent auth not configured")


# ---------------------------------------------------------------- endpoints (sync: scrypt runs in the threadpool)

@router.post("/register")
def register(body: RegisterBody) -> dict:
    _need_secret()
    with session() as s:
        if s.scalar(select(ParentRow).where(ParentRow.email == body.email)) is not None:
            raise HTTPException(409, "email already registered")
        family = Family(display_name=body.display_name)
        s.add(family)
        s.flush()
        s.add(ParentRow(email=body.email, password_hash=_hash(body.password), family_id=family.family_id,
                        display_name=body.display_name))
        try:
            s.commit()
        except IntegrityError:
            s.rollback()
            raise HTTPException(409, "email already registered") from None
        return {"token": auth.mint_parent_jwt(family.family_id), "display_name": body.display_name}


@router.post("/login")
def login(body: LoginBody) -> dict:
    _need_secret()
    _throttle(body.email)
    with session() as s:
        row = s.scalar(select(ParentRow).where(ParentRow.email == body.email))
        ok = _verify(body.password, row.password_hash if row else _DUMMY_HASH)
        if row is None or not ok:
            raise HTTPException(401, "wrong email or password")
        return {"token": auth.mint_parent_jwt(row.family_id), "display_name": row.display_name}