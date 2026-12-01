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

Every `/v1` call except the two sign-in calls needs `Authorization: Bearer <token>`. There is no "auth off" mode. Live socket: `?token=` same JWT.

Times `at`, `startedAt`, `endedAt`, `expiresAt`, `linkedAt`, `createdAt` are Unix **milliseconds**. `updatedAt` is ISO-8601.

Errors: `{ "detail": "…" }`.

| Code | Meaning |
|---|---|
| `400` | Bad phone, missing role, or bad field. Show `detail`. |
| `401` | Session missing or ended. Go to Sign in. |
| `403` | Not on this trip, wrong role for this action (`only a guardian can do this`), or the cabin has not accepted. |
| `404` | Not found, or the cabin code is not an open trip. |
| `409` | This phone number is already registered with the other role. |
| `410` | This trip has ended. Keep history, alerts, clips. |
| `422` | Body failed validation. |

---

## Roles

One phone number is one account with **one fixed role**, chosen on first sign-in.

| Role | Can | Cannot |
|---|---|---|
| **Passenger** | Scan the cabin QR and join an open trip. See only trips she joined. Add, edit, remove her guardians by phone number. SOS. Send phone GPS. Share the trip link. See alerts and clips of her trips. | See live cabin photo/video, talk, record, snap, ack alerts. |
| **Guardian** | See trips of passengers who added her number (from the day they added it). Alerts, ack, clips, live photo, live video and talk (after cabin Accept and if the passenger allowed it), record, snap, SOS. Leave a passenger. | Scan or claim any trip. Send trip GPS. See any other trip on the same car. |

Nobody sees a trip just because it is on a car. There is no "family car" list any more.

**Linking by phone number.** The passenger adds `+91 98450 11008`. If that number is already a guardian, the link is `linked` at once. If not, it stays `pending`, and turns `linked` automatically the first time that number signs in as a guardian with OTP. No accept button.

---

## Identifiers

| Id | What it is | Where the phone gets it |
|---|---|---|
| `personId` | Signed-in human. | `POST /v1/session` |
| `role` | `passenger` or `guardian`. Fixed. | `POST /v1/session`, `GET /v1/me` |
| `tripId` | One journey (`trip-…`). Open this. | `GET /v1/me/trips`, claim, push `tripId`, `vms://trip/{tripId}` |
| `rideId` | The car's channel. Use for sockets and ride POSTs. | `trips[].rideId` |
| `deviceId` | One Jetson. Not a login. | Ride payload only |

`GET /v1/rides/{id}` accepts **either** `rideId` or `tripId`. Prefer `tripId`. With a `rideId` the server picks the open trip if you are on it, else your newest trip on that car. Do not hardcode `ride-1842`.

---

## App flow

```
Role picker → phone + name → OTP → session { token, role }
  passenger → Home: Scan cab QR · My trips · My guardians
  guardian  → Home: My passengers' trips · My passengers
```

1. `POST /v1/session/otp` `{ "phone", "name", "role" }`. Role is required for a new number.
2. Until MSG91 is set, **`code` is in the JSON** — show or auto-fill. After SMS, `code` is omitted.
3. `POST /v1/session` `{ "phone", "code" }` → store `token` and `role`. `409` means this number already has the other role: show "This number is registered as a {role}".
4. Route on `role`. Never show the scan button to a guardian.
5. Home is **`GET /v1/me/trips`**. `GET /v1/me` also has `currentTrip` (first active, else newest, else `null`).
6. Open a row with `GET /v1/rides/{trip.id}`. Use that trip's `rideId` for sockets and ride POSTs.
7. Push / deep link: open `data.tripId`. `410` → "this trip has ended"; clips still work.

### Screen → API

| Screen | Role | Call |
|---|---|---|
| Sign in | both | `POST /v1/session/otp` then `POST /v1/session` |
| Who am I | both | `GET /v1/me` |
| Home / history | both | `GET /v1/me/trips` |
| I'm in this cab | passenger | `POST /v1/trips/claim` `{ "code" }` |
| My guardians | passenger | `GET` / `POST /v1/me/guardians`, `PATCH` / `DELETE /v1/me/guardians/{id}` |
| My passengers | guardian | `GET /v1/me/passengers`, `DELETE /v1/me/passengers/{id}` |
| Open a trip | both | `GET /v1/rides/{tripId}` then WS `/v1/rides/{rideId}/live?token=` |
| Map (phone GPS) | passenger | `POST /v1/rides/{rideId}/telemetry` |
| Alerts | both | `GET /v1/rides/{rideId}/alerts?startedAt=` then socket `alert` / `sos` |
| Ack alert | guardian | `POST /v1/alerts/{alertId}/ack` |
| SOS | both | `POST /v1/rides/{rideId}/sos` |
| Cabin seats | both | `GET /v1/rides/{rideId}/cabin` |
| VLM text | both | `GET /v1/rides/{rideId}/analysis?channel=dms\|cms`, socket `analysis` |
| Live still | guardian | `GET /v1/rides/{rideId}/frames/live?channel=dms\|cms` |
| Live video | guardian | `GET /v1/rides/{rideId}/video`. Stop `POST …/video/cancel` |
| Speak | guardian | `POST /v1/rides/{rideId}/video/talk` then `…/talk/cancel` |
| Alert clip | both | `alerts[].clipId` → `GET /v1/rides/{rideId}/clips/{clipId}` |
| Record / snap | guardian | `POST /v1/rides/{rideId}/recordings`, `POST /v1/rides/{rideId}/snapshots` |
| Share | passenger | `POST /v1/rides/{rideId}/share` → `vms://trip/{tripId}` |
| Push token | both | `POST /v1/devices/{personId}/push-token` |

Removed: `/v1/me/watching`, `/v1/me/watchers`, `/v1/watchers/{id}/accept`, `/v1/rides/{rideId}/guardians` (and `…/sharing`, `…/capabilities`), `/v1/rides/{rideId}/places`, `POST /v1/trips/{tripId}/occupants`, the `guardianId` query/body fields on video, talk, recordings and snapshots (the token is who you are).

---

## Types

### Ride (`GET /v1/rides/{id}`)

```json
{
  "id": "ride-cab-b",
  "tripId": "trip-meera-b",
  "deviceId": "orin-bus-02",
  "passenger": "Meera",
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
| `passenger` | Names of passengers who claimed this trip, comma separated. `""` until someone claims. |
| `safetyStatus` | `safe`, `caution` (high/critical alert), `emergency` (SOS) |
| `driverState` | `attentive`, `drowsy`, `distracted`, `unavailable` |
| `deviceState` | `online` or `offline` |
| `publisherOnline` | JPEG in the last minute |
| `status` | `active` or `ended` |
| `score` | starts at 98; SOS −20 (floor 8); high/critical −8 (floor 46) |
| `route` | at most 200 points; `[]` no line; one point = pin only |
| `etaMin`, `speedKmh`, `heading` | number or `null` |
| `position.latitude` / `longitude` | number or `null` |

On an **ended** trip the live fields are blanked: `seats: []`, `driverState: "unavailable"`, speed/eta/heading `null`, `publisherOnline: false`, and `position` is the trip's last point.

`GET /v1/rides/{rideId}?startedAt={ms}` focuses one start. `403` `not on this trip` if you are not its passenger or a linked guardian of its passenger.

Unknown driver: `"driver": { "known": false, "rosterKey": "", "personId": "", "name": "" }`. Faces stay on the Jetson.

### Trip row (`GET /v1/me/trips`)

`{ id, rideId, deviceId, passenger, passengerId, status, startedAt, endedAt, safetyStatus, score, alertCount, start, end, driver }`. Newest first, at most 40. `passengerId` is whose trip it is (for a guardian with several passengers).

### Alert

```json
{
  "id": "alert-1",
  "tripId": "ride-cab-b",
  "kind": "sos",
  "orinType": "SOS",
  "channel": "dms",
  "severity": "critical",
  "title": "SOS raised",
  "detail": "Meera raised SOS.",
  "at": 1761560000000,
  "locationLabel": "",
  "coordinate": { "latitude": 12.9716, "longitude": 77.5946 },
  "acknowledged": false,
  "clipId": "clip-abc123",
  "evidenceId": null,
  "origin": "vehicle",
  "tripStartedAt": 1761559000000,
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

### Guardian link (passenger view)

```json
{
  "id": "link-3f9a1c2b7d",
  "status": "linked",
  "phone": "+919845011008",
  "name": "Priya",
  "relationship": "Mother",
  "guardianId": "person-8c1d2e3f4a",
  "notify": true,
  "watch": true,
  "talk": true,
  "createdAt": 1761550000000,
  "linkedAt": 1761551000000
}
```

`status`: `pending` (number not signed up as a guardian yet — show "Waiting for sign-up") or `linked`. `guardianId` is `null` while pending. `notify` / `watch` / `talk` are what this guardian may do on her trips; all default `true`. Live video starts when she taps Watch. Talk still needs the cabin's Accept.

### Passenger link (guardian view)

`{ id, passengerId, name, phone, relationship, notify, watch, talk, linkedAt }`.

### Notice

`{ id, at, title, body, guardianNames, origin }`.

---

## REST (phone)

### Sign in

**POST `/v1/session/otp`** `{ "phone": "98450 11008", "name": "Priya", "role": "guardian" }`

Phone may be 10 digits (country `+91` is added), or full `+CC…`. `role` is `passenger` or `guardian`; required for a new number. Nothing is saved until the code is proven.

```json
{ "ok": true, "phone": "+919845011008", "expiresAt": 1761560300000, "code": "123456" }
```

**POST `/v1/session`** `{ "phone": "98450 11008", "code": "123456" }`

```json
{ "token": "<jwt>", "expiresAt": 1761646400000, "personId": "person-8c1d2e3f4a", "role": "guardian", "name": "Priya", "phone": "+919845011008" }
```

- `401` wrong or expired code. Offer "send again".
- `409` `this number is registered as a passenger` — the number already has the other role. Role cannot be changed.
- `400` `role must be passenger or guardian` — new number without a role. Request a new code with the role.

On a guardian's sign-in every `pending` link naming that number becomes `linked`.

**GET `/v1/me`** `{ personId, name, phone, role, currentTrip }`. `403` `sign in again and choose passenger or guardian` means an old account without a role: send it back to the role picker and OTP.

**GET `/v1/me/trips`** `{ "trips": [ … ] }`. Passenger: trips she claimed. Guardian: trips of her linked passengers that had not ended before the passenger added her.

### Guardians (passenger only)

- **GET `/v1/me/guardians`** → `{ "guardians": [link] }`
- **POST `/v1/me/guardians`** `{ "phone", "name?", "relationship?", "notify?", "watch?", "talk?" }` → link. Same phone again updates the row. `400` own number. `409` that number is a passenger.
- **PATCH `/v1/me/guardians/{id}`** `{ "name?", "relationship?", "notify?", "watch?", "talk?" }` → link
- **DELETE `/v1/me/guardians/{id}`** → `{ "ok": true }`. She stops seeing your trips at once.

### Passengers (guardian only)

- **GET `/v1/me/passengers`** → `{ "passengers": [link] }` (linked only)
- **DELETE `/v1/me/passengers/{id}`** → `{ "ok": true }`. Leave this passenger.

### I'm in this cab (passenger only)

Cabin QR is a short hex **claim code**. It works only while that trip is open, and dies when the trip ends. A ride id or trip id is not a code.

**POST `/v1/trips/claim`** `{ "code": "A3F19C" }` → `{ ok, tripId, rideId, startedAt, occupant: { personId, role, name } }`. Her linked guardians get a push "Meera started a trip". `404` `that code is not an open trip`. `403` for a guardian.

**GET `/v1/trips/{tripId}/occupants`** — only for people allowed on that trip.

### Alerts, SOS, map, cabin

**GET `/v1/rides/{rideId}/alerts?status=all&channel=dms&startedAt={ms}`** — alerts of **that trip only**, newest first. `status`: `all` \| `open` \| `emergency` \| `caution`. `clipId` is `null` until upload (~30 s).

**POST `/v1/alerts/{alertId}/ack`** — guardian, no body → Alert with `acknowledged: true`.

**POST `/v1/rides/{rideId}/sos`** `{ "latitude?", "longitude?", "source": "phone" }` — open trip only (`410` after it ends). The name comes from the signed-in passenger.

```json
{ "id": "sos-…", "at": 1761560000000, "topic": "ride/ride-1842/sos", "origin": "device", "note": "Notified Priya", "alert": {} }
```

**POST `/v1/rides/{rideId}/telemetry`** — passenger, open trip. `{ "latitude", "longitude", "heading?", "speedKmh?", "etaMin?" }` → Ride.

**GET `/v1/rides/{rideId}/cabin`** `{ driverState, seats, safetyStatus }` — open trip only.

### Share, notices, push

**POST `/v1/rides/{rideId}/share`** — passenger → `{ link, expiresAt, origin }` (`vms://trip/trip-…`). The link opens only for people already allowed on the trip.

**GET `/v1/rides/{rideId}/notices?startedAt=`** — notices of that trip.

**POST `/v1/devices/{personId}/push-token`** — path is **your `personId`**, not the Jetson.

```json
{ "token": "ExponentPushToken[…]" }
```

`{ "ok": true }`. Push `data`: `rideId`, `tripId`, `alertId`, `kind`, `severity`, `audience`. `kind: "trip_started"` is the claim push. **Open `tripId`.** Pushes go only to linked guardians with `notify` on.

### Analysis, stills, video, talk, clips, record, snap

**GET `/v1/rides/{rideId}/analysis?channel=dms|cms`** — open trip only. Not an alert. Sides are `null` until the car publishes. Unknown channel `400`.

```json
{
  "deviceId": "orin-nano-01",
  "updatedAt": 1761560000000,
  "dms": { "scene": "…", "hazards": [], "confidence": 0.82, "observations": {}, "at": 1761560000000 },
  "cms": { "scene": "…", "hazards": [], "confidence": 0.74, "observations": {}, "at": 1761560000000 }
}
```

**GET `/v1/rides/{rideId}/frames/live?channel=dms|cms`** — guardian, open trip. `{ url, at }`. Load `{BASE}{url}` with the bearer header. `404` until the first frame.

**GET `/v1/rides/{rideId}/video?track=all`** — guardian with `watch`, open trip.

```json
{
  "url": "ws://VPS_IP:7880",
  "mode": "livekit",
  "stream": "webrtc",
  "token": "<jwt>",
  "room": "ride-1842:1761560000000",
  "tracks": ["driver", "cabin"],
  "expiresAt": 1761560900000,
  "publisherOnline": true,
  "preview": "/v1/rides/ride-1842/video/preview"
}
```

`mode: livekit` → connect LiveKit on this response and subscribe video `driver`, video `cabin`, audio `cabin`. The room is `{rideId}:{startedAt}` for the open trip. Watchers are stored for that trip only, so a token from the previous trip joins an empty room and cannot see the next one on the same cab. Every linked guardian with `watch` who calls this gets her own token for that same room. The car joins within its next poll (about 2 seconds); keep the room connection up through that gap. `403` `watch is not allowed` if the passenger turned it off. `403` `not on this trip` for anyone else. `410` trip ended. Stop: `POST …/video/cancel` leaves only you. The car keeps sending until the last guardian leaves. Talk is separate and still returns `403` `waiting for the cabin` until Accept.

**POST `/v1/rides/{rideId}/video/talk`** — guardian with `talk`. Publish audio `guardian-mic`. `409` if not LiveKit.

**GET `/v1/rides/{rideId}/clips/{clipId}`** `{ id, channel, alertId, frames: [{ at, url }], videoUrl }` — anyone on the clip's trip. Load `{BASE}` + paths with the bearer header.

**POST `/v1/rides/{rideId}/recordings`** — guardian, no body. Stop `POST …/recordings/{id}/cancel`. List `GET …/recordings?startedAt=` (your own only). Play when `status` is `ready`.

**POST `/v1/rides/{rideId}/snapshots`** `{ channel: "dms"|"cms" }` — guardian. List `GET …/snapshots?startedAt=` (your own only).

**GET `/health`** `{ "ok": true, "mqtt": { "connected": true } }` — app does not need to poll.

---

## WebSocket

`ws://host/v1/rides/{rideId}/live?token={jwt}`

Only the passenger or a linked guardian of the **open** trip can connect. Close codes: `1008` not allowed, `4410` your trip on this car has ended. When the car starts or ends a trip the server closes every socket with `4001`; reconnect once, and stop on `1008` / `4410`.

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
ws.onclose = (ev) => {
  if (ev.code === 4001) reconnect();
  else if (ev.code === 4410) showTripEnded();
};
```

---

## Fetch helpers (paste into Expo)

OTP JSON includes `code` until MSG91 is configured. Home is `GET /v1/me/trips`.

```ts
type Role = "passenger" | "guardian";

function authHeaders(token: string): HeadersInit {
  return {
    "Content-Type": "application/json",
    ...(token ? { Authorization: `Bearer ${token}` } : {}),
  };
}

async function requestOtp(base: string, phone: string, role: Role, name = "") {
  const response = await fetch(`${base}/v1/session/otp`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ phone, name, role }),
  });
  if (!response.ok) throw new Error((await response.json()).detail ?? `OTP failed (${response.status})`);
  return response.json() as Promise<{ ok: boolean; phone: string; code?: string; expiresAt: number }>;
}

async function createSession(base: string, phone: string, code: string) {
  const response = await fetch(`${base}/v1/session`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ phone, code }),
  });
  if (response.status === 409) throw new Error((await response.json()).detail);
  if (!response.ok) throw new Error(`Sign in failed (${response.status})`);
  return response.json() as Promise<{
    token: string;
    expiresAt: number;
    personId: string;
    role: Role;
    name: string;
    phone: string;
  }>;
}

async function loadHome(base: string, token: string) {
  const me = await fetch(`${base}/v1/me`, { headers: authHeaders(token) });
  if (me.status === 401 || me.status === 403) throw new Error("sign in required");
  if (!me.ok) throw new Error(`Me failed (${me.status})`);
  const trips = await fetch(`${base}/v1/me/trips`, { headers: authHeaders(token) });
  if (!trips.ok) throw new Error(`Trips failed (${trips.status})`);
  return { me: await me.json(), trips: (await trips.json()).trips };
}

async function addGuardian(base: string, token: string, phone: string, relationship = "") {
  const response = await fetch(`${base}/v1/me/guardians`, {
    method: "POST",
    headers: authHeaders(token),
    body: JSON.stringify({ phone, relationship }),
  });
  if (!response.ok) throw new Error((await response.json()).detail ?? `Add failed (${response.status})`);
  return response.json();
}

async function claimCab(base: string, token: string, code: string) {
  const response = await fetch(`${base}/v1/trips/claim`, {
    method: "POST",
    headers: authHeaders(token),
    body: JSON.stringify({ code }),
  });
  if (response.status === 404) throw new Error("That code is not an open trip.");
  if (!response.ok) throw new Error(`Claim failed (${response.status})`);
  return response.json() as Promise<{ tripId: string; rideId: string; startedAt: number }>;
}

async function openTrip(base: string, token: string, tripId: string) {
  const response = await fetch(`${base}/v1/rides/${tripId}`, { headers: authHeaders(token) });
  if (response.status === 403) throw new Error("not on this trip");
  if (!response.ok) throw new Error(`Trip failed (${response.status})`);
  return response.json();
}

async function raiseSos(base: string, token: string, rideId: string, coordinate?: { latitude: number; longitude: number }) {
  const response = await fetch(`${base}/v1/rides/${rideId}/sos`, {
    method: "POST",
    headers: authHeaders(token),
    body: JSON.stringify({ ...coordinate, source: "phone" }),
  });
  if (response.status === 410) throw new Error("this trip has ended");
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
- `POST /v1/devices/{deviceId}/trip-session` and `GET /v1/devices/{deviceId}/trip-claim?key=` (cabin QR source)
- `GET /v1/devices/{deviceId}/places`
- `POST /v1/devices/{deviceId}/drivers`
