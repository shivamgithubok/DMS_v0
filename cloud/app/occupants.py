"""Meera is on this trip. Her guardians see it only after she claims it with the cabin code."""

from __future__ import annotations

import secrets

from sqlalchemy import select
from sqlalchemy.orm import Session

from . import people
from .models import Person, Trip, TripOccupant


def get_trip(db: Session, key: str) -> Trip | None:
    """A trip by its public id, or the open trip on a ride id. Not by claim code."""
    ident = str(key or "").strip()
    if not ident:
        return None
    trip = db.scalars(select(Trip).where(Trip.public_id == ident)).first()
    if trip is not None:
        return trip
    return db.scalars(
        select(Trip).where(Trip.ride_id == ident, Trip.status == "active").order_by(Trip.started_at.desc())
    ).first()


def trip_for_code(db: Session, code: str) -> Trip | None:
    """Only the short cabin code opens a claim, and only while that trip is running."""
    value = str(code or "").strip().upper()
    if not value:
        return None
    return db.scalars(select(Trip).where(Trip.claim_code == value, Trip.status == "active")).first()


def active_on_device(db: Session, device_id: str) -> Trip | None:
    ident = str(device_id or "").strip()
    if not ident:
        return None
    return db.scalars(
        select(Trip)
        .where(Trip.device_id == ident, Trip.status == "active")
        .order_by(Trip.started_at.desc())
    ).first()


def ensure_claim_code(db: Session, trip: Trip) -> str:
    if trip.claim_code:
        return trip.claim_code
    for _ in range(8):
        code = secrets.token_hex(3).upper()
        if db.scalars(select(Trip).where(Trip.claim_code == code)).first() is None:
            trip.claim_code = code
            return code
    trip.claim_code = secrets.token_hex(4).upper()
    return trip.claim_code


def list_for_trip(db: Session, trip: Trip) -> list[TripOccupant]:
    return db.scalars(
        select(TripOccupant).where(
            TripOccupant.ride_id == trip.ride_id, TripOccupant.started_at == trip.started_at
        )
    ).all()


def passenger_ids(db: Session, trip: Trip | None) -> list[str]:
    if trip is None:
        return []
    return [row.person_id for row in list_for_trip(db, trip) if (row.role or "passenger") == "passenger"]


def passengers_on_trip(db: Session, trip: Trip | None) -> list[Person]:
    out: list[Person] = []
    for ident in passenger_ids(db, trip):
        person = people.get_person(db, ident)
        if person is not None:
            out.append(person)
    return out


def passenger_label(db: Session, trip: Trip | None) -> str:
    return ", ".join(person.name for person in passengers_on_trip(db, trip) if person.name)


def add(
    db: Session,
    trip: Trip,
    person: Person,
    *,
    role: str = "passenger",
) -> TripOccupant:
    kind = (role or "passenger").strip() or "passenger"
    row = db.scalars(
        select(TripOccupant).where(
            TripOccupant.ride_id == trip.ride_id,
            TripOccupant.started_at == trip.started_at,
            TripOccupant.person_id == person.id,
        )
    ).first()
    if row is None:
        row = TripOccupant(
            ride_id=trip.ride_id,
            started_at=trip.started_at,
            person_id=person.id,
            role=kind,
        )
        db.add(row)
        db.flush()
    else:
        row.role = kind
    return row


def public_row(db: Session, row: TripOccupant) -> dict:
    person = people.get_person(db, row.person_id)
    return {
        "personId": row.person_id,
        "role": row.role or "passenger",
        "name": person.name if person is not None else "",
    }


def occupant_trips(db: Session, person_id: str) -> list[TripOccupant]:
    return db.scalars(
        select(TripOccupant).where(TripOccupant.person_id == person_id, TripOccupant.role == "passenger")
    ).all()
