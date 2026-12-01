from __future__ import annotations

import time
import uuid
from pathlib import Path

from sqlalchemy import create_engine, inspect, select, text
from sqlalchemy.orm import Session, sessionmaker

from .config import settings
from .models import Base, Ride


def _ensure_sqlite_parent(url: str) -> None:
    """sqlite:///./data/local-vms.db fails when the folder does not exist yet."""
    if not url.startswith("sqlite"):
        return
    raw = url.split("?", 1)[0]
    prefix = "sqlite:///"
    if not raw.startswith(prefix):
        return
    location = raw[len(prefix):]
    if location in ("", ":memory:"):
        return
    parent = Path(location).expanduser().parent
    if str(parent) not in ("", "."):
        parent.mkdir(parents=True, exist_ok=True)


_ensure_sqlite_parent(settings.database_url)

connect_args = {}
if settings.database_url.startswith("sqlite"):
    connect_args["check_same_thread"] = False

engine = create_engine(settings.database_url, pool_pre_ping=True, connect_args=connect_args)
SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)


# Columns that store Unix epoch milliseconds. Postgres INTEGER is 32-bit and
# rejects a current timestamp. SQLite INTEGER is already 64-bit.
EPOCH_MS_COLUMNS = (
    ("rides", "started_at"),
    ("rides", "ended_at"),
    ("rides", "publisher_at"),
    ("alerts", "at"),
    ("live_frames", "at"),
    ("notices", "at"),
    ("media_clips", "start_at"),
    ("media_clips", "end_at"),
    ("media_clips", "expires_at"),
    ("guardians", "last_notified_at"),
)


def init_db() -> None:
    Base.metadata.create_all(engine)
    _ensure_columns()
    widen_epoch_columns()
    migrate_roles()
    with SessionLocal() as db:
        seed(db)
        db.commit()


def _ensure_columns() -> None:
    inspector = inspect(engine)
    tables = set(inspector.get_table_names())
    with engine.begin() as conn:
        if "rides" in tables:
            cols = {c["name"] for c in inspector.get_columns("rides")}
            if "analysis_json" not in cols:
                conn.execute(text("ALTER TABLE rides ADD COLUMN analysis_json TEXT DEFAULT '{}'"))
            if "publisher_at" not in cols:
                conn.execute(text("ALTER TABLE rides ADD COLUMN publisher_at INTEGER DEFAULT 0"))
            if "status" not in cols:
                conn.execute(text("ALTER TABLE rides ADD COLUMN status VARCHAR(16) DEFAULT 'active'"))
            if "started_at" not in cols:
                conn.execute(text("ALTER TABLE rides ADD COLUMN started_at INTEGER DEFAULT 0"))
            if "ended_at" not in cols:
                conn.execute(text("ALTER TABLE rides ADD COLUMN ended_at INTEGER"))
            if "passenger_id" not in cols:
                conn.execute(text("ALTER TABLE rides ADD COLUMN passenger_id VARCHAR(64) DEFAULT ''"))
        if "people" in tables:
            cols = {c["name"] for c in inspector.get_columns("people")}
            if "role" not in cols:
                conn.execute(text("ALTER TABLE people ADD COLUMN role VARCHAR(16) DEFAULT ''"))
            conn.execute(text("CREATE INDEX IF NOT EXISTS ix_people_phone ON people (phone)"))
        if "alerts" in tables:
            cols = {c["name"] for c in inspector.get_columns("alerts")}
            if "channel" not in cols:
                conn.execute(text("ALTER TABLE alerts ADD COLUMN channel VARCHAR(16) DEFAULT ''"))
            if "confidence" not in cols:
                conn.execute(text("ALTER TABLE alerts ADD COLUMN confidence FLOAT"))
            if "clip_id" not in cols:
                conn.execute(text("ALTER TABLE alerts ADD COLUMN clip_id VARCHAR(64) DEFAULT ''"))
            if "trip_started_at" not in cols:
                conn.execute(text("ALTER TABLE alerts ADD COLUMN trip_started_at BIGINT"))
            if "story" not in cols:
                conn.execute(text("ALTER TABLE alerts ADD COLUMN story TEXT DEFAULT ''"))
        if "guardians" in tables:
            cols = {c["name"] for c in inspector.get_columns("guardians")}
            if "can_notify" not in cols:
                conn.execute(text("ALTER TABLE guardians ADD COLUMN can_notify BOOLEAN DEFAULT 0"))
                conn.execute(text(
                    "UPDATE guardians SET can_notify = CASE WHEN sharing THEN 1 ELSE 0 END"
                ))
            if "can_watch" not in cols:
                conn.execute(text("ALTER TABLE guardians ADD COLUMN can_watch BOOLEAN DEFAULT 0"))
            if "can_talk" not in cols:
                conn.execute(text("ALTER TABLE guardians ADD COLUMN can_talk BOOLEAN DEFAULT 0"))
        if "trips" in tables:
            cols = {c["name"] for c in inspector.get_columns("trips")}
            if "public_id" not in cols:
                conn.execute(text("ALTER TABLE trips ADD COLUMN public_id VARCHAR(64)"))
            if "link_expires_at" not in cols:
                conn.execute(text("ALTER TABLE trips ADD COLUMN link_expires_at BIGINT"))
            if "claim_code" not in cols:
                conn.execute(text("ALTER TABLE trips ADD COLUMN claim_code VARCHAR(16)"))
            if "driver_roster_key" not in cols:
                conn.execute(text("ALTER TABLE trips ADD COLUMN driver_roster_key VARCHAR(64) DEFAULT ''"))
            if "driver_known" not in cols:
                conn.execute(text("ALTER TABLE trips ADD COLUMN driver_known BOOLEAN DEFAULT 0"))
            conn.execute(text(
                "CREATE UNIQUE INDEX IF NOT EXISTS trips_public_id ON trips (public_id) WHERE public_id IS NOT NULL"
            ))
        if "media_clips" in tables:
            cols = {c["name"] for c in inspector.get_columns("media_clips")}
            if "trip_started_at" not in cols:
                conn.execute(text("ALTER TABLE media_clips ADD COLUMN trip_started_at BIGINT"))
            if "expires_at" not in cols:
                conn.execute(text("ALTER TABLE media_clips ADD COLUMN expires_at BIGINT"))
                conn.execute(text(
                    "UPDATE media_clips SET expires_at = end_at + 2592000000 "
                    "WHERE expires_at IS NULL AND end_at IS NOT NULL AND end_at > 0"
                ))


def widen_epoch_columns() -> None:
    """Widen existing Postgres INTEGER epoch columns. New databases already use BIGINT."""
    if engine.dialect.name != "postgresql":
        return
    inspector = inspect(engine)
    tables = set(inspector.get_table_names())
    with engine.begin() as conn:
        for table, column in EPOCH_MS_COLUMNS:
            if table not in tables:
                continue
            found = {col["name"]: col for col in inspector.get_columns(table)}
            current = found.get(column)
            if current is None or "BIGINT" in str(current["type"]).upper():
                continue
            conn.execute(text(f'ALTER TABLE "{table}" ALTER COLUMN "{column}" TYPE BIGINT'))


def seed(db: Session) -> None:
    """Only the bench car. People come from real sign-ups."""
    ride_id = settings.default_ride_id
    ride = db.get(Ride, ride_id)
    if ride is None:
        db.add(
            Ride(
                id=ride_id,
                device_id=settings.default_device_id,
                share_link=f"vms://trip/{ride_id}",
                status="active",
                started_at=int(time.time() * 1000),
            )
        )
        db.flush()
    from .devices import ensure_seed_device

    ensure_seed_device(db)


DEMO_PEOPLE = ("g-priya", "g-kabir", "g-desk", "p-meera")


def migrate_roles() -> None:
    """One-way and idempotent: drop demo people, normalize phones, turn old watch links into guardian links."""
    inspector = inspect(engine)
    tables = set(inspector.get_table_names())
    ids = {f"id{i}": ident for i, ident in enumerate(DEMO_PEOPLE)}
    marks = ", ".join(f":{key}" for key in ids)
    with engine.begin() as conn:
        conn.execute(text(f"DELETE FROM people WHERE id IN ({marks})"), ids)
        conn.execute(text(f"DELETE FROM trip_occupants WHERE person_id IN ({marks})"), ids)
        conn.execute(text(f"DELETE FROM guardian_links WHERE passenger_id IN ({marks}) OR guardian_id IN ({marks})"), ids)
        if "guardians" in tables:
            conn.execute(text(f"DELETE FROM guardians WHERE id IN ({marks})"), ids)
        if "ride_members" in tables:
            conn.execute(text(f"DELETE FROM ride_members WHERE person_id IN ({marks})"), ids)
        if "watchers" in tables:
            conn.execute(text(f"DELETE FROM watchers WHERE watcher_id IN ({marks}) OR subject_id IN ({marks})"), ids)
        conn.execute(text("UPDATE rides SET passenger = '', passenger_id = ''"))
    with SessionLocal() as db:
        _normalize_phones(db)
        if "watchers" in tables:
            _convert_watchers(db)
        db.commit()


def _normalize_phones(db: Session) -> None:
    from fastapi import HTTPException

    from .models import Person
    from .people import normalize_phone

    for person in db.scalars(select(Person).where(Person.phone != "")).all():
        try:
            phone = normalize_phone(person.phone)
        except HTTPException:
            continue
        if phone != person.phone:
            person.phone = phone


def _convert_watchers(db: Session) -> None:
    """Accepted "Priya watches Meera" rows become linked guardian links. Roles follow the link."""
    from .models import GuardianLink, Person

    rows = db.execute(text("SELECT watcher_id, subject_id, status, can_notify FROM watchers")).all()
    for watcher_id, subject_id, status, can_notify in rows:
        guardian = db.get(Person, watcher_id)
        passenger = db.get(Person, subject_id)
        if guardian is None or passenger is None or not guardian.phone:
            continue
        if guardian.role not in ("", "guardian") or passenger.role not in ("", "passenger"):
            continue
        guardian.role = "guardian"
        passenger.role = "passenger"
        found = db.scalars(
            select(GuardianLink).where(
                GuardianLink.passenger_id == passenger.id, GuardianLink.guardian_phone == guardian.phone
            )
        ).first()
        if found is not None:
            continue
        now = int(time.time() * 1000)
        linked = status == "accepted"
        db.add(
            GuardianLink(
                id=f"link-{uuid.uuid4().hex[:10]}",
                passenger_id=passenger.id,
                guardian_phone=guardian.phone,
                guardian_id=guardian.id if linked else "",
                name=guardian.name or "",
                status="linked" if linked else "pending",
                can_notify=bool(can_notify),
                created_at=now,
                linked_at=now if linked else None,
            )
        )
    db.execute(text("DELETE FROM watchers"))


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
