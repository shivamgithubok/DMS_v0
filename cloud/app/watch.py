"""Who has Watch open on a trip.

Rows live in the database, so every API process sees the same guardians.
The key is the cab plus the trip start. Two cabs never share viewers, and a
new trip on the same cab does not keep the previous guardians in the room.
"""

from __future__ import annotations

import time

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from .models import LiveViewer


def join(db: Session, ride_id: str, started_at: int, person_id: str) -> None:
    started = int(started_at)
    person = str(person_id or "").strip()
    if not person:
        return
    existing = db.scalars(
        select(LiveViewer).where(
            LiveViewer.ride_id == ride_id,
            LiveViewer.started_at == started,
            LiveViewer.person_id == person,
        )
    ).first()
    if existing is not None:
        return
    db.add(
        LiveViewer(
            ride_id=ride_id,
            started_at=started,
            person_id=person,
            joined_at=int(time.time() * 1000),
        )
    )
    db.flush()


def leave(db: Session, ride_id: str, started_at: int, person_id: str) -> None:
    db.execute(
        delete(LiveViewer).where(
            LiveViewer.ride_id == ride_id,
            LiveViewer.started_at == int(started_at),
            LiveViewer.person_id == str(person_id or ""),
        )
    )
    db.flush()


def wanted(db: Session, ride_id: str, started_at: int | None) -> bool:
    if started_at is None:
        return False
    row = db.scalars(
        select(LiveViewer.pk).where(
            LiveViewer.ride_id == ride_id,
            LiveViewer.started_at == int(started_at),
        )
    ).first()
    return row is not None


def clear(db: Session, ride_id: str | None = None, started_at: int | None = None) -> None:
    stmt = delete(LiveViewer)
    if ride_id is not None:
        stmt = stmt.where(LiveViewer.ride_id == ride_id)
    if started_at is not None:
        stmt = stmt.where(LiveViewer.started_at == int(started_at))
    db.execute(stmt)
    db.flush()
