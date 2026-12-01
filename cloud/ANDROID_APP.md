# Guardian Android app — product and screen guide

Give this file to the frontend engineer and to Cursor in the **phone app** repo. It explains who the app is for, how a journey moves from the car to the guardian's phone, which screens to build, and in what order.

Exact request and response shapes live in [`FRONTEND.md`](FRONTEND.md) in this same folder. This file is the product story and the screen flow. `FRONTEND.md` is the contract. If they disagree, follow `FRONTEND.md`.

The phone talks only to the guardian cloud over HTTPS and one WebSocket. It also connects to the LiveKit URL the cloud returns for live video. It never talks to the Jetson, never uses MQTT, and never stores the car's media key, SMS keys, or LiveKit secret.

Base URL is one env value: `EXPO_PUBLIC_TELEMETRY_URL` (no trailing slash). Leave `EXPO_PUBLIC_MQTT_URL` empty.

---

## 1. One-sentence product

A computer in the car watches the driver and the cabin. The passenger scans the cab's code to start her journey; the people she trusts follow that journey on their phones: status, map, alerts, and — only after the cabin agrees — live video or a voice into the car.

---

## 2. People and roles

The app has **two roles**. A phone number picks one the first time it signs in and keeps it. The same app binary serves both; the Home screen is different.

| Who | Role | What they do in the app |
|---|---|---|
| **Meera** | Passenger | Signs in, adds her guardians by phone number, scans the cabin QR, raises SOS. Sees only her own trips. |
| **Priya** | Guardian | Signs in with the number Meera added. Sees Meera's trips, alerts, live photo, asks for live video or talk. Never scans a code. |
| **Driver** | — | Not an app user. The car may label who is driving. Show the name only when the trip payload says `driver.known`. |
| **Vehicle** | — | Not an account. The app never asks for a device id. Being on the same car gives nobody access. |

The phone number is the link. Meera types Priya's number; when Priya signs in as a guardian with that number (OTP proves it), she is linked to Meera automatically. There is no invite to accept.

If Meera's number tries to sign in as a guardian, the server answers `409`: "This number is registered as a passenger." Do not offer a role switch.

---

## 3. Story, car to phone

1. The operator registered the Jetson to one vehicle. The app does not do this.
2. When the car is in service, the Jetson opens **one trip**. The cabin screen shows a **QR plus a short code**. That code means "I am on this trip." It is not a login code, and it stops working when the trip ends.
3. Meera opens the app, picks **Passenger**, enters phone and name, and enters the 6-digit SMS code (on a desk server the code comes back in the response).
4. Once, she adds Priya's number under **My guardians**. It shows "Waiting for sign-up" until Priya joins, then "Linked".
5. Priya opens the app, picks **Guardian**, signs in with that number. Meera appears under **My passengers** straight away.
6. In the cab Meera scans the QR or types the code. She is now on **this** trip. Priya gets a push: "Meera started a trip."
7. Priya opens that trip: safety, driver state, seats, map, alerts. Alerts are saved on the car first, then uploaded, then pushed only to Meera's linked guardians.
8. Live photo is for the guardian. **Live video and talk wait for the cabin.** Priya asks; the driver screen shows Accept or Deny. Until Accept, do not show a live room.
9. Either of them can raise SOS on this trip.
10. When the trip ends, live status and live video stop and the cabin code dies. History, alerts, and clips stay for both.

---

## 4. App flow

```
Splash
  └─ no session → Who are you? (Passenger | Guardian) → Phone + name → Enter code
  └─ session    → Home for that role

Passenger Home
  ├─ Scan cab QR         → Trip
  ├─ My trips            → Trip
  ├─ My guardians        → add by phone / edit / remove
  └─ Profile

Guardian Home
  ├─ My passengers' trips → Trip
  ├─ My passengers        → leave
  └─ Profile

Trip   (one journey)
  ├─ Status + map + seats + alerts            (both)
  ├─ SOS                                       (both, open trip)
  ├─ Phone GPS, Share                          (passenger)
  ├─ Live photo, Ask to watch, Ask to talk,
  │  Ack alert, Record, Snap                   (guardian)

Push or link vms://trip/{tripId}
  └─ open that Trip (sign in first if needed)
```

Do not start from a hardcoded demo vehicle. There are no demo people on the server any more; test with real phone numbers.

---

## 5. What to store on the phone

| Keep | Use |
|---|---|
| Session `token` and `expiresAt` | Every call. Header `Authorization: Bearer <token>`. Live socket `?token=`. |
| `role` | Which Home to show. Comes back from sign-in and `GET /v1/me`. |
| `personId` | Push registration path. |
| Last opened `tripId` and its `rideId` | Trip screen. Sockets and ride actions use `rideId`. Home, push, and links use `tripId`. |
| Push token | Register after permission, against `personId`. |

Do not store: Jetson device key, MQTT password, MSG91 keys, LiveKit API secret, or another person's session.

| Code | Show |
|---|---|
| 401 | Session ended. Go to Sign in. |
| 403 | Not on this trip, not for your role, or the cabin has not accepted. On `GET /v1/me` it means "choose a role again". |
| 404 | Not found. On claim: "That code is not an open trip." |
| 409 | This number is registered with the other role. |
| 410 | This trip has ended. Stay on history and clips. |

---

## 6. Screen by screen

### Who are you?

Two cards: **Passenger** ("Scan the cab QR, start your trip") and **Guardian** ("Follow your people's trips"). Under the button: "This number will be registered with this role." Do not say it can be changed later.

### Sign in

1. Phone and name. The chosen role is shown as a chip ("Signing in as Guardian"). Ask for a code with `{ phone, name, role }`.
2. On a desk server the response includes `code`. Fill it so testers are not blocked. With SMS on, wait for the text.
3. Submit phone + code. Save `token`, `expiresAt`, `personId`, `role`.
4. `409`: show the server's sentence and a button back to the role picker.
5. Wrong or expired code is `401`. Offer "send again".
6. Guardian only: a note under Verify — "Passengers who added this number will be linked automatically."

Calls: `POST /v1/session/otp`, then `POST /v1/session`.

### Passenger Home

Big **Scan cab QR** button on top. Below it, **My trips** (`GET /v1/me/trips`): active first, then history. Empty state: "No trips yet. Scan the code on the cab screen when you get in."

If she has no guardians yet, show a card: "Add someone who should follow your trips" → My guardians.

### Scan cab QR (passenger)

Camera scan or a text field for the short cabin code (example `A3F19C`). Success returns `tripId` and `rideId`; open that trip. `404`: "That code is not an open trip. Check the cab screen again."

Call: `POST /v1/trips/claim` `{ code }`.

### My guardians (passenger)

List rows: name (or the number), relationship, status badge — **Linked** (green) or **Waiting for sign-up** (amber). Row menu: edit relationship, switches for notify / live video / talk, remove.

Add: phone + optional name and relationship. Explain: "They'll get alerts for your trips. Live video still needs the cab to accept."

Calls: `GET`, `POST /v1/me/guardians`, `PATCH`, `DELETE /v1/me/guardians/{id}`.

### Guardian Home

Banner after sign-in when links were found: "Linked to N passengers by your phone number." Then the trip list (`GET /v1/me/trips`); each row shows the passenger name, live badge if active, start time. **No scan button anywhere.**

Empty state: "No trips yet. Ask your passenger to add this number in their app."

### My passengers (guardian)

List of passengers who added her number. Row action: **Leave** (stops seeing their trips).

Calls: `GET /v1/me/passengers`, `DELETE /v1/me/passengers/{id}`.

### Trip

Open with the **trip id** from Home, push, claim, or `vms://trip/{tripId}`. The response includes `rideId`. Keep both.

Show for both roles: `safetyStatus`, `driverState`, `deviceState`, `status`, `score`, `etaMin`, `speedKmh`, `heading`, `position`, `route`, `seats`, `driver` when known, alerts. Ended trips come back with live fields blanked.

Open the live socket while the screen is visible: `ws://<host>/v1/rides/{rideId}/live?token=<jwt>`. Close `4001` → reconnect once. Close `4410` → "This trip has ended." Close `1008` → not allowed.

Role-specific controls:

- **Passenger:** SOS, share, phone GPS upload while active ("Show this trip on the map" permission).
- **Guardian:** live photo, ask to watch, ask to talk, ack alerts, record, snap, SOS.

Hide controls the role cannot use; do not show them disabled.

### Alerts

List for this trip, newest first. Filters: all, open, emergency, caution; channel driver (`dms`) or cabin (`cms`). Guardian can ack. `clipId` null for the first half-minute: show "Clip on the way" and retry.

### Live photo, video, talk (guardian)

- Live photo: `GET /v1/rides/{rideId}/frames/live?channel=dms|cms`. `404` = no frame yet.
- **Watch**: `GET /v1/rides/{rideId}/video` on the current sign-in. Connect LiveKit with the returned token and stay until the tracks arrive (the cab joins on its next poll). `403 watch is not allowed` → "Meera turned off live video for you." Do not sign out to retry.
- **Talk**: `POST /v1/rides/{rideId}/video/talk`. `403 waiting for the cabin` → waiting until the driver accepts. Always show hang-up.

### SOS

One obvious control on an **active** trip, for both roles. Confirm before send. Include the phone location if permission was granted. `410` after the trip ends.

### Push

After sign-in, ask notification permission and register the token at `POST /v1/devices/{personId}/push-token`. Guardians receive alerts and "trip started"; `data.tripId` opens the trip.

---

## 7. Build order

1. Role picker, sign in, session storage, `401`/`409` handling.
2. Passenger Home + My guardians (add by phone, pending/linked badges).
3. Guardian Home + My passengers.
4. Scan cab QR → claim → Trip.
5. Trip: status, seats, map; live socket with close codes.
6. Alerts list, guardian ack, clips.
7. SOS (both).
8. Push: alerts and trip started.
9. Guardian live photo, then live video and talk with waiting / denied / not allowed / ended.
10. Share, record, snapshot, scene text.

---

## 8. Copy the engineer can use

| Moment | Line |
|---|---|
| Role picker footer | This number will be registered with this role. |
| Role conflict | This number is registered as a passenger. Use another number for a guardian account. |
| Guardian sign-in note | Passengers who added this number will be linked automatically. |
| Passenger Home empty | No trips yet. Scan the code on the cab screen when you get in. |
| Guardian Home empty | No trips yet. Ask your passenger to add this number in their app. |
| Pending guardian | Waiting for sign-up |
| Claim help | The code on the cab screen joins you to this ride. It is not your login code. |
| Add guardian | They'll get alerts for your trips. She can watch live video when you leave it on. |
| Watch | Connecting to the cab. Video and cabin audio play when the cameras join. |
| Trip ended | This journey is over. You can still open alerts and clips. |
| Unknown driver | Do not invent a name. |

---

## 9. Do not build

- A scan or claim button for a guardian.
- A role switch on an existing number.
- A screen that logs into the Jetson or asks for a device password. MQTT in the app.
- A hardcoded vehicle id or demo person as Home.
- A cabin Accept or Deny step before live video. Hang up when she leaves Watch, and stop when the trip ends.
- Treating driver face recognition as an account. Faces stay in the car.
- A full-trip video archive.

---

## 10. Demo check

On a desk server the OTP comes back in the response. Use two real numbers.

- Passenger signs in, adds the guardian's number → "Waiting for sign-up".
- Guardian signs in with that number → passenger shows under My passengers; passenger's row turns "Linked".
- Signing the passenger's number in as a guardian gives `409`.
- Guardian has no scan button; a direct claim call returns `403`.
- Passenger claims the cab code → guardian gets a push and sees the trip; a third account sees nothing (`403` on the trip).
- An alert appears for both. Guardian ack sticks.
- SOS flips the trip to emergency and names the guardian in the note.
- After the trip ends, the old code returns `404`, live actions return `410`, clips still open.
