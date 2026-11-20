"""Guardian session for the phone API.

The vehicle keeps using the device key. The phone uses a bearer token minted
by POST /v1/session. When GUARDIAN_AUTH_REQUIRED is off, phone routes stay
open so the current local demo keeps working. The JWT subject is a person id.
"""

from __future__ import annotations

import hashlib
import hmac
import secrets
import time

import jwt
from fastapi import HTTPException, Request

from .config import settings

DEV_MEDIA_KEY = "dev-media-key"
_ISSUER = "vms-guardian"
_OTP_TTL_S = 300
_OTPS: dict[str, tuple[str, float]] = {}


def session_configured() -> bool:
    return bool(settings.guardian_api_key and settings.session_secret)


def issue_session(guardian_id: str) -> tuple[str, int]:
    now = int(time.time())
    exp = now + int(settings.session_ttl_s)
    token = jwt.encode(
        {"iss": _ISSUER, "sub": guardian_id, "iat": now, "exp": exp},
        settings.session_secret,
        algorithm="HS256",
    )
    if isinstance(token, bytes):
        token = token.decode()
    return token, exp * 1000


def guardian_id_from_token(token: str) -> str:
    payload = jwt.decode(token, settings.session_secret, algorithms=["HS256"], issuer=_ISSUER)
    guardian_id = str(payload.get("sub") or "").strip()
    if not guardian_id:
        raise jwt.InvalidTokenError("missing subject")
    return guardian_id


def bearer_token(header: str | None) -> str:
    if not header:
        return ""
    scheme, _, value = header.partition(" ")
    if scheme.lower() != "bearer" or not value.strip():
        return ""
    return value.strip()


def check_phone_session(header: str | None) -> str | None:
    """Return the person id, or None when auth is off. Raise 401 when it is on."""
    if not settings.auth_required:
        return peek_person_id(header)
    token = bearer_token(header)
    if not token or not settings.session_secret:
        raise HTTPException(401, "sign in required")
    try:
        return guardian_id_from_token(token)
    except jwt.PyJWTError as exc:
        raise HTTPException(401, "sign in required") from exc


def peek_person_id(header: str | None) -> str | None:
    token = bearer_token(header)
    if not token or not settings.session_secret:
        return None
    try:
        return guardian_id_from_token(token)
    except jwt.PyJWTError:
        return None


def actor_id(request: Request) -> str | None:
    return getattr(request.state, "person_id", None)


def require_self(request: Request, person_id: str) -> None:
    if not settings.auth_required:
        return
    actor = actor_id(request)
    if not actor or actor != str(person_id or ""):
        raise HTTPException(403, "not your account")


def digits(phone: str) -> str:
    return "".join(ch for ch in str(phone or "") if ch.isdigit())


def issue_otp(phone: str) -> tuple[str, int]:
    key = digits(phone)
    if len(key) < 8:
        raise HTTPException(400, "phone is required")
    code = f"{secrets.randbelow(1_000_000):06d}"
    _OTPS[key] = (hashlib.sha256(code.encode()).hexdigest(), time.time() + _OTP_TTL_S)
    return code, int(time.time() + _OTP_TTL_S) * 1000


def check_otp(phone: str, code: str) -> None:
    key = digits(phone)
    row = _OTPS.get(key)
    if row is None or time.time() > row[1]:
        raise HTTPException(401, "code expired")
    digest = hashlib.sha256(str(code or "").encode()).hexdigest()
    if not hmac.compare_digest(digest, row[0]):
        raise HTTPException(401, "bad code")
    _OTPS.pop(key, None)


def echo_otp() -> bool:
    """Return the OTP in JSON until MSG91 is configured. App uses this as the placeholder."""
    from . import msg91

    return (not msg91.configured()) or settings.seed_demo or not settings.auth_required


def check_device_key(key: str) -> None:
    expected = settings.media_device_key or ""
    if settings.require_device_key and (not expected or expected == DEV_MEDIA_KEY or key == DEV_MEDIA_KEY):
        raise HTTPException(403, "bad device key")
    if not expected or key != expected:
        raise HTTPException(403, "bad device key")
