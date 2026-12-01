"""A passenger names her guardians by phone number. The link turns on when that number signs in as a guardian."""

from __future__ import annotations

import time
import uuid

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from . import people
from .models import GuardianLink, Person


def _now() -> int:
    return int(time.time() * 1000)


def get_link(db: Session, link_id: str) -> GuardianLink | None:
    ident = str(link_id or "").strip()
    if not ident:
        return None
    return db.scalars(select(GuardianLink).where(GuardianLink.id == ident)).first()


def for_passenger(db: Session, passenger_id: str) -> list[GuardianLink]:
    return db.scalars(
        select(GuardianLink).where(GuardianLink.passenger_id == passenger_id).order_by(GuardianLink.created_at)
    ).all()


def for_guardian(db: Session, guardian_id: str) -> list[GuardianLink]:
    return db.scalars(
        select(GuardianLink).where(GuardianLink.guardian_id == guardian_id, GuardianLink.status == "linked")
    ).all()


def linked_guardians(db: Session, passenger_ids: list[str]) -> list[GuardianLink]:
    if not passenger_ids:
        return []
    return db.scalars(
        select(GuardianLink).where(
            GuardianLink.passenger_id.in_(passenger_ids), GuardianLink.status == "linked"
        )
    ).all()


def add(
    db: Session,
    passenger: Person,
    phone_raw: str,
    *,
    name: str = "",
    relationship: str = "",
    notify: bool | None = None,
    watch: bool | None = None,
    talk: bool | None = None,
) -> GuardianLink:
    phone = people.normalize_phone(phone_raw)
    if phone == passenger.phone:
        raise HTTPException(400, "you cannot add your own number")
    guardian = people.find_by_phone(db, phone)
    if guardian is not None and guardian.role == people.PASSENGER:
        raise HTTPException(409, "this number is registered as a passenger")
    row = db.scalars(
        select(GuardianLink).where(
            GuardianLink.passenger_id == passenger.id, GuardianLink.guardian_phone == phone
        )
    ).first()
    if row is None:
        row = GuardianLink(
            id=f"link-{uuid.uuid4().hex[:10]}",
            passenger_id=passenger.id,
            guardian_phone=phone,
            status="pending",
            created_at=_now(),
        )
        db.add(row)
    if name.strip():
        row.name = name.strip()
    if relationship.strip():
        row.relationship = relationship.strip()
    update(row, notify=notify, watch=watch, talk=talk)
    if guardian is not None and guardian.role == people.GUARDIAN:
        _link(row, guardian)
    db.flush()
    return row


def update(row: GuardianLink, *, notify: bool | None = None, watch: bool | None = None, talk: bool | None = None) -> None:
    if notify is not None:
        row.can_notify = bool(notify)
    if watch is not None:
        row.can_watch = bool(watch)
    if talk is not None:
        row.can_talk = bool(talk)


def _link(row: GuardianLink, guardian: Person) -> None:
    row.guardian_id = guardian.id
    if row.status != "linked":
        row.status = "linked"
        row.linked_at = _now()


def attach_guardian(db: Session, guardian: Person) -> int:
    """Called after a guardian proves the phone with OTP. Turns on every link that named this number."""
    if guardian.role != people.GUARDIAN or not guardian.phone:
        return 0
    rows = db.scalars(
        select(GuardianLink).where(GuardianLink.guardian_phone == guardian.phone, GuardianLink.status == "pending")
    ).all()
    for row in rows:
        _link(row, guardian)
    return len(rows)


def public_for_passenger(db: Session, row: GuardianLink) -> dict:
    guardian = people.get_person(db, row.guardian_id) if row.guardian_id else None
    return {
        "id": row.id,
        "status": row.status,
        "phone": row.guardian_phone,
        "name": (guardian.name if guardian is not None and guardian.name else row.name) or "",
        "relationship": row.relationship or "",
        "guardianId": row.guardian_id or None,
        "notify": bool(row.can_notify),
        "watch": bool(row.can_watch),
        "talk": bool(row.can_talk),
        "createdAt": row.created_at,
        "linkedAt": row.linked_at,
    }


def public_for_guardian(db: Session, row: GuardianLink) -> dict:
    passenger = people.get_person(db, row.passenger_id)
    return {
        "id": row.id,
        "passengerId": row.passenger_id,
        "name": passenger.name if passenger is not None else "",
        "phone": passenger.phone if passenger is not None else "",
        "relationship": row.relationship or "",
        "notify": bool(row.can_notify),
        "watch": bool(row.can_watch),
        "talk": bool(row.can_talk),
        "linkedAt": row.linked_at,
    }
