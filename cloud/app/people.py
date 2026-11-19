"""People and ride membership. Guardian rows stay as a mirror so the phone JSON does not change."""

from __future__ import annotations

import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import Guardian, Person, RideMember


def get_person(db: Session, person_id: str) -> Person | None:
    ident = str(person_id or "").strip()
    if not ident:
        return None
    return db.get(Person, ident)


def member_on_ride(db: Session, ride_id: str, person_id: str) -> RideMember | None:
    return db.scalars(
        select(RideMember).where(RideMember.ride_id == ride_id, RideMember.person_id == person_id)
    ).first()


def ensure_person(db: Session, person_id: str, name: str = "", phone: str = "", push_token: str = "") -> Person:
    row = get_person(db, person_id)
    if row is None:
        row = Person(id=person_id, name=name or "", phone=phone or "", push_token=push_token or "")
        db.add(row)
        db.flush()
        return row
    if name and not row.name:
        row.name = name
    if phone and not row.phone:
        row.phone = phone
    if push_token:
        row.push_token = push_token
    return row


def mirror_guardian(db: Session, row: Guardian) -> RideMember:
    """Copy a legacy guardian row onto people + ride_members. Same id so the phone stays stable."""
    person = ensure_person(db, row.id, row.name or "", row.phone or "", row.push_token or "")
    person.name = row.name or person.name
    person.phone = row.phone or person.phone
    if row.push_token:
        person.push_token = row.push_token
    member = member_on_ride(db, row.ride_id, row.id)
    if member is None:
        member = RideMember(ride_id=row.ride_id, person_id=row.id, role="guardian")
        db.add(member)
        db.flush()
    member.relationship = row.relationship or member.relationship
    member.sharing = bool(row.sharing)
    member.can_notify = bool(row.can_notify)
    member.can_watch = bool(row.can_watch)
    member.can_talk = bool(row.can_talk)
    member.last_notified_at = row.last_notified_at
    return member


def mirror_member(db: Session, member: RideMember, person: Person) -> Guardian:
    """Keep guardians in sync for push, media, and tests that still read that table."""
    row = db.get(Guardian, person.id)
    if row is None:
        row = Guardian(id=person.id, ride_id=member.ride_id, name=person.name or "")
        db.add(row)
        db.flush()
    row.ride_id = member.ride_id
    row.name = person.name or row.name
    row.relationship = member.relationship
    row.phone = person.phone or ""
    row.sharing = bool(member.sharing)
    row.can_notify = bool(member.can_notify)
    row.can_watch = bool(member.can_watch)
    row.can_talk = bool(member.can_talk)
    row.last_notified_at = member.last_notified_at
    if person.push_token:
        row.push_token = person.push_token
    return row


def backfill_ride(db: Session, ride_id: str) -> None:
    with db.no_autoflush:
        for row in db.scalars(select(Guardian).where(Guardian.ride_id == ride_id)).all():
            mirror_guardian(db, row)


def backfill_all(db: Session) -> None:
    with db.no_autoflush:
        for row in db.scalars(select(Guardian)).all():
            mirror_guardian(db, row)


def add_member(
    db: Session,
    ride_id: str,
    *,
    name: str,
    relationship: str = "",
    phone: str = "",
    sharing: bool = True,
    person_id: str = "",
) -> tuple[Person, RideMember, Guardian]:
    ident = str(person_id or "").strip() or f"g-{uuid.uuid4().hex[:8]}"
    person = ensure_person(db, ident, name.strip(), phone.strip())
    person.name = name.strip() or person.name
    person.phone = phone.strip() or person.phone
    member = member_on_ride(db, ride_id, person.id)
    if member is None:
        member = RideMember(ride_id=ride_id, person_id=person.id, role="guardian")
        db.add(member)
        db.flush()
    member.relationship = relationship.strip()
    member.sharing = bool(sharing)
    member.can_notify = bool(sharing)
    member.can_watch = False
    member.can_talk = False
    guardian = mirror_member(db, member, person)
    return person, member, guardian


def guardian_public(person: Person, member: RideMember) -> dict:
    return {
        "id": person.id,
        "personId": person.id,
        "name": person.name,
        "relationship": member.relationship,
        "phone": person.phone,
        "sharing": bool(member.sharing),
        "notify": bool(member.can_notify),
        "watch": bool(member.can_watch),
        "talk": bool(member.can_talk),
        "lastNotifiedAt": member.last_notified_at,
        "role": member.role or "guardian",
    }


def list_public(db: Session, ride_id: str) -> list[dict]:
    backfill_ride(db, ride_id)
    members = db.scalars(select(RideMember).where(RideMember.ride_id == ride_id)).all()
    if members:
        out = []
        for member in members:
            person = get_person(db, member.person_id)
            if person is None:
                continue
            out.append(guardian_public(person, member))
        return out
    rows = db.scalars(select(Guardian).where(Guardian.ride_id == ride_id)).all()
    return [
        {
            "id": g.id,
            "personId": g.id,
            "name": g.name,
            "relationship": g.relationship,
            "phone": g.phone,
            "sharing": g.sharing,
            "notify": bool(g.can_notify),
            "watch": bool(g.can_watch),
            "talk": bool(g.can_talk),
            "lastNotifiedAt": g.last_notified_at,
            "role": "guardian",
        }
        for g in rows
    ]


def find_by_phone(db: Session, phone: str) -> Person | None:
    want = "".join(ch for ch in str(phone or "") if ch.isdigit())
    if len(want) < 8:
        return None
    for row in db.scalars(select(Person)).all():
        have = "".join(ch for ch in str(row.phone or "") if ch.isdigit())
        if have and (have == want or have.endswith(want[-10:]) or want.endswith(have[-10:])):
            return row
    for row in db.scalars(select(Guardian)).all():
        have = "".join(ch for ch in str(row.phone or "") if ch.isdigit())
        if have and (have == want or have.endswith(want[-10:]) or want.endswith(have[-10:])):
            return ensure_person(db, row.id, row.name or "", row.phone or "", row.push_token or "")
    return None


def memberships_public(db: Session, person_id: str) -> list[dict]:
    backfill_all(db)
    rows = db.scalars(select(RideMember).where(RideMember.person_id == person_id)).all()
    return [
        {
            "id": row.ride_id,
            "role": row.role or "guardian",
            "sharing": bool(row.sharing),
            "notify": bool(row.can_notify),
            "watch": bool(row.can_watch),
            "talk": bool(row.can_talk),
        }
        for row in rows
    ]


def me_public(db: Session, person: Person) -> dict:
    from .config import settings

    rides = memberships_public(db, person.id)
    return {
        "personId": person.id,
        "guardianId": person.id,
        "name": person.name,
        "phone": person.phone,
        "rides": rides,
        "defaultRideId": next((item["id"] for item in rides), ""),
        "authRequired": bool(settings.auth_required),
    }


def get_on_ride(db: Session, ride_id: str, guardian_id: str) -> tuple[Person, RideMember, Guardian] | None:
    backfill_ride(db, ride_id)
    person = get_person(db, guardian_id)
    member = member_on_ride(db, ride_id, guardian_id)
    row = db.get(Guardian, guardian_id)
    if row is not None and row.ride_id == ride_id and (person is None or member is None):
        member = mirror_guardian(db, row)
        person = get_person(db, row.id)
    if person is None or member is None or member.ride_id != ride_id:
        return None
    guardian = row if row is not None and row.ride_id == ride_id else mirror_member(db, member, person)
    return person, member, guardian
