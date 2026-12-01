#!/usr/bin/env bash
# Start the DMS (and the local VLM server when its model is downloaded). No Docker.
#   ./run.sh                      # dashboard
#   ./run.sh --headless           # no UI
#   ./run.sh --no-vlm ...         # any main.py flag is passed through
set -euo pipefail
cd "$(dirname "$0")"
[[ -f .venv/bin/activate ]] && source .venv/bin/activate
# The registered media key lives here. Load it inside this script so a stale
# DMS_MEDIA_DEVICE_KEY already exported in the shell cannot override it.
if [[ -f config/device-media.env ]]; then
  set -a
  # shellcheck disable=SC1091
  source config/device-media.env
  set +a
fi
mkdir -p data
export DISPLAY=${DISPLAY:-:0}

VLM_PID=""
want_vlm=1
trip_config="config/dms.yaml"
trip_device=""
prev=""
for a in "$@"; do
  [[ "$a" == "--no-vlm" ]] && want_vlm=0
  [[ "$prev" == "--config" ]] && trip_config="$a"
  [[ "$prev" == "--device-id" ]] && trip_device="$a"
  prev="$a"
done
if [[ $want_vlm -eq 1 && -f models/vlm/vlm.json ]] && ! curl -sf http://127.0.0.1:${VLM_PORT:-8080}/v1/models >/dev/null; then
  echo "starting VLM server (log: data/vlm_server.log)"
  tools/vlm_server.sh > data/vlm_server.log 2>&1 &
  VLM_PID=$!
fi

trip_args=(--config "$trip_config")
[[ -n "$trip_device" ]] && trip_args+=(--device-id "$trip_device")
export DMS_TRIP_STARTED_AT
DMS_TRIP_STARTED_AT="$(python3 -m dms.history start "${trip_args[@]}")"
echo "trip started started_at=${DMS_TRIP_STARTED_AT}"

cleanup() {
  [[ -n "$VLM_PID" ]] && kill "$VLM_PID" 2>/dev/null || true
  python3 -m dms.history end "${trip_args[@]}" || true
}
trap cleanup EXIT

python3 main.py "$@"
