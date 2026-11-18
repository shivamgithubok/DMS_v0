"""Register a Jetson before it may publish. A clone of the repo is not a fleet member."""

from __future__ import annotations

import hashlib
import hmac
import logging
import secrets
import time
import uuid

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from . import auth
from .config import settings
from .models import Device, Ride

log = logging.getLogger("vms.devices")


def key_hash(raw: str) -> str:
    return hashlib.sha256((raw or "").encode()).hexdigest()


def hashes_match(raw: str, stored: str) -> bool:
    if not stored:
        return False
    return hmac.compare_digest(key_hash(raw), stored)


def get_device(db: Session, device_id: str) -> Device | None:
    ident = str(device_id or "").strip()
    if not ident:
        return None
    return db.get(Device, ident)


def ride_for_registered_device(db: Session, device_id: str) -> Ride | None:
    """The ride this device is bound to. Unknown ids are not ride-1842."""
    ident = str(device_id or "").strip()
    if not ident:
        return None
    device = get_device(db, ident)
    if device is not None:
        ride = db.get(Ride, device.ride_id)
        if ride is not None:
            return ride
    rows = db.scalars(select(Ride).where(Ride.device_id == ident)).all()
    if not rows:
        return None
    active = [row for row in rows if (row.status or "active") == "active"]
    pool = active or list(rows)
    pool.sort(key=lambda row: int(row.started_at or 0), reverse=True)
    return pool[0]


def touch_device(db: Session, device_id: str) -> None:
    row = get_device(db, device_id)
    if row is None:
        return
    row.last_seen_at = int(time.time() * 1000)
    row.status = "active"


def verify_key(db: Session | None, device_id: str, key: str) -> None:
    """Per-device hash when registered; otherwise the process-wide media key (desk tests)."""
    if db is not None:
        device = get_device(db, device_id)
        if device is not None and device.media_key_hash:
            if settings.require_device_key and (not key or key == auth.DEV_MEDIA_KEY):
                raise HTTPException(403, "bad device key")
            if not hashes_match(key, device.media_key_hash):
                raise HTTPException(403, "bad device key")
            return
    auth.check_device_key(key)


def _operator_ok(key: str) -> bool:
    expected = (settings.guardian_api_key or settings.media_device_key or "").strip()
    if settings.require_device_key or settings.auth_required:
        if not settings.guardian_api_key and not (settings.media_device_key and settings.media_device_key != auth.DEV_MEDIA_KEY):
            raise HTTPException(403, "provision is not configured")
        if settings.guardian_api_key:
            return hmac.compare_digest(key, settings.guardian_api_key)
        return hmac.compare_digest(key, settings.media_device_key)
    if not expected:
        return True
    return hmac.compare_digest(key, expected)


def provision(db: Session, *, operator_key: str, device_id: str = "", name: str = "") -> tuple[Device, Ride, str]:
    if not _operator_ok(operator_key):
        raise HTTPException(403, "bad operator key")
    ident = str(device_id or "").strip() or f"orin-{uuid.uuid4().hex[:10]}"
    if get_device(db, ident) is not None:
        raise HTTPException(409, "device already registered")
    if db.scalars(select(Ride).where(Ride.device_id == ident)).first() is not None:
        raise HTTPException(409, "device already registered")
    ride_id = f"ride-{uuid.uuid4().hex[:10]}"
    while db.get(Ride, ride_id) is not None:
        ride_id = f"ride-{uuid.uuid4().hex[:10]}"
    media_key = secrets.token_urlsafe(32)
    ride = Ride(
        id=ride_id,
        device_id=ident,
        share_link=f"vms://trip/{ride_id}",
        status="active",
        started_at=int(time.time() * 1000),
        analysis_json="{}",
        cabin_json="[]",
    )
    device = Device(
        id=ident,
        ride_id=ride_id,
        name=(name or ident).strip(),
        media_key_hash=key_hash(media_key),
        status="active",
        last_seen_at=0,
    )
    db.add(ride)
    db.add(device)
    db.flush()
    log.info("registered device %s ride %s", ident, ride_id)
    return device, ride, media_key


def ensure_seed_device(db: Session) -> None:
    """The bench car stays orin-nano-01 / ride-1842 so local demo and tests keep working."""
    device_id = settings.default_device_id
    ride_id = settings.default_ride_id
    with db.no_autoflush:
        ride = db.get(Ride, ride_id)
        if ride is None:
            return
        if not ride.device_id:
            ride.device_id = device_id
        row = db.get(Device, device_id)
    if row is None:
        hashed = ""
        if settings.media_device_key and not (
            settings.require_device_key and settings.media_device_key == auth.DEV_MEDIA_KEY
        ):
            hashed = key_hash(settings.media_device_key)
        db.add(
            Device(
                id=device_id,
                ride_id=ride.id,
                name="Bench",
                media_key_hash=hashed,
                status="active",
            )
        )
        return
    if not row.ride_id:
        row.ride_id = ride.id
    if not row.media_key_hash and settings.media_device_key and not (
        settings.require_device_key and settings.media_device_key == auth.DEV_MEDIA_KEY
    ):
        row.media_key_hash = key_hash(settings.media_device_key)


def public_binding(device: Device, ride: Ride | None) -> dict:
    return {
        "deviceId": device.id,
        "rideId": device.ride_id,
        "name": device.name,
        "status": device.status,
        "shareLink": ride.share_link if ride is not None else f"vms://trip/{device.ride_id}",
    }
