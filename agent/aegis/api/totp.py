"""RFC 6238 TOTP (HMAC-SHA1, 30s step, 6 digits) and one-time recovery codes."""
from __future__ import annotations

import base64
import hashlib
import hmac
import re
import secrets
import struct
import time
import urllib.parse

from cryptography.fernet import Fernet

from aegis.settings import get_settings

_CROCKFORD = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"


def generate_secret() -> str:
    """20 random bytes as an unpadded Base32 string."""
    return base64.b32encode(secrets.token_bytes(20)).decode("ascii").rstrip("=")


def totp_at(secret_b32: str, step: int, digits: int = 6) -> str:
    cleaned = re.sub(r"[\s=]+", "", secret_b32).upper()
    padded = cleaned + "=" * (-len(cleaned) % 8)
    key = base64.b32decode(padded, casefold=True)
    msg = struct.pack(">Q", step)
    digest = hmac.new(key, msg, hashlib.sha1).digest()
    off = digest[-1] & 0x0F
    code_int = (struct.unpack(">I", digest[off:off + 4])[0] & 0x7FFFFFFF) % (10 ** digits)
    return f"{code_int:0{digits}d}"


def verify_totp(secret_b32: str, code: str, *, now_ts: float | None = None, window: int = 1,
                last_step: int | None = None) -> int | None:
    """Verify a 6-digit TOTP code with +-window step tolerance and replay rejection."""
    cleaned = re.sub(r"[\s-]+", "", code or "")
    if len(cleaned) != 6 or not cleaned.isdigit():
        return None
    ts = time.time() if now_ts is None else now_ts
    cur = int(ts // 30)
    for step in range(cur - window, cur + window + 1):
        if last_step is not None and step <= last_step:
            continue
        if hmac.compare_digest(totp_at(secret_b32, step), cleaned):
            return step
    return None


def provisioning_uri(secret_b32: str, email: str, issuer: str = "AEGIS-Browse") -> str:
    label = urllib.parse.quote(f"{issuer}:{email}")
    params = urllib.parse.urlencode({
        "secret": secret_b32,
        "issuer": issuer,
        "algorithm": "SHA1",
        "digits": "6",
        "period": "30",
    })
    return f"otpauth://totp/{label}?{params}"


def generate_recovery_codes(count: int = 8) -> tuple[list[str], list[str]]:
    """Return (plaintext XXXX-XXXX codes, sha256 hex digests)."""
    codes: list[str] = []
    hashes: list[str] = []
    for _ in range(count):
        raw = "".join(secrets.choice(_CROCKFORD) for _ in range(8))
        codes.append(f"{raw[:4]}-{raw[4:]}")
        hashes.append(hashlib.sha256(raw.encode("ascii")).hexdigest())
    return codes, hashes


def consume_recovery_code(code: str, hashes: list[str] | None) -> tuple[bool, list[str]]:
    """Verify and consume one recovery code; returns (matched, remaining_hashes)."""
    stored = list(hashes or [])
    norm = re.sub(r"[\s-]+", "", code or "").upper()
    if len(norm) != 8 or not stored:
        return False, stored
    target = hashlib.sha256(norm.encode("ascii")).hexdigest()
    matched_idx: int | None = None
    for idx, h in enumerate(stored):
        if hmac.compare_digest(str(h), target) and matched_idx is None:
            matched_idx = idx
    if matched_idx is None:
        return False, stored
    remaining = [h for i, h in enumerate(stored) if i != matched_idx]
    return True, remaining


def _fernet() -> Fernet:
    secret = get_settings().parent_jwt_secret
    if not secret:
        raise RuntimeError("parent_jwt_secret not configured")
    digest = hashlib.sha256(f"aegis-totp:{secret}".encode("utf-8")).digest()
    return Fernet(base64.urlsafe_b64encode(digest))


def encrypt_secret(secret_b32: str) -> bytes:
    return _fernet().encrypt(secret_b32.encode("ascii"))


def decrypt_secret(blob: bytes) -> str:
    return _fernet().decrypt(blob).decode("ascii")
