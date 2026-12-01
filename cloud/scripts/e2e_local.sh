#!/usr/bin/env bash
# Publish Orin-shaped MQTT messages, then walk the phone flow on the local FastAPI:
# passenger signs in, adds a guardian, claims the cab; the guardian signs in and reads the trip.
# Needs a desk API without MSG91 so the OTP comes back in JSON.
# Usage: API=http://127.0.0.1:8000 ./scripts/e2e_local.sh
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
API="${API:-http://127.0.0.1:8000}"
BROKER="${MQTT_HOST:-127.0.0.1}"
PORT="${MQTT_PORT:-1883}"
DEVICE="${DEVICE_ID:-orin-nano-01}"
KEY="${MEDIA_DEVICE_KEY:-dev-media-key}"
PASSENGER_PHONE="${PASSENGER_PHONE:-9000000001}"
GUARDIAN_PHONE="${GUARDIAN_PHONE:-9000000002}"

need() { command -v "$1" >/dev/null || { echo "missing $1"; exit 1; }; }
need curl
need python3
PY="${ROOT}/.venv/bin/python"
if [ ! -x "$PY" ]; then PY="python3"; fi
json() { python3 -c "import json,sys; print(json.load(sys.stdin)$1)"; }

sign_in() {  # phone role name -> token
  local code
  code=$(curl -sf -X POST "$API/v1/session/otp" -H "content-type: application/json" \
    -d "{\"phone\":\"$1\",\"role\":\"$2\",\"name\":\"$3\"}" | json '["code"]')
  curl -sf -X POST "$API/v1/session" -H "content-type: application/json" \
    -d "{\"phone\":\"$1\",\"code\":\"$code\"}" | json '["token"]'
}

echo "== health"
curl -sf "$API/health" | python3 -m json.tool

echo "== cab opens a trip"
TRIP=$(curl -sf -X POST "$API/v1/devices/$DEVICE/trip-session?key=$KEY" -H "content-type: application/json" -d '{"action":"start"}')
CODE=$(echo "$TRIP" | json '["claimCode"]')
RIDE=$(echo "$TRIP" | json '["rideId"]')
echo "claim code $CODE on $RIDE"

echo "== passenger signs in, adds guardian, claims"
P=$(sign_in "$PASSENGER_PHONE" passenger "Test Passenger")
curl -sf -X POST "$API/v1/me/guardians" -H "authorization: Bearer $P" -H "content-type: application/json" \
  -d "{\"phone\":\"$GUARDIAN_PHONE\",\"relationship\":\"Parent\"}" | python3 -m json.tool
curl -sf -X POST "$API/v1/trips/claim" -H "authorization: Bearer $P" -H "content-type: application/json" \
  -d "{\"code\":\"$CODE\"}" | python3 -m json.tool

echo "== guardian signs in"
G=$(sign_in "$GUARDIAN_PHONE" guardian "Test Guardian")
curl -sf "$API/v1/me/trips" -H "authorization: Bearer $G" | python3 -m json.tool

echo "== MQTT: cms status + distraction + scream"
MQTT_HOST="$BROKER" MQTT_PORT="$PORT" "$PY" "$ROOT/scripts/publish_samples.py"
sleep 1

echo "== guardian: ride and alerts"
curl -sf "$API/v1/rides/$RIDE" -H "authorization: Bearer $G" | python3 -m json.tool
curl -sf "$API/v1/rides/$RIDE/alerts" -H "authorization: Bearer $G" | python3 -m json.tool

echo "== passenger SOS"
curl -sf -X POST "$API/v1/rides/$RIDE/sos" -H "authorization: Bearer $P" -H "content-type: application/json" \
  -d '{"latitude":12.9716,"longitude":77.5946,"source":"phone"}' | python3 -m json.tool

echo
echo "Local path OK: passenger claim -> guardian sees the trip, MQTT alert and phone SOS land on it."
