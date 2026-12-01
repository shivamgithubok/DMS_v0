"""Trip history for one Guardian ride.

``ride-1842`` stays the ride the phone already opens. Each time this process
starts, the open trip is closed and kept, and a new row is inserted with a new
``started_at``. Rows are never deleted. GPS is the live fix when one exists,
otherwise the single configured point.

The snapshot on ``shared.history`` is what MQTT retains for Guardian. The
broker keeps that message when the Jetson is off.
"""

from __future__ import annotations

import json
import logging
import os
import sqlite3
import sys
import threading
import time
import uuid
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from .alerts import ARRIVED, VISION, Alert
from .cloud_api import get_json
from .gps import PlaceWatch, route_point

log = logging.getLogger("dms.history")

PATH_LIMIT = 200
LIST_LIMIT = 50


def _pin(lat, lon, at) -> dict | None:
    if lat is None or lon is None or at is None:
        return None
    return {"lat": round(float(lat), 6), "lon": round(float(lon), 6), "at": int(at)}


class HistoryStore:
    def __init__(self, path: Path, ride_id: str, device_id: str) -> None:
        self.path = Path(path)
        self.ride_id = ride_id
        self.device_id = device_id
        self._lock = threading.Lock()
        self.db = sqlite3.connect(str(self.path), check_same_thread=False, isolation_level=None)
        self.db.row_factory = sqlite3.Row
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.execute("PRAGMA synchronous=NORMAL")
        self.db.execute(
            """CREATE TABLE IF NOT EXISTS trips (
                ride_id TEXT NOT NULL,
                started_at INTEGER NOT NULL,
                ended_at INTEGER,
                end_seen_at INTEGER,
                status TEXT NOT NULL,
                device_id TEXT NOT NULL,
                safety_status TEXT NOT NULL,
                score INTEGER NOT NULL,
                alert_count INTEGER NOT NULL DEFAULT 0,
                start_lat REAL,
                start_lon REAL,
                end_lat REAL,
                end_lon REAL,
                PRIMARY KEY (ride_id, started_at)
            )"""
        )
        columns = {row[1] for row in self.db.execute("PRAGMA table_info(trips)")}
        if "public_id" not in columns:
            self.db.execute("ALTER TABLE trips ADD COLUMN public_id TEXT")
        self.db.execute(
            "CREATE UNIQUE INDEX IF NOT EXISTS trips_public_id ON trips(public_id) WHERE public_id IS NOT NULL"
        )
        self.db.execute(
            """CREATE TABLE IF NOT EXISTS trip_points (
                ride_id TEXT NOT NULL,
                started_at INTEGER NOT NULL,
                at INTEGER NOT NULL,
                lat REAL NOT NULL,
                lon REAL NOT NULL,
                fix TEXT NOT NULL,
                PRIMARY KEY (ride_id, started_at, at)
            )"""
        )

    def close(self) -> None:
        with self._lock:
            self.db.close()

    def open_session(self, now_ms: int) -> int:
        """End whatever trip was left open, keep it, and start another."""
        with self._lock:
            self.db.execute(
                """UPDATE trips
                   SET status = 'ended',
                       ended_at = COALESCE(ended_at, end_seen_at, ?)
                   WHERE ride_id = ? AND status = 'active'""",
                (now_ms, self.ride_id),
            )
            public_id = "trip-" + uuid.uuid4().hex[:12]
            self.db.execute(
                """INSERT INTO trips (
                       ride_id, started_at, status, device_id, safety_status, score, alert_count, public_id
                   ) VALUES (?, ?, 'active', ?, 'ok', 100, 0, ?)""",
                (self.ride_id, now_ms, self.device_id, public_id),
            )
        log.info("trip started ride=%s trip=%s started_at=%s", self.ride_id, public_id, now_ms)
        return now_ms

    def close_trip(self, started_at: int, now_ms: int) -> None:
        with self._lock:
            self.db.execute(
                """UPDATE trips
                   SET status = 'ended', ended_at = COALESCE(ended_at, ?)
                   WHERE ride_id = ? AND started_at = ?""",
                (now_ms, self.ride_id, started_at),
            )
        log.info("trip kept ride=%s started_at=%s ended_at=%s", self.ride_id, started_at, now_ms)

    def end_active(self, now_ms: int) -> int:
        """Mark every open trip on this ride ended. Used when the app process exits."""
        with self._lock:
            cur = self.db.execute(
                """UPDATE trips
                   SET status = 'ended',
                       ended_at = COALESCE(ended_at, ?)
                   WHERE ride_id = ? AND status = 'active'""",
                (now_ms, self.ride_id),
            )
            count = int(cur.rowcount or 0)
        if count:
            log.info("trip ended ride=%s count=%s at=%s", self.ride_id, count, now_ms)
        return count

    def add_alert(self, started_at: int) -> None:
        with self._lock:
            self.db.execute(
                """UPDATE trips
                   SET alert_count = alert_count + 1,
                       safety_status = 'caution',
                       score = MAX(60, 100 - (alert_count + 1) * 5)
                   WHERE ride_id = ? AND started_at = ? AND status = 'active'""",
                (self.ride_id, started_at),
            )

    def note_fix(self, started_at: int, lat: float, lon: float, fix: str, at_ms: int, min_interval_ms: int) -> None:
        lat = round(float(lat), 6)
        lon = round(float(lon), 6)
        with self._lock:
            trip = self.db.execute(
                "SELECT start_lat, end_lat, end_lon, end_seen_at FROM trips WHERE ride_id = ? AND started_at = ?",
                (self.ride_id, started_at),
            ).fetchone()
            if trip is None:
                return
            last = self.db.execute(
                """SELECT at, lat, lon FROM trip_points
                   WHERE ride_id = ? AND started_at = ? ORDER BY at DESC LIMIT 1""",
                (self.ride_id, started_at),
            ).fetchone()
            moved = last is None or abs(last["lat"] - lat) > 1e-5 or abs(last["lon"] - lon) > 1e-5
            due = last is None or at_ms - int(last["at"]) >= min_interval_ms
            if moved and due:
                self.db.execute(
                    """INSERT OR IGNORE INTO trip_points (ride_id, started_at, at, lat, lon, fix)
                       VALUES (?, ?, ?, ?, ?, ?)""",
                    (self.ride_id, started_at, at_ms, lat, lon, fix or "fixed"),
                )
            self.db.execute(
                """UPDATE trips
                   SET start_lat = COALESCE(start_lat, ?),
                       start_lon = COALESCE(start_lon, ?),
                       end_lat = ?,
                       end_lon = ?,
                       end_seen_at = ?
                   WHERE ride_id = ? AND started_at = ?""",
                (lat, lon, lat, lon, at_ms, self.ride_id, started_at),
            )

    def snapshot(self, focus_started_at: int | None = None) -> dict:
        with self._lock:
            rows = self.db.execute(
                """SELECT * FROM trips WHERE ride_id = ? ORDER BY started_at DESC LIMIT ?""",
                (self.ride_id, LIST_LIMIT),
            ).fetchall()
            trips = [_summary(row) for row in rows]
            focus = focus_started_at
            if focus is None and rows:
                # The open session is what the guardian is watching. An older
                # ended trip must not become lastTrip while this one is live.
                active = next((row for row in rows if row["status"] == "active"), None)
                focus = int((active or rows[0])["started_at"])
            last = None
            if focus is not None:
                row = self.db.execute(
                    "SELECT * FROM trips WHERE ride_id = ? AND started_at = ?",
                    (self.ride_id, focus),
                ).fetchone()
                if row is not None:
                    points = self.db.execute(
                        """SELECT at, lat, lon FROM trip_points
                           WHERE ride_id = ? AND started_at = ? ORDER BY at""",
                        (self.ride_id, focus),
                    ).fetchall()
                    last = _summary(row)
                    last["path"] = _thin([{"at": int(p["at"]), "lat": p["lat"], "lon": p["lon"]} for p in points])
        return {
            "rideId": self.ride_id,
            "deviceId": self.device_id,
            "trips": trips,
            "lastTrip": last,
        }


def _summary(row: sqlite3.Row) -> dict:
    started = int(row["started_at"])
    keys = row.keys()
    public_id = row["public_id"] if "public_id" in keys else None
    body = {
        "startedAt": started,
        "endedAt": None if row["ended_at"] is None else int(row["ended_at"]),
        "status": row["status"],
        "safetyStatus": row["safety_status"],
        "score": int(row["score"]),
        "alertCount": int(row["alert_count"]),
        "start": _pin(row["start_lat"], row["start_lon"], started),
        "end": _pin(row["end_lat"], row["end_lon"], row["end_seen_at"] or row["ended_at"] or started),
    }
    if public_id:
        body["id"] = public_id
    return body


def _thin(points: list[dict]) -> list[dict]:
    if len(points) <= PATH_LIMIT:
        return points
    step = (len(points) - 1) / (PATH_LIMIT - 1)
    chosen = [points[int(round(i * step))] for i in range(PATH_LIMIT)]
    chosen[-1] = points[-1]
    return chosen


class TripHistory(threading.Thread):
    def __init__(self, cfg, shared, bus) -> None:
        super().__init__(name="trip-history", daemon=True)
        section = cfg.history
        from .config import data_path

        self.store = HistoryStore(data_path(str(section.db or "history.sqlite3")), str(section.ride_id), cfg.device_id)
        self.shared = shared
        self.bus = bus
        self.device_id = str(cfg.get("device_id") or "")
        gps_cfg = cfg.get("gps") or {}
        webrtc = cfg.get("webrtc") or {}
        self.watch = PlaceWatch(gps_cfg.get("places") if isinstance(gps_cfg, dict) else [])
        self._api = str(webrtc.get("api_url") or "").rstrip("/")
        self._device_key = str(webrtc.get("device_key") or "")
        self._gap_s = max(1.0, float(gps_cfg.get("stale_s") or 15)) if isinstance(gps_cfg, dict) else 15.0
        self._place_poll = 0.0
        self.interval_ms = max(1000, int(float(section.point_interval_s or 10) * 1000))
        self._halt = threading.Event()
        self._closed = False
        self._started_at = 0
        self.bus.subscribe(self._on_alert)
        self._check_binding()

    def _check_binding(self) -> None:
        """When the API is up, this board's ride_id must be the registered pair."""
        if not self._api or not self.device_id:
            return
        ride_id = str(self.store.ride_id or "")
        url = f"{self._api}/v1/devices/{self.device_id}/binding?key={self._device_key}"
        try:
            body = get_json(url, 2.0)
        except Exception:
            log.warning("could not confirm device registration at %s; publishing anyway", self._api)
            return
        bound = str((body or {}).get("rideId") or "")
        if bound and bound != ride_id:
            raise ValueError(
                f"history.ride_id {ride_id!r} does not match registered ride {bound!r} for {self.device_id}"
            )

    def stop(self) -> None:
        self._halt.set()

    def _on_alert(self, alert) -> None:
        if self._closed or not self._started_at:
            return
        if getattr(alert, "type", "") == ARRIVED:
            return
        try:
            self.store.add_alert(self._started_at)
            self._publish()
        except sqlite3.ProgrammingError:
            return

    def _refresh_places(self, now: float) -> None:
        if not self._api or not self.device_id or now - self._place_poll < 30:
            return
        self._place_poll = now
        url = f"{self._api}/v1/devices/{self.device_id}/places?key={self._device_key}"
        try:
            body = get_json(url, 2.0)
        except Exception:
            return
        if isinstance(body, dict) and isinstance(body.get("places"), list):
            self.watch.places = PlaceWatch(body["places"]).places

    def _sample(self) -> None:
        self._refresh_places(time.monotonic())
        gps = self.shared.gps
        if not gps.available or gps.lat is None or gps.lon is None:
            return
        point = route_point(gps.source, gps.fix, gps.lat, gps.lon)
        if point is None or not self._started_at:
            return
        at_ms = int(gps.at or time.time() * 1000)
        self.store.note_fix(self._started_at, point[0], point[1], "live", at_ms, self.interval_ms)
        for event in self.watch.consider(
            source=gps.source,
            fix=gps.fix,
            fresh=True,
            lat=point[0],
            lon=point[1],
            at_s=at_ms / 1000.0,
            gap_s=self._gap_s,
        ):
            self.bus.emit(Alert(
                id=f"{event['type'].lower()}-{self._started_at}-{event['reason']}",
                type=event["type"],
                category=VISION,
                confidence=1.0,
                description=event["description"],
                reason=event["reason"],
                channel="dms",
            ))

    def _publish(self) -> None:
        self.shared.history = self.store.snapshot(self._started_at or None)

    def run(self) -> None:
        preset = os.environ.get("DMS_TRIP_STARTED_AT", "").strip()
        if preset.isdigit():
            self._started_at = int(preset)
            log.info("trip from run.sh ride=%s started_at=%s", self.store.ride_id, self._started_at)
        else:
            self._started_at = self.store.open_session(int(time.time() * 1000))
        try:
            while not self._halt.is_set():
                self._sample()
                self._publish()
                self._halt.wait(1.0)
        finally:
            self._closed = True
            if self._started_at:
                self.store.close_trip(self._started_at, int(time.time() * 1000))
                self._publish()
            self.store.close()


def _session_store(config_path: str, device_id: str):
    from .config import ROOT, data_path, load_config

    path = None
    if config_path and ((ROOT / config_path).exists() or Path(config_path).exists()):
        path = config_path
    overrides = {"device_id": device_id} if device_id else None
    cfg = load_config(path, overrides)
    section = cfg.history
    store = HistoryStore(data_path(str(section.db or "history.sqlite3")), str(section.ride_id), cfg.device_id)
    return store, cfg


def _public_id(store: HistoryStore, started_at: int) -> str:
    row = store.db.execute(
        "SELECT public_id FROM trips WHERE ride_id = ? AND started_at = ?",
        (store.ride_id, started_at),
    ).fetchone()
    if row is None or not row["public_id"]:
        return ""
    return str(row["public_id"])


def sync_cloud_trip(cfg, action: str, started_at: int = 0, public_id: str = "") -> dict:
    """Close or open the cloud trip for this device. The cabin QR follows that row."""
    webrtc = cfg.webrtc
    api = str(webrtc.api_url or "").rstrip("/")
    device_id = str(cfg.device_id or "").strip()
    if not api or not device_id:
        raise SystemExit("cloud trip sync needs webrtc.api_url and device_id")
    query = urlencode({"key": str(webrtc.device_key or "")})
    url = f"{api}/v1/devices/{device_id}/trip-session?{query}"
    payload = {"action": action, "startedAt": int(started_at or 0), "tripId": public_id or ""}
    request = Request(
        url,
        data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json", "Accept": "application/json"},
        method="POST",
    )
    try:
        with urlopen(request, timeout=8) as resp:
            body = json.loads(resp.read().decode() or "{}")
    except HTTPError as exc:
        raw = exc.read().decode(errors="replace")[:300]
        detail = raw
        try:
            parsed = json.loads(raw)
            if isinstance(parsed, dict) and parsed.get("detail"):
                detail = str(parsed["detail"])
        except ValueError:
            pass
        if exc.code == 404 and detail == "Not Found":
            raise SystemExit(
                "cloud trip start failed HTTP 404: the running API does not have "
                "/v1/devices/{id}/trip-session yet. Update and restart that API from this repo, "
                "then run ./run.sh again."
            ) from exc
        if exc.code == 404 and "not registered" in detail.lower():
            raise SystemExit(
                f"cloud trip {action} failed HTTP 404: {detail}. "
                "Register this board with ./register.sh --api <API> --key <OPERATOR_KEY> --id <DEVICE_ID>, "
                "then run ./run.sh again."
            ) from exc
        raise SystemExit(f"cloud trip {action} failed HTTP {exc.code}: {detail}") from exc
    except (URLError, TimeoutError, OSError, ValueError) as exc:
        raise SystemExit(f"cloud trip {action} failed: {exc}") from exc
    if not isinstance(body, dict):
        raise SystemExit(f"cloud trip {action} returned an unexpected response")
    return body


def main(argv: list[str] | None = None) -> int:
    """run.sh session boundary: `start` prints started_at, `end` closes the open trip."""
    import argparse

    parser = argparse.ArgumentParser(prog="python3 -m dms.history")
    parser.add_argument("command", choices=("start", "end"))
    parser.add_argument("--config", default="config/dms.yaml")
    parser.add_argument("--device-id", default="")
    args = parser.parse_args(argv)
    store, cfg = _session_store(args.config, args.device_id.strip())
    try:
        now = int(time.time() * 1000)
        if args.command == "start":
            started = store.open_session(now)
            public_id = _public_id(store, started)
            cloud = sync_cloud_trip(cfg, "start", started, public_id)
            print(started)
            print(
                f"cloud trip started claim={cloud.get('claimCode') or ''} trip={cloud.get('tripId') or public_id}",
                file=sys.stderr,
            )
            return 0
        store.end_active(now)
        sync_cloud_trip(cfg, "end")
        print(f"trip ended ride={store.ride_id}", file=sys.stderr)
        return 0
    finally:
        store.close()


if __name__ == "__main__":
    sys.exit(main())
