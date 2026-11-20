# Guardian app — integration guide

The Expo app talks **only** to this HTTP API (and to the LiveKit URL this API returns). Do not connect the phone to MQTT, the Jetson, or LiveKit with a secret of its own.

Interactive routes: `GET {BASE}/docs`. Machine-oriented extras: `FRONTEND_API.md`.

## Setup

```bash
EXPO_PUBLIC_TELEMETRY_URL=https://<api-host>
EXPO_PUBLIC_MQTT_URL=
```

That is the whole `.env`. **Do not** put `ride-1842`, a device id, or `MEDIA_DEVICE_KEY` in the app. `ride-1842` is a bench alias on the server, not the app id.

No trailing slash on the base URL. Leave `EXPO_PUBLIC_MQTT_URL` empty.

Production turns `GUARDIAN_AUTH_REQUIRED=1`. Then every `/v1` call except login needs:

```
Authorization: Bearer <token>
```

The live socket uses the same token as `?token=`. A local desk can leave auth off; still send the token once you have one.

Times named `at`, `startedAt`, `endedAt`, `expiresAt`, `lastNotifiedAt` are Unix epoch **milliseconds**. `updatedAt` is ISO-8601.

Do not put these in the app: `MEDIA_DEVICE_KEY`, `LIVEKIT_API_SECRET`, MQTT password, `GUARDIAN_API_KEY`, `GUARDIAN_SESSION_SECRET`.

Errors are FastAPI shape: `{ "detail": "…" }`. Common: `401` sign in, `403` not your account / not on this trip / sharing off, `404` missing, `410` this trip link has ended.

---

## Identifiers

| Id | What it is | Where the phone gets it |
|---|---|---|
| `personId` / `guardianId` | The signed-in human. Same string. | `POST /v1/session` |
| `tripId` | One journey (`trip-…`). Open this. | `GET /v1/me/trips`, push `tripId`, share `vms://trip/{tripId}` |
| `rideId` | Vehicle channel (family Honda vs a hired cab). | `trips[].rideId` after home loads |
| `deviceId` | One Jetson. Not a login. | Ride payload only |

`GET /v1/rides/{id}` accepts **either** `rideId` or `tripId`. Prefer `tripId` from home, push, and deep links.

---

## App flow

```
OTP → session token → GET /v1/me
                   → GET /v1/me/trips   (home list)
                   → GET /v1/rides/{tripId}  (open one)
                   → WS /v1/rides/{rideId}/live?token=
```

1. `POST /v1/session/otp` `{ "phone": "+91 …", "name": "Priya Shah" }`
2. Until MSG91 is configured, **`code` is in the JSON** (placeholder OTP). Show or auto-fill it. After MSG91 keys are set, SMS is sent and `code` is omitted.
3. `POST /v1/session` `{ "phone", "code" }` → `{ token, expiresAt, personId, guardianId, authRequired }`
4. Store the token. `guardianId` equals `personId`.
5. Home is **`GET /v1/me/trips`**, not a hardcoded ride. `GET /v1/me` also returns `currentTrip` (first active, else newest, else `null`).
6. Open a row with `GET /v1/rides/{trip.id}`. Use `rideId` from that trip for sockets and ride-scoped POSTs.
7. Push / deep link: open `data.tripId` or `vms://trip/{tripId}`. If live watch returns `410`, show “this trip has ended”; clips still work.

One login, two cabs: Honda trips come from `ride_members`. Hired-cab trips appear only after Meera is an occupant and Priya watches her.

---

## Screen → API

Send `Authorization: Bearer` on all of these in production.

| Screen | Call |
|---|---|
| Sign in | `POST /v1/session/otp` then `POST /v1/session` |
| Who am I | `GET /v1/me` (`personId`, `rides`, `currentTrip`) |
| Home / history | `GET /v1/me/trips` |
| Open a trip | `GET /v1/rides/{tripId}` once, then WS `/v1/rides/{rideId}/live?token=` |
| Device online | `ride.deviceState`, `ride.publisherOnline` |
| Map (phone GPS) | `POST /v1/rides/{rideId}/telemetry` |
| Alerts | `GET /v1/rides/{rideId}/alerts?startedAt=` then socket `alert` / `sos`. Ack `POST /v1/alerts/{alertId}/ack` |
| Speak | `POST /v1/rides/{rideId}/video/talk?guardianId={personId}` then `…/talk/cancel` |
| VLM text | `GET /v1/rides/{rideId}/analysis?channel=dms\|cms`, socket `analysis` |
| Live still | `GET /v1/rides/{rideId}/frames/live?channel=dms\|cms` |
| Live video | `GET /v1/rides/{rideId}/video?guardianId={personId}`. Stop `POST …/video/cancel` |
| Alert clip | `alerts[].clipId` → `GET /v1/rides/{rideId}/clips/{clipId}` |
| Record | `POST /v1/rides/{rideId}/recordings` `{ action, guardianId }` |
| Snap | `POST /v1/rides/{rideId}/snapshots` |
| SOS | `POST /v1/rides/{rideId}/sos` |
| Cabin seats | `GET /v1/rides/{rideId}/cabin` |
| Family on this car | `GET /v1/rides/{rideId}/guardians` |
| Watch Meera | `POST /v1/me/watching` / `POST /v1/me/watchers` / `POST /v1/watchers/{id}/accept` |
| I’m in this cab | `POST /v1/trips/claim` `{ "code" }` (QR from the cabin) |
| Share | `POST /v1/rides/{rideId}/share` → `vms://trip/{tripId}` |
| Push token | `POST /v1/devices/{personId}/push-token` |

There is no `PATCH` or `DELETE` for guardians, rides, or alerts. Priya cannot change Kabir’s sharing, capabilities, watch, talk, or push token (`403`).

---

## Login

### `POST /v1/session/otp`

```json
{ "phone": "+91 98450 11008", "name": "Priya Shah" }
```

```json
{ "ok": true, "personId": "g-priya", "expiresAt": 1761560300000, "code": "123456" }
```

`code` is present whenever MSG91 is not configured (including VPS). Treat it as the placeholder login OTP. Once `MSG91_AUTHKEY` and `MSG91_TEMPLATE_ID` are set, SMS is sent and `code` is omitted.

### `POST /v1/session`

```json
{ "phone": "+91 98450 11008", "code": "123456" }
```

```json
{
  "token": "<jwt>",
  "expiresAt": 1761646400000,
  "personId": "g-priya",
  "guardianId": "g-priya",
  "authRequired": true
}
```

The old `{ "key", "guardianId" }` path is desk bootstrap, not the app.

### `GET /v1/me`

```json
{
  "personId": "g-priya",
  "guardianId": "g-priya",
  "name": "Priya Shah",
  "phone": "+91 98450 11008",
  "rides": [{ "id": "ride-1842", "role": "guardian", "sharing": true, "notify": true, "watch": false, "talk": false }],
  "defaultRideId": "ride-1842",
  "authRequired": true,
  "currentTrip": {
    "id": "trip-meera-b",
    "rideId": "ride-cab-b",
    "deviceId": "orin-bus-02",
    "status": "active",
    "startedAt": 1761560000000,
    "via": "watch",
    "subjectId": "p-meera",
    "driver": { "known": true, "rosterKey": "4827", "personId": "p-emily", "name": "Emily Carter" }
  }
}
```

`defaultRideId` is a membership shortcut when she is on a family car. It is **not** an env fallback. Empty string if she has no car membership. `currentTrip` is `null` until there is a trip she may see.

### `GET /v1/me/trips`

```json
{
  "trips": [
    {
      "id": "trip-meera-b",
      "rideId": "ride-cab-b",
      "passenger": "Meera Shah",
      "status": "active",
      "startedAt": 1761560000000,
      "endedAt": null,
      "via": "watch",
      "subjectId": "p-meera",
      "driver": { "known": false, "rosterKey": "", "personId": "", "name": "" }
    }
  ]
}
```

`via` is `member` (family car) or `watch` (person she watches, and that person is an occupant). Newest `startedAt` first.

Open a row: `GET /v1/rides/{trips[].id}`. Draw the map from that Ride’s `route` / `position`.

---

## Watchers (other parent, not a one-trip share)

Persistent: Priya watches **Meera**, not “this Honda.” A new cab pages Priya only after Meera is an occupant.

- `POST /v1/me/watching` `{ "phone" }` or `{ "personId" }` — Priya asks to watch Meera (`pending` when auth is on).
- `POST /v1/me/watchers` — Meera invites Priya.
- `POST /v1/watchers/{id}/accept` — the other person accepts.
- `GET /v1/me/watching` / `GET /v1/me/watchers`

Default on the link is **notify**, not live cabin. Live watch still needs `can_watch`, sharing, and cabin consent.

A **trip share** is different: `POST /v1/rides/{rideId}/share` → `vms://trip/{tripId}` for this journey only. After the trip ends plus grace, live routes return `410`; clips stay.

---

## Occupants (I’m in this cab)

Hired cab does not page watchers until someone is on that trip.

Passenger after scanning the cabin QR:

```http
POST /v1/trips/claim
{ "code": "CABME1" }
```

Same bind: `POST /v1/trips/{tripId}/occupants`. With auth on she can only attach herself.

`GET /v1/trips/{tripId}/occupants` lists `{ personId, role, name, phone }`. `role` is `passenger` or `driver`.

Honda `ride_members` still see that car without a declare.

---

## Driver on the trip

Faces stay on the Jetson (`enroll_driver.py`). The phone only reads:

```json
"driver": { "known": true, "rosterKey": "4827", "personId": "p-emily", "name": "Emily Carter" }
```

Unknown driver: `known: false` and empty `personId`. Do not family-page the driver.

---

## Ride (open trip)

`GET /v1/rides/{tripId}` or `GET /v1/rides/{rideId}`

```json
{
  "id": "ride-cab-b",
  "tripId": "trip-meera-b",
  "deviceId": "orin-bus-02",
  "passenger": "Meera Shah",
  "safetyStatus": "safe",
  "driverState": "attentive",
  "deviceState": "online",
  "etaMin": 12,
  "speedKmh": 34.5,
  "heading": 90,
  "score": 98,
  "shareLink": "vms://trip/trip-meera-b",
  "position": { "latitude": 12.9716, "longitude": 77.5946 },
  "seats": [
    { "id": "driver", "label": "Driver", "occupied": true },
    { "id": "front", "label": "Front", "occupied": false },
    { "id": "rear-left", "label": "Rear Left", "occupied": true },
    { "id": "rear-right", "label": "Rear Right", "occupied": false }
  ],
  "updatedAt": "2026-11-18T10:15:00+00:00",
  "publisherOnline": true,
  "status": "active",
  "startedAt": 1761560000000,
  "endedAt": null,
  "route": [{ "latitude": 12.9716, "longitude": 77.5946 }],
  "driver": { "known": true, "rosterKey": "4827", "personId": "p-emily", "name": "Emily Carter" }
}
```

| Field | Values |
|---|---|
| `safetyStatus` | `safe`, `caution`, `emergency` |
| `driverState` | `attentive`, `drowsy`, `distracted`, `unavailable` |
| `deviceState` | `online` or `offline` |
| `publisherOnline` | JPEG in the last minute |
| `status` | `active` or `ended` |
| `route` | At most 200 points. `[]` = no line. One point = pin only. |

`GET /v1/rides/{rideId}?startedAt={ms}` focuses a past start on the same ride.

`GET /v1/rides/{rideId}/cabin` → `{ driverState, seats, safetyStatus }`.

Auth on: `403` `not on this trip` if she is not a member and not a watcher of an occupant.

---

## Alerts

`GET /v1/rides/{rideId}/alerts?status=all&channel=dms&startedAt={ms}`

`startedAt` limits to that trip. `status`: `all`, `open`, `emergency`, `caution`. `channel`: `dms` or `cms`.

```json
{
  "alerts": [
    {
      "id": "alert-1",
      "tripId": "trip-meera-b",
      "kind": "sos",
      "orinType": "SOS",
      "channel": "dms",
      "severity": "critical",
      "title": "SOS raised",
      "detail": "Meera Shah raised SOS.",
      "at": 1761560000000,
      "coordinate": { "latitude": 12.9716, "longitude": 77.5946 },
      "acknowledged": false,
      "clipId": "clip-abc123",
      "origin": "vehicle",
      "audience": "family"
    }
  ]
}
```

Family pages (`audience: family`) go to push. Coaching stays on the vehicle. `POST /v1/alerts/{alertId}/ack` with no body.

`clipId` is `null` until the car finishes upload (~30 s). Reload alerts before showing “no video”. Play `{BASE}` + `videoUrl` from `GET /v1/rides/{rideId}/clips/{clipId}`.

---

## VLM analysis

Not an alert. `GET /v1/rides/{rideId}/analysis?channel=dms|cms`. Driver alerts still come from the detector, not `dms.hazards`.

---

## Live stills

`GET /v1/rides/{rideId}/frames/live?channel=dms|cms` → `{ url, at }`. Load `{BASE}{url}`. `403` sharing off. `404` until the first frame. During Watch the car pauses JPEGs.

---

## Live video

1. `GET /v1/rides/{rideId}/video?guardianId={personId}&track=all` — cabin must accept.
2. Connect LiveKit to `url` with `token`. Subscribe to video `driver`, video `cabin`, audio `cabin`.
3. `POST /v1/rides/{rideId}/video/cancel` to stop.

`403` waiting for the cabin / sharing off / not allowed. `410` when the trip link has ended.

`mode: livekit` → WebRTC. `dummy` → JPEG `{BASE}{preview}?track=driver`. `local` → `GET …/video/live` JSON frames.

## Speak

`POST /v1/rides/{rideId}/video/talk?guardianId={personId}` — publish audio track `guardian-mic`. `409` if not LiveKit. Cancel does not stop Watch.

---

## WebSocket

`ws://host/v1/rides/{rideId}/live?token={jwt}`

| `type` | Payload |
|---|---|
| `telemetry` / `status` | `{ ride }` — replace local ride |
| `alert` / `sos` | `{ alert, ride }` — prepend alert |
| `analysis` | `{ channel, analysis }` |

---

## SOS and telemetry

`POST /v1/rides/{rideId}/sos` `{ passenger, latitude, longitude, source: "phone" }`

`POST /v1/rides/{rideId}/telemetry` `{ latitude, longitude, heading?, speedKmh?, etaMin? }` → Ride.

---

## Guardians on a car

`GET /v1/rides/{rideId}/guardians` — `{ id, personId, name, relationship, phone, sharing, notify, watch, talk }`.

`POST /v1/rides/{rideId}/guardians` `{ name, relationship, phone, sharing }` → `{ id }`.

`POST /v1/rides/{rideId}/guardians/{id}/sharing` toggles. `POST …/capabilities` `{ notify, watch, talk }` — only for **your** `personId` when auth is on.

---

## Share, notices, push

`POST /v1/rides/{rideId}/share` → `{ link: "vms://trip/trip-…", expiresAt, origin }`.

`GET /v1/rides/{rideId}/notices`.

`POST /v1/devices/{personId}/push-token` `{ "token": "ExponentPushToken[…]" }`.

Push `data`: `rideId`, `tripId`, `alertId`, `kind`, `severity`, `audience`. **Open `tripId`.** Family pages are distress/SOS, not coaching.

---

## Recordings and snaps

Guardian-started, not alert clips.

`POST /v1/rides/{rideId}/recordings` `{ "action": "start", "guardianId": "<personId>" }`

Stop: `POST …/recordings/{id}/cancel`. List: `GET …/recordings?guardianId=`. Play `{BASE}{videoUrl}` when `status` is `ready`.

`POST /v1/rides/{rideId}/snapshots` `{ guardianId, channel: "dms"|"cms" }`. List: `GET …/snapshots?guardianId=`.

---

## Health

`GET /health` → `{ "ok": true, "mqtt": { "connected": true } }`. The app does not need to poll it.

---

## Do not call from the app

Jetson + operator only (`MEDIA_DEVICE_KEY` / operator key):

- `POST /v1/devices` (register a board)
- `POST /v1/devices/{deviceId}/media-token`
- `POST /v1/devices/{deviceId}/video/frame`
- `POST /v1/devices/{deviceId}/video/live`
- `POST /v1/devices/{deviceId}/clips`
- `POST /v1/devices/{deviceId}/recordings/{id}`
- `GET /v1/devices/{deviceId}/trip-claim?key=` (cabin QR source)
- `POST /v1/devices/{deviceId}/drivers` (map roster id → person; no embeddings)
