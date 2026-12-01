"""Phone sessions. OTP on the phone number is the only login.

The vehicle keeps using the device key. The phone uses a bearer token minted
by POST /v1/session after the OTP is checked. The JWT subject is a person id.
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
_OTPS: dict[str, tuple[str, float, str, str]] = {}


def issue_session(person_id: str) -> tuple[str, int]:
    now = int(time.time())
    exp = now + int(settings.session_ttl_s)
    token = jwt.encode(
        {"iss": _ISSUER, "sub": person_id, "iat": now, "exp": exp},
        settings.session_secret,
        algorithm="HS256",
    )
    if isinstance(token, bytes):
        token = token.decode()
    return token, exp * 1000


def person_id_from_token(token: str) -> str:
    payload = jwt.decode(token, settings.session_secret, algorithms=["HS256"], issuer=_ISSUER)
    person_id = str(payload.get("sub") or "").strip()
    if not person_id:
        raise jwt.InvalidTokenError("missing subject")
    return person_id


def bearer_token(header: str | None) -> str:
    if not header:
        return ""
    scheme, _, value = header.partition(" ")
    if scheme.lower() != "bearer" or not value.strip():
        return ""
    return value.strip()


def check_phone_session(header: str | None) -> str:
    """Return the person id. Raise 401 without a valid token."""
    token = bearer_token(header)
    if not token:
        raise HTTPException(401, "sign in required")
    try:
        return person_id_from_token(token)
    except jwt.PyJWTError as exc:
        raise HTTPException(401, "sign in required") from exc


def actor_id(request: Request) -> str | None:
    return getattr(request.state, "person_id", None)


def require_self(request: Request, person_id: str) -> None:
    actor = actor_id(request)
    if not actor or actor != str(person_id or ""):
        raise HTTPException(403, "not your account")


def issue_otp(phone: str, role: str = "", name: str = "") -> tuple[str, int]:
    """``phone`` is normalized. Role and name wait here until the code is proven."""
    code = f"{secrets.randbelow(1_000_000):06d}"
    expires = time.time() + _OTP_TTL_S
    _OTPS[phone] = (hashlib.sha256(code.encode()).hexdigest(), expires, role, name)
    return code, int(expires) * 1000


def check_otp(phone: str, code: str) -> tuple[str, str]:
    """Return the (role, name) sent with the OTP request."""
    row = _OTPS.get(phone)
    if row is None or time.time() > row[1]:
        raise HTTPException(401, "code expired")
    digest = hashlib.sha256(str(code or "").encode()).hexdigest()
    if not hmac.compare_digest(digest, row[0]):
        raise HTTPException(401, "bad code")
    _OTPS.pop(phone, None)
    return row[2], row[3]


def echo_otp() -> bool:
    """Return the OTP in JSON only while MSG91 is not configured (desk testing)."""
    from . import msg91

    return not msg91.configured()


def check_device_key(key: str) -> None:
    expected = settings.media_device_key or ""
    if settings.require_device_key and (not expected or expected == DEV_MEDIA_KEY or key == DEV_MEDIA_KEY):
        raise HTTPException(403, "bad device key")
    if not expected or key != expected:
        raise HTTPException(403, "bad device key")
