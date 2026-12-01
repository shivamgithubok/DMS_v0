"""Who may open which trip.

A passenger sees the trips she claimed with the cabin code. A guardian sees the
trips of passengers who added her phone number, from the day they added it.
Nobody sees a trip through the car alone.
"""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from . import links, occupants, people
from .models import GuardianLink, Person, Ride, Trip


def _covers(link: GuardianLink, trip: Trip) -> bool:
    """The guardian was added before this trip ended."""
    if trip.status == "active" or trip.ended_at is None:
        return True
    return int(link.created_at or 0) <= int(trip.ended_at)


def guardian_link(db: Session, person: Person, trip: Trip) -> GuardianLink | None:
    if person.role != people.GUARDIAN:
        return None
    riders = set(occupants.passenger_ids(db, trip))
    for link in links.for_guardian(db, person.id):
        if link.passenger_id in riders and _covers(link, trip):
            return link
    return None


def can_see(db: Session, person: Person | None, trip: Trip | None) -> bool:
    if person is None or trip is None:
        return False
    if person.role == people.PASSENGER:
        return person.id in occupants.passenger_ids(db, trip)
    if person.role == people.GUARDIAN:
        return guardian_link(db, person, trip) is not None
    return False


def visible_trips(db: Session, person: Person) -> list[tuple[Trip, str]]:
    """(trip, passenger id) newest first."""
    owners: dict[tuple[int, str], str] = {}
    if person.role == people.PASSENGER:
        for row in occupants.occupant_trips(db, person.id):
            owners.setdefault((row.started_at, row.ride_id), person.id)
    elif person.role == people.GUARDIAN:
        for link in links.for_guardian(db, person.id):
            for row in occupants.occupant_trips(db, link.passenger_id):
                owners.setdefault((row.started_at, row.ride_id), link.passenger_id)
    else:
        return []
    out: list[tuple[Trip, str]] = []
    for (started_at, ride_id), owner in owners.items():
        trip = db.scalars(select(Trip).where(Trip.ride_id == ride_id, Trip.started_at == started_at)).first()
        if trip is not None and can_see(db, person, trip):
            out.append((trip, owner))
    out.sort(key=lambda item: int(item[0].started_at or 0), reverse=True)
    return out


def trip_on_ride(db: Session, person: Person, ride: Ride, started_at: int | None = None) -> Trip | None:
    """The trip this person means on this car. Focused start, else the open trip, else her newest one there."""
    if started_at is not None:
        trip = db.scalars(select(Trip).where(Trip.ride_id == ride.id, Trip.started_at == int(started_at))).first()
        return trip if can_see(db, person, trip) else None
    active = db.scalars(
        select(Trip).where(Trip.ride_id == ride.id, Trip.status == "active").order_by(Trip.started_at.desc())
    ).first()
    if can_see(db, person, active):
        return active
    for trip, _owner in visible_trips(db, person):
        if trip.ride_id == ride.id:
            return trip
    return None


def active_trip(db: Session, ride_id: str) -> Trip | None:
    return db.scalars(
        select(Trip).where(Trip.ride_id == ride_id, Trip.status == "active").order_by(Trip.started_at.desc())
    ).first()


def notify_guardians(db: Session, trip: Trip | None) -> list[Person]:
    """Linked guardians of everyone riding, with notify on."""
    out: list[Person] = []
    seen: set[str] = set()
    for link in links.linked_guardians(db, occupants.passenger_ids(db, trip)):
        if not link.can_notify or link.guardian_id in seen:
            continue
        person = people.get_person(db, link.guardian_id)
        if person is not None:
            seen.add(person.id)
            out.append(person)
    return out


def trip_shared(db: Session, ride_id: str) -> bool:
    """The open trip has a passenger with at least one linked guardian. Gates cabin media on the car."""
    trip = active_trip(db, ride_id)
    return bool(links.linked_guardians(db, occupants.passenger_ids(db, trip)))
