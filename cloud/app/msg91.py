"""Send login OTPs through MSG91.

The phone never sees the code in production. This module only talks to MSG91
from the guardian API after ``auth.issue_otp`` has stored the hash.
"""

from __future__ import annotations

import json
import logging
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from .config import settings

log = logging.getLogger("vms.msg91")

OTP_URL = "https://control.msg91.com/api/v5/otp"


class SmsError(Exception):
    def __init__(self, status: int, detail: str) -> None:
        super().__init__(detail)
        self.status = status
        self.detail = detail


def configured() -> bool:
    return bool(settings.msg91_authkey and settings.msg91_template_id)


def mobile_for_sms(phone: str) -> str:
    """MSG91 wants country code + national number, no plus sign."""
    digits = "".join(ch for ch in str(phone or "") if ch.isdigit())
    cc = "".join(ch for ch in str(settings.msg91_country or "91") if ch.isdigit()) or "91"
    if digits.startswith(cc) and len(digits) > 10:
        return digits
    if len(digits) == 10:
        return cc + digits
    return digits


def send_otp(phone: str, code: str) -> None:
    if not configured():
        raise SmsError(503, "SMS is not configured")
    mobile = mobile_for_sms(phone)
    if len(mobile) < 10:
        raise SmsError(400, "phone is required")
    query = urlencode(
        {
            "template_id": settings.msg91_template_id,
            "mobile": mobile,
            "otp": code,
            "otp_expiry": str(int(settings.msg91_otp_expiry_min or 5)),
        }
    )
    request = Request(
        f"{OTP_URL}?{query}",
        data=b"{}",
        method="POST",
        headers={
            "authkey": settings.msg91_authkey,
            "accept": "application/json",
            "content-type": "application/json",
        },
    )
    try:
        with urlopen(request, timeout=8) as resp:
            raw = resp.read().decode() or "{}"
    except HTTPError as exc:
        log.warning("MSG91 HTTP %s", exc.code)
        raise SmsError(502, "SMS send failed") from exc
    except (URLError, TimeoutError, OSError) as exc:
        log.warning("MSG91 unreachable")
        raise SmsError(502, "SMS send failed") from exc
    try:
        body = json.loads(raw)
    except json.JSONDecodeError:
        body = {}
    kind = str(body.get("type") or "").lower()
    if kind and kind != "success":
        log.warning("MSG91 rejected send")
        raise SmsError(502, "SMS send failed")
    log.info("MSG91 OTP sent")
