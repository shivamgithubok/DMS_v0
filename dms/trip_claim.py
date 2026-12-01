"""Poll the open-trip claim code for the cabin QR on the PySide dashboard."""

from __future__ import annotations

import logging
import threading
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode

from .cloud_api import get_json
from .state import TripClaimState

log = logging.getLogger("dms.trip_claim")


class TripClaimPoller(threading.Thread):
    def __init__(self, cfg, shared) -> None:
        super().__init__(name="trip-claim", daemon=True)
        webrtc = cfg.webrtc
        self.shared = shared
        self.device_id = str(cfg.device_id or "")
        self._api = str(webrtc.api_url or "").rstrip("/")
        self._key = str(webrtc.device_key or "")
        self._timeout = float(webrtc.timeout_s or 2.0)
        self._halt = threading.Event()
        self.interval_s = 4.0

    def stop(self) -> None:
        self._halt.set()

    def run(self) -> None:
        if not self._api or not self.device_id:
            log.info("trip-claim poller idle (no api_url or device_id)")
            return
        log.info("trip-claim poller → %s device=%s", self._api, self.device_id)
        while not self._halt.wait(0):
            self._tick()
            if self._halt.wait(self.interval_s):
                break

    def _tick(self) -> None:
        query = urlencode({"key": self._key})
        url = f"{self._api}/v1/devices/{self.device_id}/trip-claim?{query}"
        try:
            body = get_json(url, self._timeout) or {}
        except HTTPError as exc:
            if exc.code == 404:
                self.shared.trip_claim = TripClaimState(status="waiting")
                return
            log.warning("trip-claim HTTP %s", exc.code)
            self.shared.trip_claim = TripClaimState(status="error")
            return
        except (URLError, TimeoutError, OSError, ValueError):
            log.debug("trip-claim fetch failed", exc_info=True)
            self.shared.trip_claim = TripClaimState(status="error")
            return
        code = str(body.get("claimCode") or "").strip()
        if not code:
            self.shared.trip_claim = TripClaimState(status="waiting")
            return
        self.shared.trip_claim = TripClaimState(
            code=code,
            trip_id=str(body.get("tripId") or ""),
            ride_id=str(body.get("rideId") or ""),
            started_at=int(body.get("startedAt") or 0),
            status="ready",
        )
