"""Priya watches Meera. Ride members stay for the family car."""

from __future__ import annotations

import uuid
from types import SimpleNamespace

from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import Person, Ride, RideMember, Trip, Watcher
from . import people
from .store import trip_public


def get_link(db: Session, link_id: str) -> Watcher | None:
    ident = str(link_id or "").strip()
    if not ident:
        return None
    return db.scalars(select(Watcher).where(Watcher.id == ident)).first()


def link_between(db: Session, watcher_id: str, subject_id: str) -> Watcher | None:
    return db.scalars(
        select(Watcher).where(Watcher.watcher_id == watcher_id, Watcher.subject_id == subject_id)
    ).first()


def accepted_watchers(db: Session, subject_id: str) -> list[Watcher]:
    return db.scalars(
        select(Watcher).where(Watcher.subject_id == subject_id, Watcher.status == "accepted")
    ).all()


def watching(db: Session, watcher_id: str, *, accepted_only: bool = True) -> list[Watcher]:
    query = select(Watcher).where(Watcher.watcher_id == watcher_id)
    if accepted_only:
        query = query.where(Watcher.status == "accepted")
    return db.scalars(query).all()


def watched_by(db: Session, subject_id: str, *, accepted_only: bool = False) -> list[Watcher]:
    query = select(Watcher).where(Watcher.subject_id == subject_id)
    if accepted_only:
        query = query.where(Watcher.status == "accepted")
    return db.scalars(query).all()


def passenger_on_ride(db: Session, ride: Ride | None) -> Person | None:
    if ride is None:
        return None
    ident = str(getattr(ride, "passenger_id", "") or "").strip()
    if ident:
        person = people.get_person(db, ident)
        if person is not None:
            return person
    label = str(ride.passenger or "").strip()
    if not label:
        return None
    by_id = people.get_person(db, label)
    if by_id is not None:
        return by_id
    rows = db.scalars(select(Person).where(Person.name == label)).all()
    if len(rows) == 1:
        return rows[0]
    return None


def set_passenger(db: Session, ride: Ride, person: Person) -> None:
    ride.passenger_id = person.id
    ride.passenger = person.name or ride.passenger


def ensure_link(
    db: Session,
    watcher_id: str,
    subject_id: str,
    *,
    status: str = "pending",
    can_notify: bool = True,
    can_watch: bool = False,
    can_talk: bool = False,
) -> Watcher:
    if watcher_id == subject_id:
        raise ValueError("cannot watch yourself")
    row = link_between(db, watcher_id, subject_id)
    if row is None:
        row = Watcher(
            id=f"watch-{uuid.uuid4().hex[:10]}",
            watcher_id=watcher_id,
            subject_id=subject_id,
            status=status,
            can_notify=can_notify,
            can_watch=can_watch,
            can_talk=can_talk,
        )
        db.add(row)
        db.flush()
        return row
    if status == "accepted":
        row.status = "accepted"
    if can_notify is not None:
        row.can_notify = bool(can_notify)
    row.can_watch = bool(can_watch) if can_watch else row.can_watch
    row.can_talk = bool(can_talk) if can_talk else row.can_talk
    return row


def invite(
    db: Session,
    *,
    watcher: Person,
    subject: Person,
    status: str = "pending",
) -> Watcher:
    return ensure_link(db, watcher.id, subject.id, status=status)


def accept(db: Session, row: Watcher) -> Watcher:
    row.status = "accepted"
    return row


def public_link(db: Session, row: Watcher) -> dict:
    watcher = people.get_person(db, row.watcher_id)
    subject = people.get_person(db, row.subject_id)
    return {
        "id": row.id,
        "status": row.status,
        "notify": bool(row.can_notify),
        "watch": bool(row.can_watch),
        "talk": bool(row.can_talk),
        "watcher": {
            "id": row.watcher_id,
            "name": watcher.name if watcher is not None else "",
            "phone": watcher.phone if watcher is not None else "",
        },
        "subject": {
            "id": row.subject_id,
            "name": subject.name if subject is not None else "",
            "phone": subject.phone if subject is not None else "",
        },
    }


def ride_has_people(db: Session, ride: Ride) -> bool:
    if str(getattr(ride, "passenger_id", "") or "").strip():
        return True
    if db.scalars(select(RideMember).where(RideMember.ride_id == ride.id).limit(1)).first() is not None:
        return True
    from .models import TripOccupant

    return db.scalars(select(TripOccupant).where(TripOccupant.ride_id == ride.id).limit(1)).first() is not None


def can_see_ride(db: Session, person_id: str, ride: Ride) -> bool:
    if people.member_on_ride(db, ride.id, person_id) is not None:
        return True
    from .occupants import passengers_on_trip

    trips = db.scalars(select(Trip).where(Trip.ride_id == ride.id)).all()
    for trip in trips:
        for passenger in passengers_on_trip(db, trip):
            row = link_between(db, person_id, passenger.id)
            if row is not None and row.status == "accepted":
                return True
    return False


def ask_grant(db: Session, ride_id: str, person_id: str, kind: str):
    """Who may ask for watch or talk. Ride family first, then watchers of the passenger."""
    from .store import sharing_on

    found = people.get_on_ride(db, ride_id, person_id)
    if found is not None:
        person, member, guardian = found
        allowed = bool(member.sharing) and (
            bool(member.can_watch) if kind == "watch" else bool(member.can_talk)
        )
        if allowed and sharing_on(db, ride_id):
            return guardian
    from .occupants import passengers_on_trip

    trip = db.scalars(
        select(Trip).where(Trip.ride_id == ride_id, Trip.status == "active").order_by(Trip.started_at.desc())
    ).first()
    for passenger in passengers_on_trip(db, trip):
        row = link_between(db, person_id, passenger.id)
        if row is None or row.status != "accepted":
            continue
        allowed = bool(row.can_watch) if kind == "watch" else bool(row.can_talk)
        if not allowed:
            continue
        watcher = people.get_person(db, person_id)
        if watcher is None:
            return None
        return SimpleNamespace(id=watcher.id, name=watcher.name, ride_id=ride_id)
    return None


def notify_people(db: Session, ride: Ride, trip: Trip | None = None) -> list[Person]:
    seen: set[str] = set()
    out: list[Person] = []

    def add(person: Person | None) -> None:
        if person is None or person.id in seen:
            return
        seen.add(person.id)
        out.append(person)

    from .occupants import passengers_on_trip

    for passenger in passengers_on_trip(db, trip):
        for row in accepted_watchers(db, passenger.id):
            if not row.can_notify:
                continue
            add(people.get_person(db, row.watcher_id))
    members = db.scalars(
        select(RideMember).where(RideMember.ride_id == ride.id, RideMember.can_notify.is_(True))
    ).all()
    for member in members:
        add(people.get_person(db, member.person_id))
    return out


def trips_for_person(db: Session, person_id: str) -> list[dict]:
    from .occupants import occupant_trips

    member_rides = {
        member.ride_id
        for member in db.scalars(select(RideMember).where(RideMember.person_id == person_id)).all()
    }
    watching_ids = {row.subject_id for row in watching(db, person_id, accepted_only=True)}
    items: list[dict] = []
    seen: set[tuple[str, int]] = set()

    def add_trip(ride: Ride, trip: Trip, via: str, subject_id: str) -> None:
        key = (trip.ride_id, int(trip.started_at or 0))
        if key in seen:
            return
        seen.add(key)
        body = trip_public(ride, trip, db)
        body["via"] = via
        body["subjectId"] = subject_id
        items.append(body)

    for ride_id in member_rides:
        ride = db.get(Ride, ride_id)
        if ride is None:
            continue
        for trip in db.scalars(select(Trip).where(Trip.ride_id == ride_id)).all():
            passenger = passenger_on_ride(db, ride)
            add_trip(ride, trip, "member", passenger.id if passenger is not None else person_id)

    for subject_id in watching_ids:
        for occ in occupant_trips(db, subject_id):
            ride = db.get(Ride, occ.ride_id)
            trip = db.scalars(
                select(Trip).where(Trip.ride_id == occ.ride_id, Trip.started_at == occ.started_at)
            ).first()
            if ride is None or trip is None:
                continue
            via = "member" if occ.ride_id in member_rides else "watch"
            add_trip(ride, trip, via, subject_id)

    items.sort(key=lambda item: int(item.get("startedAt") or 0), reverse=True)
    return items[:40]
