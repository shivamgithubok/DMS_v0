from __future__ import annotations

import time
import uuid
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import JSONResponse, Response
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from . import access, auth, consent, drivers, links, occupants, people, msg91
from . import devices as device_reg
from .config import settings
from .db import SessionLocal, get_db, init_db
from .hub import hub
from .models import AccessAudit, Alert, GuardianRecording, LiveFrame, MediaClip, Notice, Person, Place, Ride, Trip
from .mqtt_ingest import ingest
from . import clips, guardian_media, livekit_tokens, preview, push, retention, talk, watch
from .media_contract import describe as describe_media
from .store import (
    alert_channel,
    alert_public,
    alerts_for_window,
    analysis_public,
    publisher_online,
    raise_sos,
    record_point,
    resolve_ride,
    ride_for_device,
    ride_public,
    trip_public,
    close_open_trips,
    open_device_trip,
    release_held,
    sharing_on,
    touch_publisher,
)


@asynccontextmanager
async def lifespan(app: FastAPI):
    import asyncio

    init_db()
    hub.attach(asyncio.get_running_loop())
    ingest.start()
    retention.start_retention()
    yield


app = FastAPI(title="VMS guardian API", lifespan=lifespan)


def _phone_route(path: str) -> bool:
    if path in {"/health", "/v1/session", "/v1/session/otp"} or path.startswith(("/docs", "/redoc", "/openapi.json")):
        return False
    if path.startswith("/v1/devices/") and path.rstrip("/").endswith("/push-token"):
        return True
    if path.rstrip("/") == "/v1/devices" or path.startswith("/v1/devices/"):
        return False
    return path.startswith("/v1/")


@app.middleware("http")
async def phone_session(request: Request, call_next):
    request.state.person_id = None
    if _phone_route(request.url.path):
        try:
            request.state.person_id = auth.check_phone_session(request.headers.get("authorization"))
        except HTTPException as exc:
            return JSONResponse({"detail": exc.detail}, status_code=exc.status_code)
    return await call_next(request)


app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins or ["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


class SosIn(BaseModel):
    latitude: float | None = None
    longitude: float | None = None
    source: str = "phone"


class TelemetryIn(BaseModel):
    latitude: float
    longitude: float
    heading: float | None = None
    speed_kmh: float | None = Field(default=None, alias="speedKmh")
    eta_min: int | None = Field(default=None, alias="etaMin")

    model_config = {"populate_by_name": True}


class GuardianLinkIn(BaseModel):
    phone: str
    name: str = ""
    relationship: str = ""
    notify: bool | None = None
    watch: bool | None = None
    talk: bool | None = None


class GuardianLinkPatch(BaseModel):
    name: str | None = None
    relationship: str | None = None
    notify: bool | None = None
    watch: bool | None = None
    talk: bool | None = None


class ConsentIn(BaseModel):
    key: str
    kind: str
    decision: str


class DeviceIn(BaseModel):
    key: str = ""
    id: str = ""
    name: str = ""


class DriverEnrollIn(BaseModel):
    key: str = ""
    rosterKey: str
    personId: str = ""
    name: str = ""


class PushIn(BaseModel):
    token: str
    ride_id: str = ""


class SessionIn(BaseModel):
    phone: str
    code: str


class ClaimIn(BaseModel):
    code: str


class TripSessionIn(BaseModel):
    action: str = "start"
    startedAt: int = 0
    tripId: str = ""


class OtpIn(BaseModel):
    phone: str
    name: str = ""
    role: str = ""


class MediaTokenIn(BaseModel):
    key: str
    ride_id: str = ""


class VideoFrameIn(BaseModel):
    key: str
    track: str = "driver"
    mime: str = "image/jpeg"
    image_b64: str
    at: int | None = None


class VideoLiveIn(BaseModel):
    key: str
    image_b64: str
    audio_b64: str = ""
    samples: int = 0
    rate: int = 16000
    width: int = 640
    height: int = 360
    at: int | None = None


class ClipFrameIn(BaseModel):
    at: int
    image_b64: str


class SnapshotIn(BaseModel):
    channel: str = "dms"


class RecordingUploadIn(BaseModel):
    key: str
    video_b64: str


class ClipIn(BaseModel):
    key: str
    channel: str = "dms"
    alert_id: str = ""
    frames: list[ClipFrameIn] = []
    video_b64: str = ""
    start_at: int | None = None
    end_at: int | None = None


@app.get("/health")
def health():
    return {"ok": True, "mqtt": {"connected": bool(ingest.connected)}}


def _session_body(person: Person, token: str, expires_at: int) -> dict:
    return {
        "token": token,
        "expiresAt": expires_at,
        "personId": person.id,
        "role": person.role,
        "name": person.name,
        "phone": person.phone,
    }


def _role(value: str, *, required: bool) -> str:
    role = (value or "").strip().lower()
    if not role and not required:
        return ""
    if role not in people.ROLES:
        raise HTTPException(400, "role must be passenger or guardian")
    return role


@app.post("/v1/session/otp")
def request_otp(body: OtpIn):
    """Step 1. Nothing is stored about the person until the code is proven."""
    phone = people.normalize_phone(body.phone)
    role = _role(body.role, required=False)
    code, expires_at = auth.issue_otp(phone, role, body.name.strip())
    if msg91.configured():
        try:
            msg91.send_otp(phone, code)
        except msg91.SmsError as exc:
            raise HTTPException(exc.status, exc.detail) from exc
    out = {"ok": True, "phone": phone, "expiresAt": expires_at}
    if auth.echo_otp():
        out["code"] = code
    return out


@app.post("/v1/session")
def create_session(body: SessionIn, db: Session = Depends(get_db)):
    """Step 2. The phone number is the account. Its role is fixed the first time it signs in."""
    phone = people.normalize_phone(body.phone)
    wanted, name = auth.check_otp(phone, body.code)
    person = people.find_by_phone(db, phone)
    if person is None:
        role = _role(wanted, required=True)
        person = people.ensure_person(db, f"person-{uuid.uuid4().hex[:10]}", name, phone)
        person.role = role
    elif person.role and wanted and person.role != wanted:
        raise HTTPException(409, f"this number is registered as a {person.role}")
    elif not person.role:
        person.role = _role(wanted, required=True)
    if name and not person.name:
        person.name = name
    if person.role == people.GUARDIAN:
        links.attach_guardian(db, person)
    db.commit()
    token, expires_at = auth.issue_session(person.id)
    return _session_body(person, token, expires_at)


def _me(request: Request, db: Session) -> Person:
    person = people.get_person(db, auth.actor_id(request) or "")
    if person is None:
        raise HTTPException(401, "sign in required")
    if person.role not in people.ROLES:
        raise HTTPException(403, "sign in again and choose passenger or guardian")
    return person


def _require_role(person: Person, role: str) -> None:
    if person.role != role:
        raise HTTPException(403, f"only a {role} can do this")


def _trip_rows(db: Session, person: Person) -> list[dict]:
    items = []
    for trip, owner in access.visible_trips(db, person)[:40]:
        ride = db.get(Ride, trip.ride_id)
        if ride is None:
            continue
        body = trip_public(ride, trip, db)
        body["passengerId"] = owner
        items.append(body)
    return items


@app.get("/v1/me")
def me(request: Request, db: Session = Depends(get_db)):
    person = _me(request, db)
    body = people.me_public(person)
    trips = _trip_rows(db, person)
    body["currentTrip"] = next((item for item in trips if item.get("status") == "active"), trips[0] if trips else None)
    return body


@app.get("/v1/me/trips")
def my_trips(request: Request, db: Session = Depends(get_db)):
    """Passenger: trips she claimed. Guardian: trips of passengers who added her number."""
    return {"trips": _trip_rows(db, _me(request, db))}


@app.get("/v1/history")
def history(request: Request, db: Session = Depends(get_db)):
    """Older builds. Same list as /v1/me/trips."""
    return {"rides": _trip_rows(db, _me(request, db))}


@app.get("/v1/me/guardians")
def my_guardians(request: Request, db: Session = Depends(get_db)):
    person = _me(request, db)
    _require_role(person, people.PASSENGER)
    return {"guardians": [links.public_for_passenger(db, row) for row in links.for_passenger(db, person.id)]}


@app.post("/v1/me/guardians")
def add_my_guardian(body: GuardianLinkIn, request: Request, db: Session = Depends(get_db)):
    """Meera names Priya's number. Linked now if Priya is already a guardian, else when she signs up."""
    person = _me(request, db)
    _require_role(person, people.PASSENGER)
    row = links.add(
        db,
        person,
        body.phone,
        name=body.name,
        relationship=body.relationship,
        notify=body.notify,
        watch=body.watch,
        talk=body.talk,
    )
    db.commit()
    return links.public_for_passenger(db, row)


def _own_link(db: Session, person: Person, link_id: str):
    row = links.get_link(db, link_id)
    if row is None or row.passenger_id != person.id:
        raise HTTPException(404, "guardian not found")
    return row


@app.patch("/v1/me/guardians/{link_id}")
def edit_my_guardian(link_id: str, body: GuardianLinkPatch, request: Request, db: Session = Depends(get_db)):
    person = _me(request, db)
    _require_role(person, people.PASSENGER)
    row = _own_link(db, person, link_id)
    if body.name is not None:
        row.name = body.name.strip()
    if body.relationship is not None:
        row.relationship = body.relationship.strip()
    links.update(row, notify=body.notify, watch=body.watch, talk=body.talk)
    db.commit()
    return links.public_for_passenger(db, row)


@app.delete("/v1/me/guardians/{link_id}")
def remove_my_guardian(link_id: str, request: Request, db: Session = Depends(get_db)):
    person = _me(request, db)
    _require_role(person, people.PASSENGER)
    db.delete(_own_link(db, person, link_id))
    db.commit()
    return {"ok": True}


@app.get("/v1/me/passengers")
def my_passengers(request: Request, db: Session = Depends(get_db)):
    person = _me(request, db)
    _require_role(person, people.GUARDIAN)
    return {"passengers": [links.public_for_guardian(db, row) for row in links.for_guardian(db, person.id)]}


@app.delete("/v1/me/passengers/{link_id}")
def leave_passenger(link_id: str, request: Request, db: Session = Depends(get_db)):
    person = _me(request, db)
    _require_role(person, people.GUARDIAN)
    row = links.get_link(db, link_id)
    if row is None or row.guardian_id != person.id:
        raise HTTPException(404, "passenger not found")
    db.delete(row)
    db.commit()
    return {"ok": True}


@app.post("/v1/trips/claim")
def claim_trip(body: ClaimIn, request: Request, db: Session = Depends(get_db)):
    """Passenger scans the cabin code. Open trips only, and only for herself."""
    person = _me(request, db)
    _require_role(person, people.PASSENGER)
    trip = occupants.trip_for_code(db, body.code)
    if trip is None:
        raise HTTPException(404, "that code is not an open trip")
    fresh = person.id not in occupants.passenger_ids(db, trip)
    row = occupants.add(db, trip, person)
    released = release_held(db, trip) if fresh else []
    db.commit()
    if fresh:
        push.notify_trip_start(db, trip, person)
        ride = db.get(Ride, trip.ride_id)
        for alert in released:
            push.notify(db, trip.ride_id, alert)
            if ride is not None:
                hub.publish(trip.ride_id, {
                    "type": "alert",
                    "alert": alert_public(alert),
                    "ride": ride_public(ride, db, alert.trip_started_at),
                })
    return {
        "ok": True,
        "tripId": trip.public_id or trip.ride_id,
        "rideId": trip.ride_id,
        "startedAt": trip.started_at,
        "occupant": occupants.public_row(db, row),
    }


@app.get("/v1/trips/{trip_key}/occupants")
def list_trip_occupants(trip_key: str, request: Request, db: Session = Depends(get_db)):
    person = _me(request, db)
    trip = occupants.get_trip(db, trip_key)
    if trip is None:
        raise HTTPException(404, "trip not found")
    if not access.can_see(db, person, trip):
        raise HTTPException(403, "not on this trip")
    return {"occupants": [occupants.public_row(db, row) for row in occupants.list_for_trip(db, trip)]}


@app.post("/v1/devices/{device_id}/trip-session")
def device_trip_session(device_id: str, body: TripSessionIn, key: str = "", db: Session = Depends(get_db)):
    """Jetson run.sh boundary. End the open cloud trip, or end it and open the next one."""
    _check_device_key(key, device_id, db)
    ride = ride_for_device(db, device_id)
    if ride is None:
        raise HTTPException(404, "device not registered")
    now = int(time.time() * 1000)
    action = (body.action or "start").strip().lower()
    if action == "end":
        close_open_trips(db, ride.id, now)
        db.commit()
        return {"ok": True, "status": "ended", "rideId": ride.id}
    if action != "start":
        raise HTTPException(400, "action must be start or end")
    started = int(body.startedAt or now)
    trip = open_device_trip(db, ride, device_id, started, body.tripId)
    db.commit()
    return {
        "ok": True,
        "claimCode": trip.claim_code,
        "tripId": trip.public_id or trip.ride_id,
        "rideId": trip.ride_id,
        "startedAt": trip.started_at,
    }


@app.get("/v1/devices/{device_id}/trip-claim")
def device_trip_claim(device_id: str, key: str = "", db: Session = Depends(get_db)):
    _check_device_key(key, device_id, db)
    trip = occupants.active_on_device(db, device_id)
    if trip is None:
        ride = ride_for_device(db, device_id)
        if ride is not None:
            trip = access.active_trip(db, ride.id)
    if trip is None:
        raise HTTPException(404, "no open trip")
    code = occupants.ensure_claim_code(db, trip)
    db.commit()
    return {
        "claimCode": code,
        "tripId": trip.public_id or trip.ride_id,
        "rideId": trip.ride_id,
        "startedAt": trip.started_at,
    }


def _open(
    request: Request,
    db: Session,
    key: str,
    started_at: int | None = None,
    *,
    role: str | None = None,
    live: bool = False,
) -> tuple[Person, Ride, Trip]:
    """Every phone ride route goes through here. 403 unless this person may see the trip."""
    person = _me(request, db)
    ride, focus = resolve_ride(db, key, started_at)
    if ride is None:
        raise HTTPException(404, "ride not found")
    trip = access.trip_on_ride(db, person, ride, focus)
    if trip is None:
        raise HTTPException(403, "not on this trip")
    if role is not None:
        _require_role(person, role)
    if live and trip.status != "active":
        raise HTTPException(410, "this trip has ended")
    return person, ride, trip


def _trip_window(trip: Trip, at: int | None) -> bool:
    value = int(at or 0)
    return value >= int(trip.started_at) and (trip.ended_at is None or value <= int(trip.ended_at))


@app.get("/v1/rides/{ride_id}")
def get_ride(ride_id: str, request: Request, startedAt: int | None = None, db: Session = Depends(get_db)):
    _person, ride, trip = _open(request, db, ride_id, startedAt)
    body = ride_public(ride, db, trip.started_at)
    if trip.status != "active":
        body.update(
            {
                "seats": [],
                "driverState": "unavailable",
                "speedKmh": None,
                "etaMin": None,
                "heading": None,
                "publisherOnline": False,
            }
        )
        if trip.end_lat is None:
            body["position"] = body["route"][-1] if body["route"] else {"latitude": None, "longitude": None}
    return body


@app.get("/v1/rides/{ride_id}/analysis")
def get_analysis(ride_id: str, request: Request, channel: str | None = None, db: Session = Depends(get_db)):
    _person, ride, _trip = _open(request, db, ride_id, live=True)
    wanted = (channel or "").strip().lower() or None
    if wanted and wanted not in {"dms", "cms"}:
        raise HTTPException(400, "channel must be dms or cms")
    return analysis_public(ride, wanted)


@app.get("/v1/rides/{ride_id}/alerts")
def list_alerts(
    ride_id: str,
    request: Request,
    status: str = "all",
    channel: str | None = None,
    startedAt: int | None = None,
    db: Session = Depends(get_db),
):
    _person, ride, trip = _open(request, db, ride_id, startedAt)
    rows = alerts_for_window(db, ride.id, trip.started_at, trip.ended_at)
    wanted = (channel or "").strip().lower()
    if wanted in {"dms", "cms"}:
        rows = [row for row in rows if alert_channel(row) == wanted]
    items = [alert_public(row) for row in rows]
    if status == "open":
        items = [a for a in items if not a["acknowledged"]]
    elif status == "emergency":
        items = [a for a in items if a["severity"] in {"high", "critical"}]
    elif status == "caution":
        items = [a for a in items if a["severity"] in {"info", "low", "medium"}]
    return {"alerts": items}


@app.post("/v1/alerts/{alert_id}/ack")
def ack_alert(alert_id: str, request: Request, db: Session = Depends(get_db)):
    row = db.scalars(select(Alert).where(Alert.id == alert_id)).first()
    if row is None or not row.trip_started_at:
        raise HTTPException(404, "alert not found")
    _open(request, db, row.ride_id, int(row.trip_started_at), role=people.GUARDIAN)
    row.acknowledged = True
    db.commit()
    return alert_public(row)


@app.post("/v1/rides/{ride_id}/sos")
def sos(ride_id: str, body: SosIn, request: Request, db: Session = Depends(get_db)):
    person, ride, trip = _open(request, db, ride_id, live=True)
    by_name = person.name if person.role == people.PASSENGER else ""
    ride, row, names = raise_sos(db, ride, trip, by_name, body.latitude, body.longitude)
    pushed = push.notify(db, ride.id, row)
    db.commit()
    event = {"type": "sos", "alert": alert_public(row), "ride": ride_public(ride, db, trip.started_at), "notified": names}
    hub.publish(ride.id, event)
    return {
        "id": row.id,
        "at": row.at,
        "topic": f"ride/{ride.id}/sos",
        "origin": "device",
        "note": f"Notified {', '.join(names) or 'no linked guardian'}",
        "pushed": pushed,
        "alert": alert_public(row),
    }


@app.post("/v1/rides/{ride_id}/telemetry")
def telemetry(ride_id: str, body: TelemetryIn, request: Request, db: Session = Depends(get_db)):
    """The passenger's phone is in the cab. A guardian's location is not the trip's."""
    _person, ride, trip = _open(request, db, ride_id, role=people.PASSENGER, live=True)
    ride.lat = body.latitude
    ride.lon = body.longitude
    if body.heading is not None:
        ride.heading = body.heading
    if body.speed_kmh is not None:
        ride.speed_kmh = body.speed_kmh
    if body.eta_min is not None:
        ride.eta_min = body.eta_min
    record_point(db, ride, body.latitude, body.longitude, int(time.time() * 1000), "live")
    db.commit()
    public = ride_public(ride, db, trip.started_at)
    hub.publish(ride.id, {"type": "telemetry", "ride": public})
    return public


@app.get("/v1/rides/{ride_id}/cabin")
def cabin(ride_id: str, request: Request, db: Session = Depends(get_db)):
    _person, ride, _trip = _open(request, db, ride_id, live=True)
    public = ride_public(ride)
    return {"driverState": public["driverState"], "seats": public["seats"], "safetyStatus": public["safetyStatus"]}


@app.post("/v1/rides/{ride_id}/share")
def share(ride_id: str, request: Request, db: Session = Depends(get_db)):
    """The passenger shares this journey. The link opens only for people already allowed on it."""
    _person, ride, trip = _open(request, db, ride_id, role=people.PASSENGER)
    link = f"vms://trip/{trip.public_id or ride.id}"
    names = [p.name or p.phone for p in access.notify_guardians(db, trip)]
    db.add(
        Notice(
            id=f"notice-{uuid.uuid4().hex[:10]}",
            ride_id=ride.id,
            at=int(time.time() * 1000),
            title="Trip link refreshed",
            body=link,
            guardian_names=",".join(names),
            origin="device",
        )
    )
    db.commit()
    return {"link": link, "expiresAt": trip.link_expires_at, "origin": "vehicle"}


@app.get("/v1/rides/{ride_id}/notices")
def notices(ride_id: str, request: Request, startedAt: int | None = None, db: Session = Depends(get_db)):
    _person, ride, trip = _open(request, db, ride_id, startedAt)
    rows = db.scalars(select(Notice).where(Notice.ride_id == ride.id).order_by(Notice.at.desc())).all()
    return {
        "notices": [
            {
                "id": n.id,
                "at": n.at,
                "title": n.title,
                "body": n.body,
                "guardianNames": [p for p in n.guardian_names.split(",") if p],
                "origin": n.origin,
            }
            for n in rows
            if _trip_window(trip, n.at)
        ]
    }


def _place_public(row: Place) -> dict:
    return {"id": row.id, "name": row.name, "lat": row.lat, "lon": row.lon, "radiusM": row.radius_m}


@app.get("/v1/devices/{device_id}/places")
def device_places(device_id: str, key: str = "", db: Session = Depends(get_db)):
    _check_device_key(key, device_id, db)
    ride = _ride_or_404(db, device_id)
    rows = db.scalars(select(Place).where(Place.ride_id == ride.id)).all()
    return {"places": [_place_public(row) for row in rows]}


def _check_device_key(key: str, device_id: str = "", db: Session | None = None) -> None:
    device_reg.verify_key(db, device_id, key)


def _ride_or_404(db: Session, device_id: str) -> Ride:
    ride = ride_for_device(db, device_id)
    if ride is None:
        raise HTTPException(404, "device not registered")
    return ride


@app.post("/v1/devices")
def register_device(body: DeviceIn, db: Session = Depends(get_db)):
    device, ride, media_key = device_reg.provision(
        db, operator_key=body.key, device_id=body.id, name=body.name
    )
    db.commit()
    return {
        "deviceId": device.id,
        "rideId": ride.id,
        "name": device.name,
        "mediaKey": media_key,
        "shareLink": ride.share_link,
    }


@app.get("/v1/devices/{device_id}/binding")
def device_binding(device_id: str, key: str = "", db: Session = Depends(get_db)):
    _check_device_key(key, device_id, db)
    device = device_reg.get_device(db, device_id)
    ride = ride_for_device(db, device_id)
    if device is None and ride is None:
        raise HTTPException(404, "device not registered")
    if device is None:
        return {"deviceId": device_id, "rideId": ride.id, "name": "", "status": "active", "shareLink": ride.share_link}
    return device_reg.public_binding(device, ride)


@app.post("/v1/devices/{device_id}/drivers")
def enroll_driver(device_id: str, body: DriverEnrollIn, db: Session = Depends(get_db)):
    """Bind a local roster id to a person. Faces stay on the Jetson."""
    if not device_reg._operator_ok(body.key):
        raise HTTPException(403, "bad operator key")
    if ride_for_device(db, device_id) is None and device_reg.get_device(db, device_id) is None:
        raise HTTPException(404, "device not registered")
    try:
        row, person = drivers.enroll(
            db, device_id, body.rosterKey, person_id=body.personId, name=body.name
        )
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    db.commit()
    return {"deviceId": row.device_id, "rosterKey": row.roster_key, "personId": person.id, "name": person.name}


@app.get("/v1/devices/{device_id}/drivers")
def list_drivers(device_id: str, key: str = "", db: Session = Depends(get_db)):
    _check_device_key(key, device_id, db)
    from .models import DriverEnrollment

    rows = db.scalars(select(DriverEnrollment).where(DriverEnrollment.device_id == device_id)).all()
    out = []
    for row in rows:
        person = people.get_person(db, row.person_id)
        out.append(
            {
                "rosterKey": row.roster_key,
                "personId": row.person_id,
                "name": person.name if person is not None else "",
            }
        )
    return {"drivers": out}


def _video_tracks(track: str | None) -> list[str]:
    wanted = (track or "all").strip().lower()
    if wanted in {"driver", "cabin"}:
        return [wanted]
    return ["driver", "cabin"]


def _stream_on(db: Session, ride_id: str, started_at: int | None, mode: str) -> bool:
    """The cab sends live video when a guardian is in Watch on this trip."""
    return mode != "dummy" and watch.wanted(db, ride_id, started_at) and sharing_on(db, ride_id)


def _trip_room(ride_id: str, started_at: int | None) -> str:
    return livekit_tokens.room_name(ride_id, started_at)


def _guardian_on_trip(request: Request, db: Session, key: str, kind: str = "") -> tuple[Person, Ride, Trip]:
    """A linked guardian on the open trip. ``kind`` watch or talk also checks what the passenger allowed."""
    person, ride, trip = _open(request, db, key, role=people.GUARDIAN, live=True)
    if kind:
        link = access.guardian_link(db, person, trip)
        allowed = link is not None and (link.can_watch if kind == "watch" else link.can_talk)
        if not allowed:
            raise HTTPException(403, f"{kind} is not allowed")
    return person, ride, trip


def _watching(request: Request, db: Session, key: str) -> Ride:
    """A guardian allowed to watch. Joining this trip is what turns the cameras on."""
    person, ride, trip = _guardian_on_trip(request, db, key, "watch")
    watch.join(db, ride.id, int(trip.started_at), person.id)
    db.commit()
    return ride


def media_mode(url: str) -> str:
    text = str(url or "")
    if text.startswith("dummy"):
        return "dummy"
    if text.startswith("local"):
        return "local"
    return "livekit"


@app.get("/v1/rides/{ride_id}/video")
def get_video(ride_id: str, request: Request, track: str = "all", db: Session = Depends(get_db)):
    """Watch. Returns a token for this trip's room. The cab publishes on its next poll."""
    _guardian, ride, trip = _guardian_on_trip(request, db, ride_id, "watch")
    started = int(trip.started_at)
    watch.join(db, ride.id, started, _guardian.id)
    db.commit()
    token, expires_at = livekit_tokens.viewer_token(ride.id, uuid.uuid4().hex[:10], started)
    mode = media_mode(settings.livekit_url)
    publish = _stream_on(db, ride.id, started, mode)
    media = describe_media(mode, publish)
    tracks = list(media["tracks"])
    if media["stream"] == "jpeg":
        wanted = set(_video_tracks(track))
        tracks = [name for name in tracks if name in wanted] or tracks
    return {
        "url": settings.livekit_url,
        "mode": mode,
        "stream": media["stream"],
        "token": token,
        "room": _trip_room(ride.id, started),
        "tracks": tracks,
        "video": media["video"],
        "audio": media["audio"],
        "expiresAt": expires_at,
        "publisherOnline": publisher_online(ride),
        "publish": publish,
        "publishTo": media["publishTo"],
        "preview": f"/v1/rides/{ride.id}/video/preview",
    }


@app.post("/v1/rides/{ride_id}/video/cancel")
def cancel_video(ride_id: str, request: Request, db: Session = Depends(get_db)):
    """This guardian stopped watching. The car keeps sending while someone else is still in."""
    person, ride, trip = _guardian_on_trip(request, db, ride_id)
    started = int(trip.started_at)
    watch.leave(db, ride.id, started, person.id)
    db.commit()
    still_on = _stream_on(db, ride.id, started, media_mode(settings.livekit_url))
    return {"ok": True, "publish": still_on, "room": _trip_room(ride.id, int(trip.started_at))}


@app.post("/v1/rides/{ride_id}/video/talk")
def start_talk(ride_id: str, request: Request, db: Session = Depends(get_db)):
    """Phone publishes one microphone track. The car plays it on the cabin speaker."""
    guardian, ride, trip = _guardian_on_trip(request, db, ride_id, "talk")
    if media_mode(settings.livekit_url) != "livekit":
        raise HTTPException(409, "talk needs a LiveKit room")
    opened = consent.live(ride.id, "talk")
    if opened and opened["guardianId"] != guardian.id:
        raise HTTPException(403, "cabin is already live")
    if opened is None:
        current = consent.pending(ride.id, "talk")
        if current is None or current["guardianId"] != guardian.id:
            consent.ask(ride.id, "talk", guardian.id, guardian.name)
            consent.audit(db, ride.id, guardian.id, "talk", "ask", guardian.id)
            db.commit()
        raise HTTPException(403, "waiting for the cabin")
    talk.note(ride.id)
    started = int(trip.started_at)
    token, expires_at = livekit_tokens.talker_token(ride.id, started)
    return {
        "url": settings.livekit_url,
        "token": token,
        "room": _trip_room(ride.id, started),
        "expiresAt": expires_at,
        "tracks": ["guardian-mic"],
    }


@app.post("/v1/rides/{ride_id}/video/talk/cancel")
def cancel_talk(ride_id: str, request: Request, db: Session = Depends(get_db)):
    _person, ride, trip = _guardian_on_trip(request, db, ride_id)
    talk.clear(ride.id)
    consent.clear(ride.id, "talk")
    return {"ok": True, "talk": False, "room": _trip_room(ride.id, int(trip.started_at))}


@app.post("/v1/rides/{ride_id}/recordings")
def start_guardian_recording(ride_id: str, request: Request, db: Session = Depends(get_db)):
    guardian, ride, _trip = _guardian_on_trip(request, db, ride_id, "watch")
    row = guardian_media.start_recording(db, ride, guardian.id)
    db.commit()
    return guardian_media.recording_public(row)


@app.post("/v1/rides/{ride_id}/recordings/{rec_id}/cancel")
def cancel_guardian_recording(ride_id: str, rec_id: str, request: Request, db: Session = Depends(get_db)):
    guardian, ride, _trip = _guardian_on_trip(request, db, ride_id)
    row = db.get(GuardianRecording, rec_id)
    if row is None or row.ride_id != ride.id or row.guardian_id != guardian.id:
        raise HTTPException(404, "recording not found")
    row = guardian_media.cancel_recording(db, ride.id, rec_id)
    db.commit()
    return guardian_media.recording_public(row)


@app.get("/v1/rides/{ride_id}/recordings")
def get_guardian_recordings(ride_id: str, request: Request, startedAt: int | None = None, db: Session = Depends(get_db)):
    guardian, ride, trip = _open(request, db, ride_id, startedAt, role=people.GUARDIAN)
    rows = [row for row in guardian_media.list_recordings(db, ride.id, guardian.id) if _trip_window(trip, row.started_at)]
    return {"recordings": [guardian_media.recording_public(row) for row in rows]}


@app.post("/v1/rides/{ride_id}/snapshots")
def take_guardian_snapshot(ride_id: str, body: SnapshotIn, request: Request, db: Session = Depends(get_db)):
    guardian, ride, _trip = _guardian_on_trip(request, db, ride_id, "watch")
    channel = clips.channel_name(body.channel)
    if not channel:
        raise HTTPException(400, "channel must be dms or cms")
    try:
        row = guardian_media.take_snapshot(db, ride, guardian.id, channel)
    except FileNotFoundError as exc:
        raise HTTPException(404, str(exc)) from exc
    db.commit()
    return guardian_media.snapshot_public(row)


@app.get("/v1/rides/{ride_id}/snapshots")
def get_guardian_snapshots(ride_id: str, request: Request, startedAt: int | None = None, db: Session = Depends(get_db)):
    guardian, ride, trip = _open(request, db, ride_id, startedAt, role=people.GUARDIAN)
    rows = [row for row in guardian_media.list_snapshots(db, ride.id, guardian.id) if _trip_window(trip, row.at)]
    return {"snapshots": [guardian_media.snapshot_public(row) for row in rows]}


@app.get("/v1/rides/{ride_id}/video/preview")
def video_preview(ride_id: str, request: Request, track: str = "driver", db: Session = Depends(get_db)):
    ride = _watching(request, db, ride_id)
    wanted = (track or "driver").strip().lower()
    if wanted not in {"driver", "cabin"}:
        raise HTTPException(400, "track must be driver or cabin")
    row = preview.get(ride.id, wanted)
    if row is None:
        raise HTTPException(404, "no frame yet")
    return Response(content=row["image"], media_type=row["mime"])


@app.post("/v1/devices/{device_id}/media-token")
def media_token(device_id: str, body: MediaTokenIn, db: Session = Depends(get_db)):
    _check_device_key(body.key, device_id, db)
    ride = _ride_or_404(db, device_id)
    touch_publisher(ride)
    db.commit()
    trip = access.active_trip(db, ride.id)
    started = int(trip.started_at) if trip is not None else None
    mode = media_mode(settings.livekit_url)
    publish = trip is not None and _stream_on(db, ride.id, started, mode)
    token, expires_at = livekit_tokens.publisher_token(ride.id, device_id, can_publish=publish, started_at=started)
    media = describe_media(mode, publish)
    talking = (
        trip is not None
        and talk.wanted(ride.id)
        and consent.live(ride.id, "talk") is not None
        and sharing_on(db, ride.id)
        and mode == "livekit"
    )
    speaker_token = ""
    if talking:
        speaker_token, _expires = livekit_tokens.speaker_token(ride.id, device_id, started)
    return {
        "url": settings.livekit_url,
        "mode": mode,
        "stream": media["stream"],
        "token": token,
        "room": _trip_room(ride.id, started),
        "identity": f"camera-{device_id}",
        "tracks": media["tracks"],
        "video": media["video"],
        "audio": media["audio"],
        "expiresAt": expires_at,
        "publish": publish,
        "publishTo": media["publishTo"],
        "talk": talking,
        "speakerToken": speaker_token,
        "talkRequest": _request_public(consent.pending(ride.id, "talk")),
        **guardian_media.recording_command(db, ride.id),
    }


def _request_public(row: dict | None) -> dict | None:
    if not row:
        return None
    return {"guardianId": row["guardianId"], "name": row["name"], "kind": row["kind"]}


@app.post("/v1/devices/{device_id}/consent")
def cabin_consent(device_id: str, body: ConsentIn, db: Session = Depends(get_db)):
    _check_device_key(body.key, device_id, db)
    kind = (body.kind or "").strip().lower()
    decision = (body.decision or "").strip().lower()
    if kind != "talk" or decision not in {"accept", "deny"}:
        raise HTTPException(400, "kind must be talk and decision must be accept or deny")
    ride = _ride_or_404(db, device_id)
    if decision == "accept":
        row = consent.accept(ride.id, kind)
    else:
        row = consent.deny(ride.id, kind)
    if row is None:
        raise HTTPException(409, "nothing is waiting")
    consent.audit(db, ride.id, row["guardianId"], kind, decision, "cabin")
    if decision == "accept":
        talk.note(ride.id)
    else:
        talk.clear(ride.id)
    db.commit()
    accepted = db.scalars(
        select(AccessAudit).where(AccessAudit.ride_id == ride.id, AccessAudit.action == "accept")
    ).all()
    return {"ok": True, "kind": kind, "decision": decision, "accepted": len(accepted)}


@app.post("/v1/devices/{device_id}/video/frame")
def video_frame(device_id: str, body: VideoFrameIn, db: Session = Depends(get_db)):
    import base64

    _check_device_key(body.key, device_id, db)
    track = (body.track or "driver").strip().lower()
    if track not in {"driver", "cabin"}:
        raise HTTPException(400, "track must be driver or cabin")
    try:
        raw = base64.b64decode(body.image_b64, validate=False)
    except Exception as exc:
        raise HTTPException(400, "invalid image") from exc
    if len(raw) < 32 or len(raw) > 400_000:
        raise HTTPException(400, "image size not allowed")
    ride = _ride_or_404(db, device_id)
    touch_publisher(ride)
    channel = clips.channel_name(track)
    live = clips.save_live(db, ride, channel, raw, body.at)
    db.commit()
    preview.put(ride.id, track, raw, body.mime or "image/jpeg")
    return {"ok": True, "track": track, "channel": channel, "at": live.at, "bytes": len(raw), "rideId": ride.id}


@app.post("/v1/devices/{device_id}/video/live")
def video_live(device_id: str, body: VideoLiveIn, db: Session = Depends(get_db)):
    """Local-mode fallback only: one JPEG plus a PCM chunk. Live watch uses LiveKit."""
    import base64

    _check_device_key(body.key, device_id, db)
    try:
        raw = base64.b64decode(body.image_b64, validate=False)
        audio = base64.b64decode(body.audio_b64, validate=False) if body.audio_b64 else b""
    except Exception as exc:
        raise HTTPException(400, "invalid payload") from exc
    if len(raw) < 32 or len(raw) > 800_000:
        raise HTTPException(400, "image size not allowed")
    if len(audio) > 200_000:
        raise HTTPException(400, "audio size not allowed")
    ride = _ride_or_404(db, device_id)
    touch_publisher(ride)
    db.commit()
    preview.put_stream(ride.id, raw, audio, body.samples, body.rate, body.width, body.height)
    return {"ok": True, "rideId": ride.id, "width": body.width, "height": body.height, "samples": body.samples}


@app.get("/v1/rides/{ride_id}/video/live")
def video_live_state(ride_id: str, request: Request, db: Session = Depends(get_db)):
    import base64

    ride = _watching(request, db, ride_id)
    row = preview.stream(ride.id)
    if row is None:
        raise HTTPException(404, "no live stream yet")
    return {
        "at": row["at"],
        "seq": row["seq"],
        "width": row["width"],
        "height": row["height"],
        "samples": row["samples"],
        "rate": row["rate"],
        "image_b64": base64.b64encode(row["image"]).decode(),
        "audio_b64": base64.b64encode(row["audio"]).decode(),
    }


def _live_frame_row(request: Request, db: Session, ride_id: str, channel: str) -> LiveFrame:
    _person, ride, _trip = _guardian_on_trip(request, db, ride_id)
    name = clips.channel_name(channel)
    if not name:
        raise HTTPException(400, "channel must be dms or cms")
    row = db.scalars(select(LiveFrame).where(LiveFrame.ride_id == ride.id, LiveFrame.channel == name)).first()
    if row is None:
        raise HTTPException(404, "no frame yet")
    return row


@app.get("/v1/rides/{ride_id}/frames/live")
def live_frame(ride_id: str, request: Request, channel: str = "dms", db: Session = Depends(get_db)):
    return clips.live_public(_live_frame_row(request, db, ride_id, channel))


@app.get("/v1/rides/{ride_id}/frames/live/image")
def live_frame_image(ride_id: str, request: Request, channel: str = "dms", db: Session = Depends(get_db)):
    return Response(content=clips.read_live(_live_frame_row(request, db, ride_id, channel)), media_type="image/jpeg")


@app.post("/v1/devices/{device_id}/clips")
def upload_clip(device_id: str, body: ClipIn, db: Session = Depends(get_db)):
    import base64

    _check_device_key(body.key, device_id, db)
    channel = clips.channel_name(body.channel)
    if not channel:
        raise HTTPException(400, "channel must be dms or cms")
    if len(body.frames) > 24:
        raise HTTPException(400, "send at most 24 frames")
    decoded = []
    for frame in body.frames:
        try:
            raw = base64.b64decode(frame.image_b64, validate=False)
        except Exception as exc:
            raise HTTPException(400, "invalid image") from exc
        if len(raw) < 32 or len(raw) > 400_000:
            raise HTTPException(400, "image size not allowed")
        decoded.append((int(frame.at), raw))
    video = b""
    if body.video_b64:
        try:
            video = base64.b64decode(body.video_b64, validate=False)
        except Exception as exc:
            raise HTTPException(400, "invalid video") from exc
        if len(video) < 32 or len(video) > 8_000_000:
            raise HTTPException(400, "video size not allowed")
    if not decoded and not video:
        raise HTTPException(400, "send a video or 1 to 24 frames")
    ride = _ride_or_404(db, device_id)
    try:
        row = clips.save_clip(db, ride, channel, decoded, body.alert_id, video, body.start_at, body.end_at)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    db.commit()
    return clips.clip_public(row)


@app.post("/v1/devices/{device_id}/recordings/{rec_id}")
def upload_guardian_recording(device_id: str, rec_id: str, body: RecordingUploadIn, db: Session = Depends(get_db)):
    import base64

    _check_device_key(body.key, device_id, db)
    try:
        video = base64.b64decode(body.video_b64, validate=False)
    except Exception as exc:
        raise HTTPException(400, "invalid video") from exc
    if len(video) < 32 or len(video) > 32_000_000:
        raise HTTPException(400, "video size not allowed")
    ride = _ride_or_404(db, device_id)
    try:
        row = guardian_media.save_recording_video(db, ride, rec_id, video)
    except LookupError as exc:
        raise HTTPException(404, str(exc)) from exc
    db.commit()
    return guardian_media.recording_public(row)


def _clip_for(request: Request, db: Session, clip_id: str) -> MediaClip:
    row = db.get(MediaClip, clip_id)
    if row is None or clips.clip_expired(row) or not row.trip_started_at:
        raise HTTPException(404, "clip not found")
    _open(request, db, row.ride_id, int(row.trip_started_at))
    return row


@app.get("/v1/rides/{ride_id}/clips/{clip_id}")
def get_clip(ride_id: str, clip_id: str, request: Request, db: Session = Depends(get_db)):
    row = _clip_for(request, db, clip_id)
    ride, _focus = resolve_ride(db, ride_id)
    if ride is None or row.ride_id != ride.id:
        raise HTTPException(404, "clip not found")
    return clips.clip_public(row)


@app.get("/v1/media/{clip_id}/{name}")
def media_file(clip_id: str, name: str, request: Request, db: Session = Depends(get_db)):
    row = _clip_for(request, db, clip_id)
    path = clips.clip_file(row, name)
    if path is None:
        raise HTTPException(404, "file not found")
    media_type = "video/mp4" if path.suffix.lower() == ".mp4" else "image/jpeg"
    return Response(content=path.read_bytes(), media_type=media_type)


@app.get("/v1/media/recordings/{rec_id}/clip.mp4")
def guardian_recording_file(rec_id: str, request: Request, db: Session = Depends(get_db)):
    row = db.get(GuardianRecording, rec_id)
    path = guardian_media.recording_file(db, rec_id)
    if row is None or path is None or row.guardian_id != _me(request, db).id:
        raise HTTPException(404, "recording not found")
    return Response(content=path.read_bytes(), media_type="video/mp4")


@app.get("/v1/media/snapshots/{snap_id}/snap.jpg")
def guardian_snapshot_file(snap_id: str, request: Request, db: Session = Depends(get_db)):
    found = guardian_media.snapshot_file(db, snap_id)
    if found is None or found[0].guardian_id != _me(request, db).id:
        raise HTTPException(404, "snapshot not found")
    return Response(content=found[1].read_bytes(), media_type="image/jpeg")


@app.post("/v1/devices/{device_id}/push-token")
def push_token(device_id: str, body: PushIn, request: Request, db: Session = Depends(get_db)):
    """``device_id`` here is the signed-in person id."""
    auth.require_self(request, device_id)
    person = _me(request, db)
    person.push_token = body.token
    db.commit()
    return {"ok": True}


def _socket_room(key: str, token: str) -> tuple[str | None, int]:
    """(ride id, close code). Only someone on the open trip may listen to the car."""
    try:
        person_id = auth.person_id_from_token(token) if token else ""
    except auth.jwt.PyJWTError:
        return None, 1008
    with SessionLocal() as db:
        person = people.get_person(db, person_id)
        ride, _focus = resolve_ride(db, key)
        if person is None or ride is None:
            return None, 1008
        trip = access.trip_on_ride(db, person, ride)
        if trip is None:
            return None, 1008
        if trip.status != "active":
            return None, 4410
        return ride.id, 0


@app.websocket("/v1/rides/{ride_id}/live")
async def live(ride_id: str, ws: WebSocket):
    token = ws.query_params.get("token") or auth.bearer_token(ws.headers.get("authorization"))
    room, code = _socket_room(ride_id, token)
    if room is None:
        await ws.close(code=code)
        return
    await hub.join(room, ws)
    try:
        while True:
            await ws.receive_text()
    except WebSocketDisconnect:
        hub.leave(room, ws)
