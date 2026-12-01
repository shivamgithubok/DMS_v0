from __future__ import annotations

import json
import time
import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from .config import settings
from .mapping import audience_for, is_auto_sos, kind_for, seats_from_cms, severity_for, title_for
from .devices import ride_for_registered_device, touch_device
from .hub import hub
from .models import Alert, HeldEvent, MediaClip, Notice, Ride, Trip, TripPoint, utcnow


def ride_for_device(db: Session, device_id: str) -> Ride | None:
    """Resolve a registered board. An unknown id is not attached to ride-1842."""
    ident = str(device_id or "").strip()
    if not ident:
        return None
    ride = ride_for_registered_device(db, ident)
    if ride is None:
        return None
    if ident and not ride.device_id:
        ride.device_id = ident
    touch_device(db, ident)
    return ride


_AUDIO_TYPES = {"SCREAM", "ALTERCATION", "ABUSIVE_LANGUAGE"}
# These stay one event each. A seat change can happen again as soon as the seat changes back.
_SINGLE_TYPES = {"SOS", "ARRIVED", "UNEXPECTED_STOP", "OCCUPANCY_CHANGE"}


def repeat_window_ms(orin_type: str) -> int | None:
    """A second copy inside this window updates the open episode instead of paging again."""
    name = str(orin_type or "").upper()
    if name in _SINGLE_TYPES:
        return None
    if name in _AUDIO_TYPES:
        return 20_000
    return 30_000


def _seat_key(reason: str) -> str:
    return str(reason or "").split(":", 1)[0]


def find_open_episode(db: Session, ride_id: str, orin_type: str, channel: str,
                      trip_started_at: int | None, at_ms: int, reason: str) -> Alert | None:
    window = repeat_window_ms(orin_type)
    if window is None:
        return None
    stmt = select(Alert).where(
        Alert.ride_id == ride_id,
        Alert.orin_type == orin_type,
        Alert.channel == (channel or ""),
        Alert.at >= int(at_ms) - window,
    )
    if trip_started_at:
        stmt = stmt.where(Alert.trip_started_at == int(trip_started_at))
    else:
        stmt = stmt.where(Alert.trip_started_at.is_(None))
    rows = list(db.scalars(stmt.order_by(Alert.at.desc())).all())
    if str(orin_type or "").upper() == "OBJECT_ON_SEAT":
        seat = _seat_key(reason)
        rows = [row for row in rows if _seat_key(row.location_label) == seat]
    return rows[0] if rows else None


def active_trip_for(db: Session, ride_id: str) -> Trip | None:
    return db.scalars(
        select(Trip).where(Trip.ride_id == ride_id, Trip.status == "active").order_by(Trip.started_at.desc())
    ).first()


def trip_claimed(db: Session, trip: Trip | None) -> bool:
    """A passenger has claimed this trip with the cabin code."""
    if trip is None:
        return False
    from .occupants import passenger_ids

    return bool(passenger_ids(db, trip))


def hold_event(db: Session, trip: Trip, kind: str, body: dict, replace_channel: str = "") -> None:
    """Keep one trip event off the trip record until someone claims it."""
    if replace_channel:
        for old in db.scalars(
            select(HeldEvent).where(
                HeldEvent.ride_id == trip.ride_id,
                HeldEvent.started_at == trip.started_at,
                HeldEvent.kind == kind,
            )
        ).all():
            try:
                saved = json.loads(old.body or "{}")
            except json.JSONDecodeError:
                saved = {}
            if str(saved.get("channel") or "") == replace_channel:
                db.delete(old)
    if kind == "alert":
        alert_id = str(body.get("id") or "")
        if alert_id:
            for old in db.scalars(
                select(HeldEvent).where(
                    HeldEvent.ride_id == trip.ride_id,
                    HeldEvent.started_at == trip.started_at,
                    HeldEvent.kind == "alert",
                )
            ).all():
                try:
                    saved = json.loads(old.body or "{}")
                except json.JSONDecodeError:
                    saved = {}
                if str(saved.get("id") or "") == alert_id:
                    return
    db.add(HeldEvent(
        ride_id=trip.ride_id,
        started_at=int(trip.started_at),
        kind=kind,
        body=json.dumps(body),
    ))


def drop_held(db: Session, ride_id: str, started_at: int) -> None:
    """Nobody claimed this trip. The held events are not part of any journey."""
    for row in db.scalars(
        select(HeldEvent).where(HeldEvent.ride_id == ride_id, HeldEvent.started_at == int(started_at))
    ).all():
        db.delete(row)


def accept_vehicle_alert(db: Session, ride: Ride, body: dict) -> tuple[Alert | None, bool]:
    """Store an alert, or hold it until the trip is claimed.

    Returns ``(row, held)``. SOS is stored immediately. A ride with no open trip
    is stored too, because there is no claim that can release it later.
    """
    trip = active_trip_for(db, ride.id)
    orin_type = str(body.get("type") or "")
    if trip is not None and orin_type.upper() != "SOS" and not trip_claimed(db, trip):
        hold_event(db, trip, "alert", body)
        return None, True
    return alert_row(db, ride, body, origin="vehicle"), False


def release_held(db: Session, trip: Trip) -> list[Alert]:
    """Move everything buffered for this trip onto the trip. The caller pages and broadcasts."""
    ride = db.get(Ride, trip.ride_id)
    if ride is None:
        return []
    rows = list(db.scalars(
        select(HeldEvent).where(
            HeldEvent.ride_id == trip.ride_id,
            HeldEvent.started_at == int(trip.started_at),
        ).order_by(HeldEvent.pk.asc())
    ).all())
    released: list[Alert] = []
    for event in rows:
        try:
            body = json.loads(event.body or "{}")
        except json.JSONDecodeError:
            body = {}
        if event.kind == "alert" and isinstance(body, dict):
            row = alert_row(db, ride, body, origin="vehicle")
            if row is not None:
                released.append(row)
        elif event.kind == "analysis" and isinstance(body, dict):
            _merge_analysis(ride, str(body.get("channel") or ""), body.get("side") if isinstance(body.get("side"), dict) else {})
        elif event.kind == "point" and isinstance(body, dict):
            _add_point(db, trip, ride, float(body.get("lat") or 0), float(body.get("lon") or 0), int(body.get("at") or 0), str(body.get("fix") or "live"))
        db.delete(event)
    return released


def _merge_analysis(ride: Ride, channel: str, side: dict) -> None:
    if channel not in {"dms", "cms"} or not side:
        return
    try:
        data = json.loads(ride.analysis_json or "{}")
    except json.JSONDecodeError:
        data = {}
    if not isinstance(data, dict):
        data = {}
    data[channel] = side
    data["updatedAt"] = side.get("at")
    ride.analysis_json = json.dumps(data)
    ride.updated_at = utcnow()


def _add_point(db: Session, trip: Trip, ride: Ride, lat: float, lon: float, at_ms: int, fix: str) -> None:
    last = db.scalars(
        select(TripPoint).where(TripPoint.ride_id == ride.id, TripPoint.started_at == trip.started_at).order_by(TripPoint.at.desc())
    ).first()
    moved = last is None or abs(last.lat - lat) > 1e-5 or abs(last.lon - lon) > 1e-5
    if moved and (last is None or at_ms > last.at):
        db.add(TripPoint(ride_id=ride.id, started_at=trip.started_at, at=at_ms, lat=lat, lon=lon, fix=fix or "live"))


def alert_row(db: Session, ride: Ride, body: dict, origin: str = "vehicle") -> Alert | None:
    alert_id = str(body.get("id") or uuid.uuid4().hex)
    if db.scalars(select(Alert).where(Alert.id == alert_id)).first():
        return None
    orin_type = str(body.get("type") or "")
    kind = str(body.get("kind") or "") or kind_for(orin_type)
    if is_auto_sos(orin_type) or orin_type.upper() == "SOS":
        kind = "sos"
    at = int(body.get("epoch_ms") or body.get("at") or int(time.time() * 1000))
    coord = body.get("coordinate") if isinstance(body.get("coordinate"), dict) else {}
    lat = _number(coord.get("latitude"), _number(body.get("lat"), ride.lat))
    lon = _number(coord.get("longitude"), _number(body.get("lon"), ride.lon))
    conf_raw = body.get("confidence")
    try:
        confidence = float(conf_raw) if conf_raw is not None else None
    except (TypeError, ValueError):
        confidence = None
    channel = str(body.get("channel") or "").strip().lower()
    if channel not in {"dms", "cms"}:
        channel = "cms" if kind in {"seat_occupancy", "suspicious_activity"} else "dms"
        if kind == "sos":
            channel = "dms"
    active = db.scalars(
        select(Trip).where(Trip.ride_id == ride.id, Trip.status == "active").order_by(Trip.started_at.desc())
    ).first()
    trip_started = active.started_at if active is not None else None
    prior = find_open_episode(db, ride.id, orin_type, channel, trip_started, at, str(body.get("locationLabel") or body.get("reason") or ""))
    if prior is not None:
        detail = str(body.get("description") or body.get("detail") or "")
        if detail:
            prior.detail = detail
        if confidence is not None and (prior.confidence is None or confidence >= prior.confidence):
            prior.confidence = confidence
        return None
    row = Alert(
        id=alert_id,
        ride_id=ride.id,
        kind=kind,
        orin_type=orin_type,
        severity=severity_for(kind, body.get("severity")),
        title=title_for(kind, str(body.get("title") or "")),
        detail=str(body.get("description") or body.get("detail") or ""),
        at=at,
        location_label=str(body.get("locationLabel") or body.get("reason") or ""),
        lat=lat,
        lon=lon,
        origin=origin,
        evidence_id=str(body.get("id") or "") if body.get("snapshot_path") or body.get("audio_path") else "",
        channel=channel,
        confidence=confidence,
    )
    if active is not None:
        row.trip_started_at = active.started_at
    db.add(row)
    if kind == "sos":
        ride.safety_status = "emergency"
        ride.score = max(8, ride.score - 20)
    elif row.severity in {"high", "critical"} and ride.safety_status != "emergency":
        ride.safety_status = "caution"
        ride.score = max(46, ride.score - 8)
    if kind == "drowsiness":
        ride.driver_state = "drowsy"
    elif kind == "distraction":
        ride.driver_state = "distracted"
    ride.updated_at = utcnow()
    clip = db.scalars(
        select(MediaClip).where(MediaClip.alert_id == alert_id, MediaClip.ride_id == ride.id)
    ).first()
    if clip is not None:
        row.clip_id = clip.id
    write_story(row, clip)
    return row


def apply_status(db: Session, topic: str, body: dict) -> Ride | None:
    device_id = str(body.get("device_id") or "").strip()
    ride = ride_for_device(db, device_id)
    if ride is None:
        return None
    ride.device_state = str(body.get("state") or "online")
    ride.updated_at = utcnow()
    if topic.endswith("/status") and "cms/" in topic:
        seats = seats_from_cms(body.get("seats"))
        if seats:
            ride.cabin_json = json.dumps(seats)
    if body.get("type") == "DRIVER_ABSENT" or body.get("reason") == "no_face":
        ride.driver_state = "unavailable"
    if topic.startswith("dms/"):
        gps = body.get("gps") if isinstance(body.get("gps"), dict) else None
        if gps and gps.get("available") and gps.get("lat") is not None and gps.get("lon") is not None:
            record_point(db, ride, float(gps["lat"]), float(gps["lon"]), int(gps.get("at") or time.time() * 1000), str(gps.get("fix") or "fixed"))
        if str(body.get("state") or "") == "offline":
            close_open_trips(db, ride.id, int(time.time() * 1000))
        from .drivers import apply_report

        active = db.scalars(
            select(Trip).where(Trip.ride_id == ride.id, Trip.status == "active").order_by(Trip.started_at.desc())
        ).first()
        apply_report(db, ride, active, body)
    return ride


def apply_trips(db: Session, topic: str, body: dict) -> Ride | None:
    """Keep each Jetson trip. Same ride id, different started_at. Points are not deleted for other trips."""
    parts = topic.split("/")
    device_id = str(body.get("deviceId") or body.get("device_id") or (parts[1] if len(parts) >= 3 else ""))
    ride = ride_for_device(db, device_id)
    if ride is None:
        return None
    incoming = []
    for item in body.get("trips") or []:
        if isinstance(item, dict) and item.get("startedAt"):
            incoming.append(item)
    last = body.get("lastTrip") if isinstance(body.get("lastTrip"), dict) else None
    if last and last.get("startedAt"):
        merged = {int(item["startedAt"]): item for item in incoming}
        started = int(last["startedAt"])
        merged[started] = {**merged.get(started, {}), **last}
        incoming = list(merged.values())
    active_starts = set()
    for item in incoming:
        trip = _upsert_trip(db, ride, item)
        if trip.status == "active":
            active_starts.add(trip.started_at)
        path = item.get("path")
        if isinstance(path, list) and path and trip_claimed(db, trip):
            _replace_path(db, trip, path)
        from .drivers import apply_report

        apply_report(db, ride, trip, item)
        if last and int(last.get("startedAt") or 0) == trip.started_at:
            apply_report(db, ride, trip, last)
        if trip.status == "active":
            apply_report(db, ride, trip, body)
    if active_starts:
        now = int(time.time() * 1000)
        for other in db.scalars(select(Trip).where(Trip.ride_id == ride.id, Trip.status == "active")).all():
            if other.started_at not in active_starts:
                end_trip(other, now)
    _pin_ride(ride, last or (incoming[0] if incoming else None))
    return ride


def apply_analysis(db: Session, topic: str, body: dict) -> tuple[Ride, str, dict] | tuple[None, None, None]:
    device_id = str(body.get("device_id") or "").strip()
    ride = ride_for_device(db, device_id)
    if ride is None:
        return None, None, None
    prefix = str(topic).split("/")[0] if topic else ""
    channel = str(body.get("channel") or prefix).strip().lower()
    if channel not in {"dms", "cms"}:
        channel = "cms" if prefix == "cms" else "dms"
    at = int(body.get("at") or body.get("epoch_ms") or int(time.time() * 1000))
    side = {
        "scene": str(body.get("scene") or ""),
        "description": str(body.get("description") or ""),
        "hazards": list(body.get("hazards") or []),
        "confidence": body.get("confidence") if body.get("confidence") is not None else 0.0,
        "suppressed": list(body.get("suppressed") or []),
        "observations": body.get("observations") if isinstance(body.get("observations"), dict) else {},
        "at": at,
    }
    active = active_trip_for(db, ride.id)
    if active is not None and not trip_claimed(db, active):
        hold_event(db, active, "analysis", {"channel": channel, "side": side}, replace_channel=channel)
        return ride, channel, None
    _merge_analysis(ride, channel, side)
    return ride, channel, side


def analysis_public(ride: Ride, channel: str | None = None) -> dict:
    try:
        data = json.loads(ride.analysis_json or "{}")
    except json.JSONDecodeError:
        data = {}
    if not isinstance(data, dict):
        data = {}
    out = {
        "deviceId": ride.device_id,
        "updatedAt": data.get("updatedAt"),
    }
    if channel == "dms":
        out["dms"] = data.get("dms")
        return out
    if channel == "cms":
        out["cms"] = data.get("cms")
        return out
    out["dms"] = data.get("dms")
    out["cms"] = data.get("cms")
    return out


def alert_channel(row: Alert) -> str:
    if row.channel in {"dms", "cms"}:
        return row.channel
    if row.kind in {"seat_occupancy", "suspicious_activity"}:
        return "cms"
    return "dms"


def raise_sos(db: Session, ride: Ride, trip: Trip, by_name: str, lat: float | None, lon: float | None) -> tuple[Ride, Alert, list[str]]:
    from .access import notify_guardians
    from .occupants import passenger_label

    if lat is not None:
        ride.lat = lat
    if lon is not None:
        ride.lon = lon
    who = by_name or passenger_label(db, trip) or "A passenger"
    body = {
        "id": f"sos-{uuid.uuid4().hex[:12]}",
        "kind": "sos",
        "type": "SOS",
        "severity": "critical",
        "description": f"{who} raised SOS.",
        "epoch_ms": int(time.time() * 1000),
        "coordinate": {"latitude": lat, "longitude": lon},
    }
    row = alert_row(db, ride, body, origin="device")
    assert row is not None
    names = [person.name or person.phone for person in notify_guardians(db, trip)]
    now = int(time.time() * 1000)
    db.add(
        Notice(
            id=f"notice-{uuid.uuid4().hex[:10]}",
            ride_id=ride.id,
            at=now,
            title="SOS sent",
            body=f"Notified {', '.join(names) or 'nobody sharing'}.",
            guardian_names=",".join(names),
            origin="device",
        )
    )
    return ride, row, names


def alert_public(row: Alert) -> dict:
    return {
        "id": row.id,
        "tripId": row.ride_id,
        "kind": row.kind,
        "orinType": row.orin_type or None,
        "channel": alert_channel(row),
        "severity": row.severity,
        "title": row.title,
        "detail": row.detail,
        "at": row.at,
        "locationLabel": row.location_label,
        "coordinate": {"latitude": row.lat, "longitude": row.lon},
        "acknowledged": row.acknowledged,
        "evidenceId": row.evidence_id or None,
        "origin": row.origin,
        "confidence": row.confidence,
        "clipId": row.clip_id or None,
        "tripStartedAt": row.trip_started_at,
        "audience": audience_for(row.orin_type or "", row.kind),
        "story": row.story or "",
    }


_STORY_LABEL = {
    "DROWSINESS": "Drowsiness",
    "DRIVER_ABSENT": "The driver was not visible",
    "SCREAM": "A scream",
    "ALTERCATION": "An altercation",
    "CHILD_PRESENT": "A child was visible with no adult",
    "SOS": "An SOS",
    "CAMERA_BLOCKED": "The camera was covered",
    "ARRIVED": "Arrival",
    "UNEXPECTED_STOP": "An unexpected stop",
    "PHONE_USAGE": "Phone use",
    "DISTRACTION": "A glance off the road",
    "SMOKING": "Smoking",
    "DRINKING": "Drinking",
    "SEATBELT_OFF": "The seatbelt was off",
    "OCCUPANCY_CHANGE": "The occupancy changed",
    "VLM_ALERT": "A cabin note",
    "ABUSIVE_LANGUAGE": "Abusive language",
    "OBJECT_ON_SEAT": "An object on a seat",
    "PASSENGER_AGGRESSIVE": "An aggressive passenger",
}


def story_text(row: Alert, clip: MediaClip | None = None) -> str:
    """One sentence from this alert only. A missing clip says it is still on the way."""
    label = _STORY_LABEL.get(str(row.orin_type or "").upper(), "An alert")
    parts = [f"{label} was recorded"]
    if clip is not None and clip.end_at and clip.start_at and int(clip.end_at) > int(clip.start_at):
        seconds = max(1, round((int(clip.end_at) - int(clip.start_at)) / 1000))
        parts.append(f"for {seconds} seconds")
    if row.confidence is not None:
        parts.append(f"at {round(float(row.confidence) * 100)}% confidence")
    if row.lat is not None and row.lon is not None:
        parts.append(f"near {float(row.lat):.5f}, {float(row.lon):.5f}")
    sentence = " ".join(parts) + "."
    if not (row.clip_id or ""):
        sentence += " The clip is on the way."
    return sentence


def write_story(row: Alert, clip: MediaClip | None = None) -> None:
    row.story = story_text(row, clip)


def stamp_link(trip: Trip, now_ms: int | None = None) -> None:
    """The shared link dies at ended_at plus the grace period. An open trip stays valid."""
    if trip is None or ((trip.status or "") == "active" and trip.ended_at is None):
        return
    if trip.link_expires_at:
        return
    end = int(trip.ended_at or now_ms or int(time.time() * 1000))
    trip.ended_at = trip.ended_at or end
    trip.link_expires_at = end + int(settings.link_grace_s) * 1000


def link_expired(trip: Trip | None, now_ms: int | None = None) -> bool:
    if trip is None or ((trip.status or "") == "active" and trip.ended_at is None):
        return False
    now = int(now_ms if now_ms is not None else time.time() * 1000)
    if trip.link_expires_at:
        return now >= int(trip.link_expires_at)
    return now >= int(trip.ended_at or 0) + int(settings.link_grace_s) * 1000


def record_point(db: Session, ride: Ride, lat: float, lon: float, at_ms: int, fix: str = "live") -> Trip | None:
    """Append a live fix. A fixed bench pin is not a route and does not open a trip."""
    if str(fix or "") != "live":
        return db.scalars(
            select(Trip).where(Trip.ride_id == ride.id, Trip.status == "active").order_by(Trip.started_at.desc())
        ).first()
    trip = db.scalars(
        select(Trip).where(Trip.ride_id == ride.id, Trip.status == "active").order_by(Trip.started_at.desc())
    ).first()
    if trip is None:
        trip = Trip(
            ride_id=ride.id,
            started_at=at_ms,
            status="active",
            device_id=ride.device_id or settings.default_device_id,
            safety_status=ride.safety_status or "safe",
            score=ride.score if ride.score is not None else 98,
            alert_count=0,
        )
        db.add(trip)
        db.flush()
    last = db.scalars(
        select(TripPoint).where(TripPoint.ride_id == ride.id, TripPoint.started_at == trip.started_at).order_by(TripPoint.at.desc())
    ).first()
    moved = last is None or abs(last.lat - lat) > 1e-5 or abs(last.lon - lon) > 1e-5
    if moved and (last is None or at_ms > last.at):
        if trip_claimed(db, trip):
            _add_point(db, trip, ride, lat, lon, at_ms, fix or "live")
        else:
            hold_event(db, trip, "point", {"lat": lat, "lon": lon, "at": at_ms, "fix": fix or "live"})
    if trip.start_lat is None:
        trip.start_lat = lat
        trip.start_lon = lon
    trip.end_lat = lat
    trip.end_lon = lon
    ride.lat = lat
    ride.lon = lon
    ride.updated_at = utcnow()
    return trip


def close_open_trips(db: Session, ride_id: str, now_ms: int) -> None:
    for trip in db.scalars(select(Trip).where(Trip.ride_id == ride_id, Trip.status == "active")).all():
        end_trip(trip, now_ms)


def end_trip(trip: Trip, now_ms: int) -> None:
    """The cabin code dies with the trip. Live sockets reconnect and are checked again."""
    trip.status = "ended"
    trip.ended_at = trip.ended_at or now_ms
    trip.claim_code = None
    stamp_link(trip, now_ms)
    from sqlalchemy.orm import object_session

    from . import consent, watch

    consent.clear(trip.ride_id)
    session = object_session(trip)
    if session is not None:
        drop_held(session, trip.ride_id, int(trip.started_at))
        watch.clear(session, trip.ride_id, int(trip.started_at))
    hub.close_ride(trip.ride_id)


def open_device_trip(db: Session, ride: Ride, device_id: str, started_at: int, public_id: str = "") -> Trip:
    """End whatever is open on this ride, then store this Jetson session as the active trip."""
    started = int(started_at)
    close_open_trips(db, ride.id, started)
    trip = db.scalars(select(Trip).where(Trip.ride_id == ride.id, Trip.started_at == started)).first()
    if trip is None:
        trip = Trip(
            ride_id=ride.id,
            started_at=started,
            device_id=device_id,
            public_id=(public_id or "").strip() or ("trip-" + uuid.uuid4().hex[:12]),
            status="active",
            safety_status=ride.safety_status or "safe",
            score=ride.score if ride.score is not None else 98,
            alert_count=0,
        )
        db.add(trip)
        db.flush()
    trip.status = "active"
    trip.ended_at = None
    trip.device_id = device_id or trip.device_id or ride.device_id or ""
    if (public_id or "").strip():
        trip.public_id = public_id.strip()
    from .occupants import ensure_claim_code

    ensure_claim_code(db, trip)
    return trip


def trip_route(db: Session, ride_id: str, started_at: int | None = None) -> tuple[Trip | None, list[TripPoint]]:
    if started_at:
        trip = db.scalars(select(Trip).where(Trip.ride_id == ride_id, Trip.started_at == started_at)).first()
    else:
        rows = db.scalars(select(Trip).where(Trip.ride_id == ride_id).order_by(Trip.started_at.desc())).all()
        trip = next((row for row in rows if (row.status or "") == "active"), None)
        if trip is None:
            trip = rows[0] if rows else None
    if trip is None:
        return None, []
    points = db.scalars(
        select(TripPoint).where(TripPoint.ride_id == ride_id, TripPoint.started_at == trip.started_at).order_by(TripPoint.at)
    ).all()
    return trip, list(points)


def alerts_for_window(db: Session, ride_id: str, started_at: int, ended_at: int | None) -> list[Alert]:
    start = int(started_at)
    end = int(ended_at) if ended_at else None
    rows = db.scalars(select(Alert).where(Alert.ride_id == ride_id)).all()
    kept = []
    for row in rows:
        at = int(row.at or 0)
        if at < start:
            continue
        if end is not None and at > end:
            continue
        kept.append(row)
    kept.sort(key=lambda row: row.at or 0, reverse=True)
    return kept


def trip_public(ride: Ride, trip: Trip, db: Session | None = None) -> dict:
    count = trip.alert_count
    if db is not None:
        count = len(alerts_for_window(db, trip.ride_id, trip.started_at, trip.ended_at))
    return {
        "id": trip.public_id or trip.ride_id,
        "rideId": trip.ride_id,
        "deviceId": trip.device_id or ride.device_id,
        "passenger": _passenger(db, trip),
        "status": trip.status or "ended",
        "startedAt": trip.started_at,
        "endedAt": trip.ended_at,
        "safetyStatus": trip.safety_status or ride.safety_status,
        "score": trip.score,
        "alertCount": count,
        "start": _coord(trip.start_lat, trip.start_lon),
        "end": _coord(trip.end_lat, trip.end_lon),
        "driver": _driver_public(trip, db),
    }


def _passenger(db: Session | None, trip: Trip | None) -> str:
    if db is None or trip is None:
        return ""
    from .occupants import passenger_label

    return passenger_label(db, trip)


def _number(value, fallback):
    if value is None or value == "":
        return fallback
    try:
        return float(value)
    except (TypeError, ValueError):
        return fallback


def _driver_public(trip: Trip | None, db: Session | None) -> dict:
    empty = {"known": False, "rosterKey": "", "personId": "", "name": ""}
    if trip is None:
        return empty
    if db is None:
        return {
            "known": bool(getattr(trip, "driver_known", False)),
            "rosterKey": getattr(trip, "driver_roster_key", "") or "",
            "personId": "",
            "name": "",
        }
    from .drivers import public_driver

    return public_driver(db, trip)


def _coord(lat, lon) -> dict | None:
    if lat is None or lon is None:
        return None
    return {"latitude": lat, "longitude": lon}


def _upsert_trip(db: Session, ride: Ride, item: dict) -> Trip:
    started = int(item["startedAt"])
    trip = db.scalars(select(Trip).where(Trip.ride_id == ride.id, Trip.started_at == started)).first()
    if trip is None:
        trip = Trip(ride_id=ride.id, started_at=started, device_id=ride.device_id or settings.default_device_id)
        db.add(trip)
    trip.ended_at = item.get("endedAt")
    trip.status = str(item.get("status") or ("ended" if trip.ended_at else "active"))
    trip.device_id = str(item.get("deviceId") or trip.device_id or ride.device_id or "")
    trip.safety_status = str(item.get("safetyStatus") or trip.safety_status or "safe")
    public_id = str(item.get("id") or item.get("tripId") or "").strip()
    if public_id and public_id != ride.id:
        trip.public_id = public_id
    if item.get("score") is not None:
        trip.score = int(item["score"])
    if item.get("alertCount") is not None:
        trip.alert_count = int(item["alertCount"])
    start = item.get("start") if isinstance(item.get("start"), dict) else {}
    end = item.get("end") if isinstance(item.get("end"), dict) else {}
    if start.get("lat") is not None and start.get("lon") is not None:
        trip.start_lat = float(start["lat"])
        trip.start_lon = float(start["lon"])
    if end.get("lat") is not None and end.get("lon") is not None:
        trip.end_lat = float(end["lat"])
        trip.end_lon = float(end["lon"])
    stamp_link(trip)
    if trip.status != "active":
        trip.claim_code = None
    elif not trip.claim_code:
        from .occupants import ensure_claim_code

        ensure_claim_code(db, trip)
    return trip


def _replace_path(db: Session, trip: Trip, path: list) -> None:
    db.query(TripPoint).filter(TripPoint.ride_id == trip.ride_id, TripPoint.started_at == trip.started_at).delete()
    db.flush()
    seen = set()
    for point in path:
        if not isinstance(point, dict) or point.get("lat") is None or point.get("lon") is None:
            continue
        at = int(point.get("at") or trip.started_at)
        if at in seen:
            continue
        seen.add(at)
        db.add(
            TripPoint(
                ride_id=trip.ride_id,
                started_at=trip.started_at,
                at=at,
                lat=float(point["lat"]),
                lon=float(point["lon"]),
                fix="live",
            )
        )


def _pin_ride(ride: Ride, item: dict | None) -> None:
    if not item:
        return
    end = item.get("end") if isinstance(item.get("end"), dict) else {}
    lat = end.get("lat", end.get("latitude"))
    lon = end.get("lon", end.get("longitude"))
    if lat is None or lon is None:
        return
    ride.lat = float(lat)
    ride.lon = float(lon)
    ride.updated_at = utcnow()


def ride_public(ride: Ride, db: Session | None = None, started_at: int | None = None) -> dict:
    try:
        seats = json.loads(ride.cabin_json or "[]")
    except json.JSONDecodeError:
        seats = []
    body = {
        "id": ride.id,
        "deviceId": ride.device_id,
        "passenger": "",
        "safetyStatus": ride.safety_status,
        "driverState": ride.driver_state,
        "deviceState": ride.device_state,
        "etaMin": ride.eta_min,
        "speedKmh": ride.speed_kmh,
        "heading": ride.heading,
        "score": ride.score,
        "shareLink": ride.share_link,
        "position": {"latitude": ride.lat, "longitude": ride.lon},
        "seats": seats,
        "updatedAt": ride.updated_at.isoformat() if ride.updated_at else None,
        "publisherOnline": publisher_online(ride),
        "status": ride.status or "active",
        "startedAt": ride.started_at or None,
        "endedAt": ride.ended_at,
        "route": [],
    }
    if db is None:
        return body
    trip, points = trip_route(db, ride.id, started_at)
    if trip is None:
        return body
    body["startedAt"] = trip.started_at
    body["endedAt"] = trip.ended_at
    body["passenger"] = _passenger(db, trip)
    if trip.public_id:
        body["tripId"] = trip.public_id
    body["status"] = trip.status or body["status"]
    body["score"] = trip.score
    body["safetyStatus"] = trip.safety_status or body["safetyStatus"]
    body["route"] = [{"latitude": point.lat, "longitude": point.lon} for point in points[:200]]
    if trip.end_lat is not None and trip.end_lon is not None:
        body["position"] = {"latitude": trip.end_lat, "longitude": trip.end_lon}
    body["driver"] = _driver_public(trip, db)
    return body


def resolve_ride(db: Session, key: str, started_at: int | None = None) -> tuple[Ride | None, int | None]:
    """Open a ride by its id, or by a trip id published for one start.

    ``ride-1842`` stays the alias. A ``trip-...`` id focuses that start.
    """
    ride = db.get(Ride, key)
    if ride is not None:
        return ride, started_at
    trip = db.scalars(select(Trip).where(Trip.public_id == key)).first()
    if trip is None:
        return None, None
    parent = db.get(Ride, trip.ride_id)
    return parent, started_at if started_at is not None else trip.started_at


def sharing_on(db: Session, ride_id: str) -> bool:
    from .access import trip_shared

    return trip_shared(db, ride_id)


def touch_publisher(ride: Ride) -> None:
    ride.publisher_at = int(time.time() * 1000)
    ride.updated_at = utcnow()


def publisher_online(ride: Ride) -> bool:
    if not ride.publisher_at:
        return False
    age_ms = int(time.time() * 1000) - int(ride.publisher_at)
    return 0 <= age_ms <= settings.publisher_online_s * 1000
