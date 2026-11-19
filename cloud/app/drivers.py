"""Map a Jetson roster id to a person. Faces stay on the board."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from . import people
from .models import DriverEnrollment, Person, Ride, Trip


def roster_from_payload(body: dict | None) -> tuple[str | None, bool | None]:
    """None, None means the message did not talk about the driver."""
    if not isinstance(body, dict):
        return None, None
    if "driverId" not in body and "driver_id" not in body and "known" not in body:
        return None, None
    raw = body.get("driverId", body.get("driver_id"))
    key = str(raw or "").strip()
    known_flag = body.get("known")
    if known_flag is None:
        known = key not in {"", "----", "unknown", "none", "None"}
    else:
        known = bool(known_flag) and key not in {"", "----"}
    return (key if known else ""), known


def get_enrollment(db: Session, device_id: str, roster_key: str) -> DriverEnrollment | None:
    device = str(device_id or "").strip()
    key = str(roster_key or "").strip()
    if not device or not key:
        return None
    return db.scalars(
        select(DriverEnrollment).where(
            DriverEnrollment.device_id == device, DriverEnrollment.roster_key == key
        )
    ).first()


def enroll(db: Session, device_id: str, roster_key: str, *, person_id: str = "", name: str = "") -> tuple[DriverEnrollment, Person]:
    device = str(device_id or "").strip()
    key = str(roster_key or "").strip()
    if not device or not key:
        raise ValueError("device and roster key are required")
    ident = str(person_id or "").strip() or f"drv-{device[-8:]}-{key}"
    person = people.ensure_person(db, ident, name.strip())
    if name.strip():
        person.name = name.strip()
    row = get_enrollment(db, device, key)
    if row is None:
        row = DriverEnrollment(device_id=device, roster_key=key, person_id=person.id)
        db.add(row)
        db.flush()
    else:
        row.person_id = person.id
    return row, person


def person_for_roster(db: Session, device_id: str, roster_key: str) -> Person | None:
    row = get_enrollment(db, device_id, roster_key)
    if row is None:
        return None
    return people.get_person(db, row.person_id)


def clear_driver_occupants(db: Session, trip: Trip) -> None:
    from . import occupants

    for row in occupants.list_for_trip(db, trip):
        if (row.role or "") == "driver":
            db.delete(row)
    db.flush()


def apply_report(db: Session, ride: Ride, trip: Trip | None, body: dict | None) -> None:
    """Write occupant role=driver when the board says known. Unknown does not copy another person."""
    from . import occupants

    if trip is None:
        return
    key, known = roster_from_payload(body)
    if key is None:
        return
    trip.driver_known = bool(known)
    trip.driver_roster_key = key if known else ""
    clear_driver_occupants(db, trip)
    if not known or not key:
        return
    person = person_for_roster(db, trip.device_id or ride.device_id, key)
    if person is None:
        return
    occupants.add(db, trip, person, role="driver")


def public_driver(db: Session, trip: Trip) -> dict:
    from . import occupants

    person = None
    for row in occupants.list_for_trip(db, trip):
        if (row.role or "") == "driver":
            person = people.get_person(db, row.person_id)
            break
    return {
        "known": bool(trip.driver_known),
        "rosterKey": trip.driver_roster_key or "",
        "personId": person.id if person is not None else "",
        "name": person.name if person is not None else "",
    }
