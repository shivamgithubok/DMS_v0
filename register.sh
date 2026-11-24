#!/usr/bin/env bash
# Register this Jetson with the guardian API. Not part of setup_jetson.sh or run.sh.
#
#   ./register.sh --api http://<VPS>:8001 --key "$OPERATOR_KEY" --id orin-bus-02 --name "Cab B"
#
# Re-running with the same --id does not create a second device:
#   200  first time → save media key
#   409  already registered → refresh ride id if the local key still matches
#
# Never omit --id. An empty id makes the API mint orin-<random> every call.
set -euo pipefail
cd "$(dirname "$0")"

API=""
KEY=""
DEVICE_ID=""
NAME=""
BINDING="config/device-binding.json"
ENV_FILE="config/device-media.env"

usage() {
  cat <<'EOF'
Usage: ./register.sh --api URL --key OPERATOR_KEY --id DEVICE_ID [--name NAME]

  --api   Guardian API origin (no trailing slash). Also DMS_WEBRTC_API_URL.
  --key   Operator key for POST /v1/devices. Also GUARDIAN_API_KEY or OPERATOR_KEY.
  --id    Stable board id. Required. Also DMS_DEVICE_ID.
  --name  Display name (default: the id).

Writes:
  config/device-binding.json   deviceId, rideId, shareLink (no secret)
  config/device-media.env      DMS_DEVICE_ID, DMS_MEDIA_DEVICE_KEY, DMS_WEBRTC_API_URL

Then:  set -a && source config/device-media.env && set +a
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --api) API="${2:-}"; shift 2 ;;
    --key) KEY="${2:-}"; shift 2 ;;
    --id) DEVICE_ID="${2:-}"; shift 2 ;;
    --name) NAME="${2:-}"; shift 2 ;;
    -h|--help) usage; exit 0 ;;
    *) echo "unknown argument: $1" >&2; usage >&2; exit 2 ;;
  esac
done

API="${API:-${DMS_WEBRTC_API_URL:-}}"
KEY="${KEY:-${OPERATOR_KEY:-${GUARDIAN_API_KEY:-}}}"
DEVICE_ID="${DEVICE_ID:-${DMS_DEVICE_ID:-}}"

if [[ -z "$DEVICE_ID" && -f "$BINDING" ]]; then
  DEVICE_ID="$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1])).get("deviceId") or "")' "$BINDING")"
fi
if [[ -z "$API" && -f "$BINDING" ]]; then
  API="$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1])).get("apiUrl") or "")' "$BINDING")"
fi
if [[ -z "$DEVICE_ID" && -f config/dms.yaml ]]; then
  DEVICE_ID="$(python3 -c '
import sys
try:
    import yaml
except ImportError:
    sys.exit(0)
data = yaml.safe_load(open("config/dms.yaml")) or {}
print((data.get("device_id") or "").strip())
' 2>/dev/null || true)"
fi

API="${API%/}"
NAME="${NAME:-$DEVICE_ID}"

if [[ -z "$API" || -z "$KEY" ]]; then
  echo "need --api and --key (operator). This is not the Jetson media key." >&2
  usage >&2
  exit 2
fi
if [[ -z "$DEVICE_ID" ]]; then
  echo "need a stable --id (example: orin-bus-02). Refusing a blank id so the API cannot mint orin-<random>." >&2
  exit 2
fi
if [[ "$DEVICE_ID" == orin-* && ${#DEVICE_ID} -eq 15 && "$DEVICE_ID" =~ ^orin-[0-9a-f]{10}$ ]]; then
  echo "that id looks like an API-generated random board. Use a fleet tag such as orin-bus-02." >&2
  exit 2
fi

command -v curl >/dev/null || { echo "curl is required" >&2; exit 1; }
command -v python3 >/dev/null || { echo "python3 is required" >&2; exit 1; }

log() { printf '\033[1;32m==> %s\033[0m\n' "$*"; }
warn() { printf '\033[1;33mwarning:\033[0m %s\n' "$*"; }

LOCAL_MEDIA=""
if [[ -f "$ENV_FILE" ]]; then
  LOCAL_MEDIA="$(python3 - "$ENV_FILE" <<'PY' || true
import sys
for line in open(sys.argv[1]):
    line = line.strip()
    if line.startswith("DMS_MEDIA_DEVICE_KEY="):
        print(line.split("=", 1)[1].strip().strip("\"'"))
        break
PY
)"
fi
if [[ -z "$LOCAL_MEDIA" ]]; then
  LOCAL_MEDIA="${DMS_MEDIA_DEVICE_KEY:-${MEDIA_DEVICE_KEY:-}}"
  if [[ "$LOCAL_MEDIA" == "dev-media-key" ]]; then
    LOCAL_MEDIA=""
  fi
fi

log "health $API/health"
HEALTH_BODY="$(mktemp)"
HEALTH_CODE="$(curl -sS -o "$HEALTH_BODY" -w '%{http_code}' --connect-timeout 8 "$API/health" || true)"
if [[ "$HEALTH_CODE" != "200" ]]; then
  echo "API not reachable ($HEALTH_CODE). Body:" >&2
  cat "$HEALTH_BODY" >&2 || true
  rm -f "$HEALTH_BODY"
  exit 1
fi
rm -f "$HEALTH_BODY"

PAYLOAD="$(python3 -c 'import json,sys; print(json.dumps({"key":sys.argv[1],"id":sys.argv[2],"name":sys.argv[3]}))' "$KEY" "$DEVICE_ID" "$NAME")"
BODY="$(mktemp)"
log "POST $API/v1/devices id=$DEVICE_ID"
CODE="$(curl -sS -o "$BODY" -w '%{http_code}' \
  -X POST "$API/v1/devices" \
  -H 'content-type: application/json' \
  -d "$PAYLOAD")"

CREATED=0
MEDIA=""
if [[ "$CODE" == "200" ]]; then
  CREATED=1
  MEDIA="$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1])).get("mediaKey") or "")' "$BODY")"
  python3 - "$BODY" "$API" "$BINDING" <<'PY'
import json, sys, datetime
from pathlib import Path
src, api, dest = sys.argv[1], sys.argv[2], sys.argv[3]
row = json.load(open(src))
out = {
    "deviceId": row.get("deviceId") or "",
    "rideId": row.get("rideId") or "",
    "name": row.get("name") or "",
    "shareLink": row.get("shareLink") or "",
    "apiUrl": api,
    "created": True,
    "registeredAt": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
}
Path(dest).parent.mkdir(parents=True, exist_ok=True)
Path(dest).write_text(json.dumps(out, indent=2) + "\n")
print(f"registered {out['deviceId']} ride {out['rideId']}")
PY
elif [[ "$CODE" == "409" ]]; then
  log "already registered ($DEVICE_ID) — not creating another device"
  if [[ -z "$LOCAL_MEDIA" ]]; then
    echo "this board has no saved media key. The cloud row already exists." >&2
    echo "fix: copy config/device-media.env from the first install, or rotate the key from the operator desk." >&2
    echo "API said:" >&2
    cat "$BODY" >&2
    rm -f "$BODY"
    exit 1
  fi
  BIND_BODY="$(mktemp)"
  BIND_CODE="$(curl -sS -o "$BIND_BODY" -w '%{http_code}' --get \
    "$API/v1/devices/${DEVICE_ID}/binding" \
    --data-urlencode "key=${LOCAL_MEDIA}")"
  if [[ "$BIND_CODE" != "200" ]]; then
    echo "GET /v1/devices/${DEVICE_ID}/binding failed ($BIND_CODE). Local key does not match this device." >&2
    cat "$BIND_BODY" >&2
    rm -f "$BODY" "$BIND_BODY"
    exit 1
  fi
  MEDIA="$LOCAL_MEDIA"
  python3 - "$BIND_BODY" "$API" "$BINDING" <<'PY'
import json, sys, datetime
from pathlib import Path
src, api, dest = sys.argv[1], sys.argv[2], sys.argv[3]
row = json.load(open(src))
out = {
    "deviceId": row.get("deviceId") or "",
    "rideId": row.get("rideId") or "",
    "name": row.get("name") or "",
    "shareLink": row.get("shareLink") or "",
    "apiUrl": api,
    "created": False,
    "registeredAt": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
}
Path(dest).parent.mkdir(parents=True, exist_ok=True)
Path(dest).write_text(json.dumps(out, indent=2) + "\n")
print(f"bound {out['deviceId']} ride {out['rideId']}")
PY
  rm -f "$BIND_BODY"
elif [[ "$CODE" == "403" || "$CODE" == "401" ]]; then
  echo "operator key rejected ($CODE)." >&2
  cat "$BODY" >&2
  rm -f "$BODY"
  exit 1
else
  echo "register failed HTTP $CODE" >&2
  cat "$BODY" >&2
  rm -f "$BODY"
  exit 1
fi
rm -f "$BODY"

if [[ -z "$MEDIA" ]]; then
  echo "no media key to save" >&2
  exit 1
fi

umask 077
mkdir -p config
python3 - "$ENV_FILE" "$DEVICE_ID" "$API" "$MEDIA" <<'PY'
from pathlib import Path
import sys
path, device_id, api, media = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4]
Path(path).write_text(
    "# Generated by register.sh. Do not commit. chmod 600.\n"
    f"DMS_DEVICE_ID={device_id}\n"
    f"DMS_WEBRTC_API_URL={api}\n"
    f"DMS_MEDIA_DEVICE_KEY={media}\n"
)
print(path)
PY
chmod 600 "$ENV_FILE"

if [[ -f config/dms.yaml ]]; then
  python3 - "$DEVICE_ID" <<'PY'
from pathlib import Path
import json, re, sys
device_id = sys.argv[1]
path = Path("config/dms.yaml")
ride_id = ""
try:
    ride_id = str(json.loads(Path("config/device-binding.json").read_text()).get("rideId") or "")
except Exception:
    pass
text = path.read_text()
text, n_id = re.subn(r"(?m)^device_id:\s*.*$", f"device_id: {device_id}", text, count=1)
n_ride = 0
if ride_id:
    text, n_ride = re.subn(r"(?m)^(\s*)ride_id:\s*.*$", rf"\1ride_id: {ride_id}", text, count=1)
path.write_text(text)
if n_id or n_ride:
    print("updated config/dms.yaml")
PY
fi

# Do not print the media key. Binding file is the reference copy.
log "saved $BINDING"
log "saved $ENV_FILE (mode 600)"
if [[ "$CREATED" -eq 1 ]]; then
  echo "first register for $DEVICE_ID. Load env before ./run.sh --webrtc:"
else
  echo "re-used existing cloud device $DEVICE_ID."
fi
echo "  set -a && source $ENV_FILE && set +a"
echo "  ./run.sh --webrtc --device-id \"$DEVICE_ID\""
