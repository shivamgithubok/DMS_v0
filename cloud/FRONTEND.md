# Guardian app — one integration guide

Share **this file** with the Expo team. The phone talks only to this HTTP API (and to the LiveKit URL the API returns). It does not connect to MQTT, the Jetson, or LiveKit with its own secret.

Try routes: `{BASE}/docs`. Health: `{BASE}/health`.

---

## Setup

```bash
EXPO_PUBLIC_TELEMETRY_URL=http://<VPS_IP>:8001
EXPO_PUBLIC_MQTT_URL=
```

That is the whole `.env`. No trailing slash. Leave MQTT empty. Do not put `ride-1842`, a device id, `MEDIA_DEVICE_KEY`, MQTT passwords, MSG91 keys, `LIVEKIT_API_SECRET`, `GUARDIAN_API_KEY`, or `GUARDIAN_SESSION_SECRET` in the app.

| Stack | App base | Notes |
|---|---|---|
| **DEV (Android now)** | `http://<VPS_IP>:8001` | OTP JSON includes `code` until MSG91 is set. Jetson MQTT is `:1884` (not for the app). |
| Backup | `http://<VPS_IP>:8000` | Do not point a new build here. |
| Local desk | `http://127.0.0.1:8000` | |

DEV may leave `GUARDIAN_AUTH_REQUIRED` off. Still send `Authorization: Bearer <token>` after login. Live socket: `?token=` same JWT.

Times `at`, `startedAt`, `endedAt`, `expiresAt`, `lastNotifiedAt` are Unix **milliseconds**. `updatedAt` is ISO-8601.

Errors: `{ "detail": "…" }`. `401` sign in, `403` not your account / not on this trip / sharing off, `404` missing, `410` this trip link has ended, `422` bad body.

---

## Identifiers

| Id | What it is | Where the phone gets it |
|---|---|---|
| `personId` / `guardianId` | Signed-in human. Same string. | `POST /v1/session` |
| `tripId` | One journey (`trip-…`). Open this. | `GET /v1/me/trips`, push `tripId`, `vms://trip/{tripId}` |
| `rideId` | Vehicle channel (family Honda vs hired cab). | `trips[].rideId` |
| `deviceId` | One Jetson. Not a login. | Ride payload only |

`GET /v1/rides/{id}` accepts **either** `rideId` or `tripId`. Prefer `tripId` from home, push, and deep links. Do not hardcode `ride-1842`.

---

## App flow

```
OTP → session token → GET /v1/me
                   → GET /v1/me/trips   (home)
                   → GET /v1/rides/{tripId}
                   → WS /v1/rides/{rideId}/live?token=
```

1. `POST /v1/session/otp` `{ "phone", "name" }`
2. Until MSG91 is set, **`code` is in the JSON** — show or auto-fill. After SMS, `code` is omitted.
3. `POST /v1/session` `{ "phone", "code" }` → store `token`. `guardianId` equals `personId`.
4. Home is **`GET /v1/me/trips`**. `GET /v1/me` also has `currentTrip` (first active, else newest, else `null`).
5. Open a row with `GET /v1/rides/{trip.id}`. Use that trip’s `rideId` for sockets and ride POSTs.
6. Push / deep link: open `data.tripId`. Live `410` → “this trip has ended”; clips still work.

Honda trips come from `ride_members`. Hired-cab trips appear only after the passenger is an occupant and you watch them.

There is no `PATCH` or `DELETE` for guardians, rides, or alerts. You cannot change another person’s sharing, capabilities, watch, talk, or push token (`403`).

### Screen → API

| Screen | Call |
|---|---|
| Sign in | `POST /v1/session/otp` then `POST /v1/session` |
| Who am I | `GET /v1/me` |
| Home / history | `GET /v1/me/trips` |
| Open a trip | `GET /v1/rides/{tripId}` then WS `/v1/rides/{rideId}/live?token=` |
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
| Watch someone | `POST /v1/me/watching` / `POST /v1/me/watchers` / `POST /v1/watchers/{id}/accept` |
| I’m in this cab | `POST /v1/trips/claim` `{ "code" }` (cabin QR) |
| Share | `POST /v1/rides/{rideId}/share` → `vms://trip/{tripId}` |
| Push token | `POST /v1/devices/{personId}/push-token` |

---

## Types

### Ride (`GET /v1/rides/{id}`)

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
| `safetyStatus` | `safe`, `caution` (high/critical alert), `emergency` (SOS) |
| `driverState` | `attentive`, `drowsy`, `distracted`, `unavailable` |
| `deviceState` | `online` or `offline` |
| `publisherOnline` | JPEG in the last minute |
| `status` | `active` or `ended` |
| `score` | starts at 98; SOS −20 (floor 8); high/critical −8 (floor 46) |
| `route` | at most 200 points; `[]` no line; one point = pin only |
| `etaMin`, `speedKmh`, `heading` | number or `null` |
| `position.latitude` / `longitude` | number or `null` |

Seat `id`: `driver` \| `front` \| `rear-left` \| `rear-right`.

`GET /v1/rides/{rideId}?startedAt={ms}` focuses a past start. Auth on: `403` `not on this trip` if she is not a member and not a watcher of an occupant.

Unknown driver: `"driver": { "known": false, "rosterKey": "", "personId": "", "name": "" }`. Do not family-page the driver. Faces stay on the Jetson.

### Alert

```json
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
  "locationLabel": "",
  "coordinate": { "latitude": 12.9716, "longitude": 77.5946 },
  "acknowledged": false,
  "clipId": "clip-abc123",
  "evidenceId": null,
  "origin": "vehicle",
  "audience": "family"
}
```

| Field | Values |
|---|---|
| `kind` | `distraction`, `drowsiness`, `sos`, `seat_occupancy`, `suspicious_activity`, `harsh_braking`, `route_deviation` |
| `channel` | `dms` (driver / audio) or `cms` (cabin) |
| `severity` | `info`, `low`, `medium`, `high`, `critical` (SOS always `critical`; seat occupancy `info`) |
| `origin` | `device` (phone SOS) or `vehicle` |
| `audience` | `family` goes to push; coaching stays on the vehicle |

### Guardian / notice

Guardian: `{ id, personId, name, relationship, phone, sharing, notify, watch, talk, lastNotifiedAt }`. `lastNotifiedAt` is `null` until an SOS includes them.

Notice: `{ id, at, title, body, guardianNames, origin }`.

---

## REST (phone)

Bearer on `/v1` except `POST /v1/session` and `POST /v1/session/otp`. JWT `sub` is the person id.

### Login

OTP: `POST /v1/session/otp` with `{ "phone", "name" }` — the API mints a 6-digit code (5 min, one use); on DEV the same JSON returns `"code"` so you can sign in without SMS; then `POST /v1/session` with `{ "phone", "code" }` to get the token.

**POST `/v1/session/otp`** `{ "phone": "+91 98450 11008", "name": "Priya Shah" }`

```json
{ "ok": true, "personId": "g-priya", "expiresAt": 1761560300000, "code": "123456" }
```

**POST `/v1/session`** `{ "phone": "+91 98450 11008", "code": "123456" }`

```json
{ "token": "<jwt>", "expiresAt": 1761646400000, "personId": "g-priya", "guardianId": "g-priya", "authRequired": true }
```

Wrong/expired code: `401`. Empty `token` + `expiresAt: 0` means the host has no `GUARDIAN_SESSION_SECRET`. Desk `{ "key", "guardianId" }` is not the app.

**GET `/v1/me`** — person, membership `rides`, `defaultRideId` (membership shortcut or `""`), `currentTrip` or `null`.

**GET `/v1/me/trips`** — `{ "trips": [ { id, rideId, passenger, status, startedAt, endedAt, via, subjectId, driver } ] }`. `via` is `member` or `watch`. Newest first.

### Watchers (person, not “this Honda”)

Default on the link is **notify**, not live cabin. Live still needs `can_watch`, sharing, and cabin consent.

- `POST /v1/me/watching` `{ "phone" }` or `{ "personId" }` — ask to watch them (`pending` when auth is on; desk auto-`accepted`)
- `POST /v1/me/watchers` — invite someone to watch you
- `POST /v1/watchers/{id}/accept` — the other person accepts
- `GET /v1/me/watching` / `GET /v1/me/watchers`

Trip share is different: `POST /v1/rides/{rideId}/share` → `{ link, expiresAt, origin }` (`vms://trip/trip-…`). After the trip ends plus grace, live returns `410`; clips stay.

### Occupants (I’m in this cab)

Cabin QR is a short hex **claim code** (not `g-priya`). The token is who joins.

**POST `/v1/trips/claim`** `{ "code": "A3F19C" }` → `{ ok, tripId, rideId, occupant: { personId, role, name, phone } }`. With auth on she can only attach herself.

Same bind: `POST /v1/trips/{tripId}/occupants` `{ "personId" }`. List: `GET /v1/trips/{tripId}/occupants`.

Honda members still see that car without a declare.

### Alerts, SOS, map, cabin

**GET `/v1/rides/{rideId}/alerts?status=all&channel=dms&startedAt={ms}`** — newest first. `status`: `all` \| `open` \| `emergency` \| `caution`. `clipId` is `null` until upload (~30 s).

**POST `/v1/alerts/{alertId}/ack`** — no body → Alert with `acknowledged: true`.

**POST `/v1/rides/{rideId}/sos`** `{ "passenger", "latitude", "longitude", "source": "phone" }` (all optional)

```json
{ "id": "sos-…", "at": 1761560000000, "topic": "ride/ride-1842/sos", "origin": "device", "note": "Notified Priya Shah", "alert": {} }
```

**POST `/v1/rides/{rideId}/telemetry`** `{ "latitude", "longitude", "heading?", "speedKmh?", "etaMin?" }` → Ride. Lat/lon required.

**GET `/v1/rides/{rideId}/cabin`** `{ driverState, seats, safetyStatus }`.

### Family, share, notices, push, places

**GET `/v1/rides/{rideId}/guardians`** `{ "guardians": [ … ] }` (empty list, no 404).

**POST `/v1/rides/{rideId}/guardians`** `{ "name", "relationship", "phone", "sharing" }` → `{ "id" }`.

**POST `…/guardians/{id}/sharing`** toggles. **POST `…/capabilities`** `{ notify, watch, talk }` — only your `personId` when auth is on.

**GET `/v1/rides/{rideId}/notices`**. **POST `/v1/rides/{rideId}/places`** `{ name, lat, lon, radiusM }` (optional).

**POST `/v1/devices/{personId}/push-token`** — path is **`g-priya`**, not the Jetson.

```json
{ "token": "ExponentPushToken[…]", "ride_id": "ride-1842" }
```

`{ "ok": true }`. Push `data`: `rideId`, `tripId`, `alertId`, `kind`, `severity`, `audience`. **Open `tripId`.**

### Analysis, stills, video, talk, clips, record, snap

**GET `/v1/rides/{rideId}/analysis?channel=dms|cms`** — not an alert. Sides are `null` until the car publishes. Unknown channel `400`.

```json
{
  "deviceId": "orin-nano-01",
  "updatedAt": 1761560000000,
  "dms": { "scene": "…", "hazards": [], "confidence": 0.82, "observations": {}, "at": 1761560000000 },
  "cms": { "scene": "…", "hazards": [], "confidence": 0.74, "observations": {}, "at": 1761560000000 }
}
```

**GET `/v1/rides/{rideId}/frames/live?channel=dms|cms`** `{ url, at }`. Load `{BASE}{url}`. `403` sharing off. `404` until the first frame.

**GET `/v1/rides/{rideId}/video?guardianId={personId}&track=all`**

```json
{
  "url": "ws://VPS_IP:7880",
  "mode": "livekit",
  "stream": "webrtc",
  "token": "<jwt>",
  "room": "ride-1842",
  "tracks": ["driver", "cabin"],
  "expiresAt": 1761560900000,
  "publisherOnline": true,
  "preview": "/v1/rides/ride-1842/video/preview"
}
```

`mode: livekit` → connect LiveKit, subscribe video `driver`, video `cabin`, audio `cabin`. `dummy` → JPEG `{BASE}{preview}?track=driver`. `403` cabin / sharing. `410` trip ended. Stop: `POST …/video/cancel`.

**POST `/v1/rides/{rideId}/video/talk?guardianId={personId}`** — publish audio `guardian-mic`. `409` if not LiveKit.

**GET `/v1/rides/{rideId}/clips/{clipId}`** `{ id, channel, alertId, frames: [{ at, url }], videoUrl }`. Play `{BASE}` + paths.

**POST `/v1/rides/{rideId}/recordings`** `{ "action": "start", "guardianId" }`. Stop `POST …/recordings/{id}/cancel`. List `GET …/recordings?guardianId=`. Play when `status` is `ready`.

**POST `/v1/rides/{rideId}/snapshots`** `{ guardianId, channel: "dms"|"cms" }`.

**GET `/health`** `{ "ok": true, "mqtt": { "connected": true } }` — app does not need to poll.

---

## WebSocket

`ws://host/v1/rides/{rideId}/live?token={jwt}`

Keep it open. Ignore sending text. Close to leave.

| `type` | When | Payload |
|---|---|---|
| `telemetry` | phone telemetry | `{ ride }` |
| `status` | vehicle heartbeat | `{ ride }` |
| `alert` | vehicle alert | `{ alert, ride }` |
| `analysis` | VLM slice | `{ channel, analysis }` |
| `sos` | phone SOS or vehicle SOS | `{ alert, ride, notified? }` |

Replace local ride on `telemetry` / `status`. Prepend alert on `alert` / `sos`.

```js
const ws = new WebSocket(`${base.replace(/^http/, "ws")}/v1/rides/${rideId}/live?token=${token}`);
ws.onmessage = (ev) => {
  const msg = JSON.parse(ev.data);
  if (msg.type === "telemetry" || msg.type === "status") setRide(msg.ride);
  else if (msg.type === "alert" || msg.type === "sos") {
    setRide(msg.ride);
    prependAlert(msg.alert);
  }
};
```

---

## Fetch helpers (paste into Expo)

OTP JSON includes `code` until MSG91 is configured. Home is `GET /v1/me/trips`.

```ts
function authHeaders(token: string): HeadersInit {
  return {
    "Content-Type": "application/json",
    ...(token ? { Authorization: `Bearer ${token}` } : {}),
  };
}

async function requestOtp(base: string, phone: string, name = "") {
  const response = await fetch(`${base}/v1/session/otp`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ phone, name }),
  });
  if (!response.ok) throw new Error(`OTP failed (${response.status})`);
  return response.json() as Promise<{ ok: boolean; personId: string; code?: string; expiresAt: number }>;
}

async function createSession(base: string, phone: string, code: string) {
  const response = await fetch(`${base}/v1/session`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ phone, code }),
  });
  if (!response.ok) throw new Error(`Sign in failed (${response.status})`);
  return response.json() as Promise<{
    token: string;
    expiresAt: number;
    personId: string;
    guardianId: string;
    authRequired: boolean;
  }>;
}

async function loadHome(base: string, token: string) {
  const me = await fetch(`${base}/v1/me`, { headers: authHeaders(token) });
  if (me.status === 401) throw new Error("sign in required");
  if (!me.ok) throw new Error(`Me failed (${me.status})`);
  const trips = await fetch(`${base}/v1/me/trips`, { headers: authHeaders(token) });
  if (!trips.ok) throw new Error(`Trips failed (${trips.status})`);
  return { me: await me.json(), trips: (await trips.json()).trips };
}

async function openTrip(base: string, token: string, tripId: string) {
  const response = await fetch(`${base}/v1/rides/${tripId}`, { headers: authHeaders(token) });
  if (response.status === 410) throw new Error("this trip link has ended");
  if (response.status === 403) throw new Error("not on this trip");
  if (!response.ok) throw new Error(`Trip failed (${response.status})`);
  return response.json();
}

async function raiseSos(
  base: string,
  token: string,
  rideId: string,
  coordinate: { latitude: number; longitude: number },
  passenger?: string,
) {
  const response = await fetch(`${base}/v1/rides/${rideId}/sos`, {
    method: "POST",
    headers: authHeaders(token),
    body: JSON.stringify({
      passenger,
      latitude: coordinate.latitude,
      longitude: coordinate.longitude,
      source: "phone",
    }),
  });
  if (!response.ok) throw new Error(`SOS failed (${response.status})`);
  return response.json();
}
```

---

## Do not call from the app

Jetson / operator only (`MEDIA_DEVICE_KEY` or operator key):

- `POST /v1/devices` (register a board)
- `POST /v1/devices/{deviceId}/media-token`
- `POST /v1/devices/{deviceId}/video/frame` and `…/video/live`
- `POST /v1/devices/{deviceId}/clips` and `…/recordings/{id}`
- `GET /v1/devices/{deviceId}/trip-claim?key=` (cabin QR source)
- `POST /v1/devices/{deviceId}/drivers`
