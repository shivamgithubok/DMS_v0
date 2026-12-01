# Driver Monitoring System — Jetson Orin

In-cabin monitoring for a Jetson Orin: driver state (eyes, head pose, gaze, phone, hands, seatbelt, identity), cabin scene checks, audio events, MQTT store-and-forward, optional live video to the Guardian API, and a PySide6 dashboard.

This repository is the **device tree**. Clone it onto another Jetson and run `./setup_jetson.sh`. Models, TensorRT engines, llama.cpp, the virtualenv, and the board's own config are created there. They are not in git.

GitHub default branch is `main` (older). Use **`CMS_v3`**.

```bash
git clone -b CMS_v3 https://github.com/shivamgithubok/DMS_v0.git ~/orin-dms
cd ~/orin-dms
```

## Files in the clone

These are the only paths another Jetson needs.

| Path | Role |
|---|---|
| `setup_jetson.sh` | apt packages, `.venv`, Python deps, model download, TensorRT engines, llama.cpp |
| `run.sh` | starts the VLM server when weights exist, opens a trip, starts `main.py` |
| `register.sh` | registers this board with the Guardian API and writes the media key |
| `main.py` | process entry: cameras, detector, audio, MQTT, dashboard |
| `dms/` | detector, CMS, VLM client, MQTT, WebRTC, dashboard (`dms/ui/`, including fonts) |
| `tools/download_models.py` | downloads ONNX / GGUF weights into `models/` |
| `tools/build_engines.sh` | builds TensorRT FP16 engines on this board |
| `tools/vlm_server.sh` | builds llama.cpp on first run and serves the VLM on `127.0.0.1:8080` |
| `tools/check_env.py` | prints modules, cameras, and which models are present |
| `tools/enroll_driver.py` | saves a driver face into `data/drivers/` |
| `tools/validate.py` | headless timing check; writes `data/validation_report.json` |
| `tools/fetch_models.sh` | thin wrapper around the downloader |
| `tools/mock_vlm_server.py` | fixed-answer VLM for a PC dry run |
| `requirements.txt` | Python packages installed on the Jetson |
| `requirements-optional.txt` | YAMNet (LiteRT) and Vosk; missing wheels are skipped |
| `requirements-dev.txt` | used only when `setup_jetson.sh` is run on a PC, not on the Jetson |
| `constraints.txt` | keeps NumPy 1.26 and protobuf 4.x |
| `config/dms.example.yaml` | copy to `config/dms.yaml` (that copy is gitignored) |
| `config/dms.cloud.example.yaml` | MQTT block to merge after the VPS address is known |
| `config/abusive_keywords.txt` | closed grammar for the keyword spotter |
| `config/cochl_config.json` | Cochl.Sense project file, if that SDK is installed |
| `deploy/dms.cloud.env.example` | copy of the systemd env file (`/etc/default/dms`) |
| `deploy/dms.service` | optional autostart for the DMS |
| `deploy/dms-vlm.service` | optional autostart for the VLM server |
| `models/README.md` | what `download_models.py` places under `models/` |

## Created on the Jetson (left out of git)

| Path | Where it comes from |
|---|---|
| `.venv/` | `./setup_jetson.sh` |
| `models/*.onnx`, `models/*.engine`, `models/vlm/` | `tools/download_models.py` and `tools/build_engines.sh` |
| `third_party/llama.cpp/` | first `tools/vlm_server.sh` build |
| `config/dms.yaml` | copied from `config/dms.example.yaml` if missing |
| `config/device-binding.json` | `./register.sh` (device id, ride id, share link) |
| `config/device-media.env` | `./register.sh` (media key — do not commit) |
| `data/` | logs, snapshots, audio clips, trip history, driver roster, MQTT outbox |
| `/etc/default/dms` | copy of `deploy/dms.cloud.env.example` with real values |

Also left out of this clone, because they are not part of device setup: the Guardian API (`cloud/`), the VPS compose files (`deploy/vps/`, `deploy/emqx/`), the one-device benchmark (`perf/`), pytest (`tests/`), and the longer write-ups (`HISTORY.md`, `PRODUCT_GUIDE.md`, `WEBRTC.md`).

## Set up the board

JetPack with Python 3.10 or newer, CUDA, and TensorRT. Two cameras (driver `auto:0`, cabin `auto:1`) and a microphone. The script reads this board's L4T and CUDA. It does not assume a power mode; `nvpmodel` is left as the image set it.

```bash
cd ~/orin-dms
cp config/dms.example.yaml config/dms.yaml
# edit config/dms.yaml:
#   mqtt.host  = VPS IP
#   cameras    if the driver is not auto:0 and the cabin is not auto:1
#   gps.lat / gps.lon if you want a fixed position on the heartbeat
#   history.ride_id if this cab is not ride-1842

cp deploy/dms.cloud.env.example /tmp/dms.env
# edit /tmp/dms.env, then:
sudo mkdir -p /etc/default
sudo cp /tmp/dms.env /etc/default/dms
#   DMS_DEVICE_ID       stable id, same one you pass to register.sh
#   DMS_MQTT_USERNAME
#   DMS_MQTT_PASSWORD

./setup_jetson.sh --full
```

`./setup_jetson.sh` without `--full` still downloads the required detectors and the VLM. `--full` also fetches the MediaPipe face landmarker, YAMNet, and Vosk. Re-running is safe. If the VLM download or the llama.cpp build fails, the detector, audio, and MQTT still run; start later with `./run.sh --no-vlm` until `python3 tools/download_models.py --vlm` succeeds.

The venv is created with `--system-site-packages` so JetPack's `tensorrt` and `python3-gi` stay visible. `onnxruntime-gpu` comes from the Jetson AI Lab index that matches this JetPack and CUDA (`JETSON_PIP_INDEX` overrides it). If that index has no wheel, CPU ONNX Runtime is installed and the detectors use the TensorRT engines built here.

Log out and back in if the script adds your user to the `video` or `audio` group.

### Register the board and enroll the driver

```bash
./register.sh --api http://<VPS>:8001 --key "$OPERATOR_KEY" --id orin-nano-01 --name "Cab A"
```

`--id` is required. The same id on a second run does not create a second cloud device. This writes `config/device-binding.json` and `config/device-media.env`. `run.sh` loads the media env itself.

```bash
python3 tools/enroll_driver.py --id 4827 --name "Driver Name" --age 28 --camera auto:0
```

`--image face.jpg` works instead of `--camera` when you already have a photo.

### Run

```bash
./run.sh
./run.sh --headless
./run.sh --webrtc
./run.sh --mqtt-host <VPS_IP> --device-id orin-nano-01
```

`--webrtc` publishes the live picture to the Guardian API. Any `main.py` flag can be passed through `run.sh`.

Guardian app: `EXPO_PUBLIC_TELEMETRY_URL=http://<VPS_IP>:8000`. Leave `EXPO_PUBLIC_MQTT_URL` empty. The phone talks to the API, not to the Jetson and not to the MQTT dashboard.

### Autostart

The unit files expect the tree at `/opt/dms` and a user named `dms`.

```bash
sudo cp -r ~/orin-dms /opt/dms
sudo chown -R dms:dms /opt/dms
sudo cp /opt/dms/deploy/dms.service /opt/dms/deploy/dms-vlm.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now dms-vlm dms
```

systemd reads secrets from `/etc/default/dms`.

## Config you edit

`config/dms.yaml` (from the example):

| Key | Meaning |
|---|---|
| `device_id` | empty uses the hostname, or `DMS_DEVICE_ID` if that is set |
| `cameras.driver.source` / `cameras.passenger.source` | `auto:N`, `csi:N`, `usb:N`, `v4l2:N`, a video file, or a still |
| `mqtt.host` | VPS IP. Port `1883` on the bench. Production is `8883` with `mqtt.tls.enabled: true` |
| `gps` | `source: fixed` plus `lat` / `lon` until a receiver is connected |
| `history.ride_id` | ride id published for the Guardian page (example `ride-1842`) |
| `vlm.endpoint` | default `http://127.0.0.1:8080/v1/chat/completions` |
| `cms.seats` | cabin seat polygons |
| `realtime.mirror` | `true` when the driver camera is mirrored |

Secrets stay in the environment, or in `/etc/default/dms` for systemd: `DMS_MQTT_USERNAME`, `DMS_MQTT_PASSWORD`, `DMS_DEVICE_ID`, `DMS_MEDIA_DEVICE_KEY`, `COCHL_PROJECT_KEY`.

## Cameras

| Source | Meaning |
|---|---|
| `auto:N` | CSI sensor N when the kernel has registered it, otherwise the Nth USB camera. Also used when a registered CSI sensor delivers no frames. |
| `csi:N` | CSI only. Falls back to USB unless `cameras.*.usb_fallback: false`. |
| `usb:N` | Nth USB camera. |
| `v4l2:N` | a specific `/dev/videoN`. |

`--camera auto|csi|usb` sets both (driver = 0, cabin = 1). `--driver` and `--passenger` override one side. A missing camera is logged once and checked again every 30 s.

```bash
python3 tools/check_env.py
.venv/bin/python -m dms.capture auto:0
```

## Models

Nothing under `models/` except `README.md` is committed. `./setup_jetson.sh` downloads them.

| File | Role |
|---|---|
| `edge_driver_model_distilled.onnx` | 8-head driver state (MobileNetV3). TensorRT FP16 engine built on the board |
| `face_detection_yunet_2023mar.onnx` | face box |
| `lbfmodel.yaml` | 68-point landmarks when MediaPipe is absent |
| `face_landmarker.task` | MediaPipe Face Mesh (optional, `--full`) |
| `object_detection_nanodet_2022nov.onnx` | phone / cup |
| `palm_detection_mediapipe_2023feb.onnx` | hands |
| `face_recognition_sface_2021dec.onnx` | driver id |
| `yamnet.tflite`, `vosk-model-small-en-us-0.15/` | optional audio (`--full`) |
| `models/vlm/*.gguf` | Qwen3.5-0.8B Q4_K_M plus the F16 vision projector |

```bash
python3 tools/download_models.py            # required detectors
python3 tools/download_models.py --vlm      # Qwen3.5-0.8B
python3 tools/download_models.py --optional # landmarker, YAMNet, Vosk
python3 tools/download_models.py --list
tools/build_engines.sh
```

Engines are not portable across TensorRT versions. Run `./setup_jetson.sh` on each board so it builds them there. Another GGUF VLM: `python3 tools/download_models.py --vlm --vlm-repo <repo> --vlm-quant <quant>`.

## Flags

`--headless`, `--fullscreen`, `--no-vlm`, `--no-audio`, `--no-mqtt`, `--webrtc`, `--no-webrtc`, `--driver`, `--passenger`, `--audio-device`, `--mqtt-host`, `--device-id`, `--duration`.

Dashboard keys: `1` driver, `2` cabin, `3` split, Tab cycles, F11 fullscreen, Ctrl+Q quits.

## What the detector reports

Defaults live in `config/dms.yaml`.

| Alert | Rule |
|---|---|
| `DISTRACTION` / `eyes_closed` | eye aspect below threshold for the hold time (threshold calibrates per driver, cap 0.21) |
| `DISTRACTION` / `head_turned` | head yaw past 30° for the hold time |
| `DISTRACTION` / `gaze_away`, `looking_down` | gaze angle past 25°, or pitch below −25° |
| `DISTRACTION` / `phone_usage` | phone in reach with a hand on it, hand at the ear, or the Phone Use head |
| `DROWSINESS`, `SMOKING`, `DRINKING` | activity heads, plus cup or bottle near the mouth |
| `SEATBELT_OFF`, `DRIVER_ABSENT` | no diagonal belt edge; no face |
| `VLM_ALERT` | VLM answer parsed into a driver category |
| `CHILD_PRESENT` | rear-seat face smaller than `cms.adult_face_ratio` and no adult face |
| `OBJECT_ON_SEAT` | bag, bottle, cup, or phone held in a seat polygon |
| `PASSENGER_AGGRESSIVE` | VLM category |
| `OCCUPANCY_CHANGE` | a seat label changes and holds |
| `SCREAM`, `ALTERCATION` | audio classifier |
| `ABUSIVE_LANGUAGE` | Vosk keywords from `config/abusive_keywords.txt` (masked in payloads) |

Seatbelt looks for a long diagonal edge across the torso. It reports Unknown when the chest is out of frame. Left and right are from the driver's point of view.

## MQTT

MQTT 5 (paho 2.x), falling back to 3.1.1. TLS and username/password are supported. Alerts are written to SQLite before any publish and deleted on PUBACK.

| Topic | QoS | Payload |
|---|---|---|
| `dms/{device_id}/alert/vision` | 1 | id, device_id, type, category, severity, confidence, timestamp, epoch_ms, description, snapshot_path, details |
| `dms/{device_id}/alert/audio` | 1 | same fields, plus `audio_path` and audio details |
| `dms/{device_id}/status` | 0, retained | heartbeat: fps, temperatures, cameras, VLM, queued alerts. Last will publishes `offline` |
| `cms/{device_id}/alert` | 1 | cabin alerts with `details.seats` and `details.objects` |
| `cms/{device_id}/status` | 0, retained | occupants and per-seat labels |

## Checks

```bash
python3 tools/check_env.py
.venv/bin/python -m dms.capture auto:0
python3 tools/validate.py --duration 120
```
