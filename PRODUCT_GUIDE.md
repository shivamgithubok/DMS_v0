# Vehicle Monitoring System — Product Guide

**Audience:** writers preparing client-facing product documentation, proposals, and outreach.

This file describes **what the product is**, **how a journey works**, **what it can do**, and **what each term means**. It is a briefing, not an API or install manual.

**Product name (working):** Vehicle Monitoring System (VMS) with in-cabin Driver and Cabin Monitoring (DMS / CMS) on NVIDIA Jetson, a guardian cloud API, and a phone app for family or fleet supervisors.

---

## 1. One-line definition

An **in-vehicle safety system** that watches the **driver**, the **cabin**, and **audio** on a small computer in the car, then lets a **trusted person on a phone** see trip status, alerts, and (with consent) live cabin context — without that person logging into the vehicle computer.

---

## 2. Who it is for

| Audience | Definition |
|---|---|
| **Passenger / rider** | Person travelling in the vehicle (for example a student or hired-cab passenger). They join a trip from a cabin QR so the right family members can follow *this* journey. |
| **Guardian / watcher** | Person on a phone who is allowed to follow a rider (parent, spouse, fleet supervisor). They sign in once; they see only trips they are entitled to. |
| **Driver** | Person behind the wheel. The cabin display coaches them (eyes on the road). The system identifies a known driver when enrolled. |
| **Fleet / operator** | Organisation that installs the Jetson, registers the vehicle, and runs the cloud. They do not appear as a “login” on the passenger phone. |
| **Vehicle (device)** | One Jetson board in one cabin. It is not a user account. |

---

## 3. Glossary (use these words consistently)

Each term below is a **product definition**. Prefer these over inventing new labels.

| Term | Definition |
|---|---|
| **Device** | The in-vehicle computer (Jetson) and its cameras/mic. Identified by a `deviceId`. It publishes what the cabin sees and hears. |
| **Ride** | The **vehicle channel** — this car / this hired cab as a registered unit. Family Honda and Cab B are different rides. A ride can host many trips over time. |
| **Trip** | **One journey** with a start (and later an end). Home screens, push notifications, and share links open a **trip**, not a forever vehicle id. |
| **Person** | A human account (phone + name). After login, `personId` and `guardianId` are the same identifier. |
| **Occupant** | A person who has **declared they are in this trip** (typically by scanning the cabin QR). Occupancy for *privacy and sharing* is this claim, not only a camera seat count. |
| **Watcher** | A person linked to a rider (for example parent ↔ child). Watchers receive that rider’s trips **after** the rider is an occupant of the trip. Watching is not the same as being on the vehicle’s family list. |
| **Ride member** | Someone already attached to a **family / owned** vehicle ride. Their trips can appear at home without a QR. |
| **Claim code / cabin QR** | Short code shown on the **Jetson cabin display**. Scanning or entering it posts “I am on this trip.” It is not shown on a separate infotainment OS in this product. |
| **OTP** | One-time passcode to **sign in to the phone app**. It is not asked again for every trip. Production intends SMS; demo desks may show the code on screen. |
| **Session token** | Proof of login the phone sends with API calls. It is not the vehicle media key. |
| **DMS (Driver Monitoring System)** | Cameras and models that watch the **driver**: eyes, head, phone, drowsiness, identity, seatbelt. |
| **CMS (Cabin Monitoring System)** | Cameras and models that watch **passengers and seats**: occupancy, child visible, objects on seats. |
| **Coach view** | Default cabin screen: a large coaching line (for example “Eyes on the road”) plus the trip QR. |
| **Alert** | A time-stamped safety event (distraction, scream, SOS, and so on) stored and forwarded to entitled phones. |
| **SOS** | An emergency raised from the **phone** (or similar client), attached to a trip/ride, treated as highest severity. |
| **Consent (watch / talk)** | Cabin must **accept or deny** a guardian’s request to watch live video or speak into the cabin. Detection keeps running either way. |
| **VLM (vision-language model)** | A slower scene-understanding model that **describes** driver or cabin context in language. It does not replace the fast detector. Driver-looking VLM text is not used as a passenger-facing “you are unsafe” page by itself. |
| **Outbox** | On-device queue so alerts are **not lost** if the network drops; they upload in order when the link returns. |
| **Live still / live video** | Latest camera picture or a short live stream for a guardian **after** entitlement and, for video, cabin consent. Not a full-trip recording stored forever. |
| **Alert clip** | A short video around an alert, kept as evidence with the alert. |
| **Sharing** | A guardian setting: if sharing is off, others cannot use that person’s watch/talk/push capabilities as if they were that person. |

Do **not** tell clients that the phone talks to MQTT or to the Jetson directly. The phone talks only to the **guardian cloud API**.

---

## 4. What is in the box (system pieces)

```
Driver camera + cabin camera + microphone
        ↓
Jetson in the vehicle (DMS + CMS + cabin display)
        ↓  MQTT (store-and-forward)
Cloud API + database
        ↓  HTTPS / WebSocket
Guardian phone app
```

| Piece | Definition | Role |
|---|---|---|
| **Edge unit** | Jetson software (`orin-dms`) | Captures sensors, detects events, shows coach + QR, uploads alerts. |
| **Cabin HMI** | PySide dashboard on the vehicle screen | Driver coaching, DMS/CMS views, trip QR, accept/deny watch and talk. |
| **Cloud API** | Guardian service | Accounts, trips, entitlements, alerts, clips, live media tokens, SOS. |
| **Broker** | MQTT server | Vehicle-to-cloud uplink. Not used by the consumer phone app. |
| **Phone app** | Expo / guardian client | Login, trip list, map, alerts, SOS, watch/talk (with consent). |

---

## 5. Process (how a real journey runs)

Use this as the **client story**. Each step has a definition.

### 5.1 Install and register the vehicle

**Process:** Operator mounts cameras and microphone, installs the Jetson image, gives the board a **device id**, and registers it so the cloud knows which **ride** (vehicle channel) that board belongs to.

**Definition:** Registration binds **one physical cabin computer** to **one vehicle channel**. Without this, the phone has nothing to open.

### 5.2 People exist as persons, not as “the car login”

**Process:** A guardian requests an OTP on their phone number, confirms the code, and receives a session. The same person can later be a rider, a watcher, or both.

**Definition:** **Identity is the human**, not the Jetson. The vehicle never “knows Priya’s password.” It only reports cabin facts; the cloud maps *who may see which trip*.

### 5.3 A trip starts

**Process:** When the vehicle is in service, the edge unit opens (or continues) an **active trip** on that ride/device. The cloud can mint a **claim code** for that trip.

**Definition:** A **trip** is one countable journey. Home, QR, and notifications attach to this journey so yesterday’s cab is not mixed with today’s.

### 5.4 The rider joins this trip (QR)

**Process:** The cabin screen shows a **QR and claim code**. The rider (or the app acting for them) submits the code. They become an **occupant** of that trip.

**Definition:** **Claiming** is how a hired or shared cabin is tied to a person. Family-owned rides may already list members; hired cabs typically need this step so the parent is not watching the wrong car.

### 5.5 Watchers attach to the rider, not to every car

**Process:** A parent and child (for example) form a **watcher** relationship (invite / accept). After the child is an occupant of Cab B, the parent’s home list can include **that trip**.

**Definition:** **Watching a person** ≠ **owning the vehicle**. Priya follows Meera’s journeys; she does not automatically see every trip of a random cab.

### 5.6 Monitoring runs for the whole trip

**Process:** Fast models watch eyes, head, phone, seats, objects. Audio watches scream, altercation, abusive keywords. A slower VLM adds scene language. The driver sees coach text. Alerts go to the outbox, then the cloud, then entitled phones.

**Definition:** **Monitoring** is continuous on the vehicle. **Notification** is only to people allowed on that trip.

### 5.7 Guardian opens the trip on the phone

**Process:** Sign in → **My trips** → open one trip → live status, map, alerts. Optional: request live video or talk (cabin Accept/Deny). Optional: SOS from the phone.

**Definition:** The phone is a **remote safety console** for entitled trips, not a second copy of the Jetson UI.

### 5.8 Trip ends

**Process:** The trip is marked ended. Live watch should explain that the journey is over; stored alerts and clips can still be reviewed according to retention.

**Definition:** **Ended** means the live link is closed; it does not mean evidence is instantly deleted.

---

## 6. Features (client-facing), each with a definition

### 6.1 Driver monitoring (DMS)

**Definition:** Real-time understanding of whether the **driver** is present, identified (if enrolled), looking at the road, drowsy, on the phone, smoking, drinking, or unbelted.

**What the client should understand:** This is the primary *driving safety* camera path, typically ≥15 frames per second on the edge unit, independent of the phone app.

| Feature | Definition |
|---|---|
| **Eyes / drowsiness** | Eye-aspect and model heads detect prolonged eye closure or drowsy appearance. |
| **Head pose and gaze** | Head turn, looking down, or gaze away from the road beyond set angles and times. |
| **Phone use** | Phone in reach with a hand, at the ear, or classified as phone-use, held for a short confirmation time. |
| **Seatbelt (driver)** | Missing diagonal belt edge for a sustained period. |
| **Driver absent** | No face for a sustained period. |
| **Driver identity** | Match to an enrolled roster on this vehicle (face embedding). Used to label *who is driving*, not to log into the phone app. |
| **Coach line** | Large on-screen guidance for the driver (for example eyes on the road, or the latest coaching phrase). |

### 6.2 Cabin monitoring (CMS)

**Definition:** Understanding **who and what is in the passenger cabin**, at a lower rate than the driver detector.

| Feature | Definition |
|---|---|
| **Occupancy / seat map** | Seats labelled empty, adult, child, or unknown from camera geometry and face size. |
| **Child present** | A small (child-scale) face with no adult face, held for a few seconds. **Not** a “child left in parked car” product claim unless you add that separately. |
| **Object on seat** | Bag, bottle, cup, or phone whose position sits in a seat zone. |
| **Occupancy change** | A seat label that changes and stays changed. |

### 6.3 Cabin audio

**Definition:** Microphone events that indicate distress or conflict, independent of cameras.

| Feature | Definition |
|---|---|
| **Scream** | Short window with a high screaming score. |
| **Altercation** | Sustained loud or overlapping voices. |
| **Abusive language** | On-device keyword spotting from a closed word list (masked in uploaded text). |

### 6.4 Scene language (VLM)

**Definition:** Periodic natural-language description of driver or cabin scene, used to enrich analysis and some cabin categories (for example aggression or unattended child as *language* categories). It is slower than the detector and is **throttled** if the board is hot, slow, or low on memory.

### 6.5 Durable uplink

**Definition:** Every alert is written on the vehicle **before** the network is trusted. If 4G fails, events queue and drain in order. Clients can say “store-and-forward,” not “best-effort only while online.”

### 6.6 Cabin human–machine interface

**Definition:** The vehicle screen the driver (and passenger, for QR) actually see.

| Feature | Definition |
|---|---|
| **Coach mode** | Default: coaching sentence + trip QR. |
| **DMS mode** | Instrument layout: driver video, identity, face, activity, gaze, alerts. |
| **CMS mode** | Cabin video, trip QR, seats, objects. |
| **Split mode** | Driver and cabin side by side. |
| **Watch / talk prompt** | Accept or Deny when a guardian asks to see or speak. |

### 6.7 Trusted trip and family safety (cloud + phone)

**Definition:** Rules for **who may see which journey**.

| Feature | Definition |
|---|---|
| **OTP login** | Prove the phone number once per session. |
| **My trips** | Home list of journeys this person may see (member trips and/or occupant + watcher trips). |
| **Cabin QR / claim** | Bind a person to the **current** vehicle journey. |
| **Watchers** | Person-to-person follow relationship (invite / accept). |
| **Ride members** | People already on a family vehicle’s ride. |
| **Share link** | `vms://trip/{tripId}` style link to a **trip**, not a raw device secret. |
| **Push notifications** | Alerts/SOS to tokens of people entitled to that trip (not every registered guardian on earth). |

### 6.8 Remote presence (after entitlement)

**Definition:** Ways a guardian **experiences** the trip without sitting in the car.

| Feature | Definition |
|---|---|
| **Live status** | Safety status, driver state, device online/offline, score, seats summary. |
| **Map / telemetry** | Position when the phone or vehicle provides GPS. |
| **Alert list and ack** | History of events; guardian can acknowledge. |
| **Alert clip** | Short video evidence tied to an alert. |
| **Live stills** | Latest driver or cabin JPEG. |
| **Live video** | Stream after cabin **watch** consent. |
| **Talk** | Guardian voice into the cabin after **talk** consent. |
| **Record / snapshot** | Guardian-triggered capture on the vehicle, subject to the same access rules. |
| **SOS** | Rider or guardian emergency flag on the trip. |

### 6.9 What this product is **not** (say this so clients are not oversold)

| Not claimed | Why |
|---|---|
| Full-trip 4G video archive | Too large; product keeps **stills, clips, metadata**. |
| Phone talking to MQTT / Jetson | Security and simplicity: **API only**. |
| QR on a third-party infotainment OS | QR is on the **Jetson PySide cabin UI**. |
| Automatic SMS in every deployment | OTP **flow** exists; production SMS is an operator integration. |
| “Child left behind in parked vehicle” as a certified ADAS function | CMS **child visible in cabin while monitoring runs** is the current definition. |
| The Jetson confirming a passenger’s legal identity the way a phone login does | Occupant claim is **self-declaration via code**; driver ID is a **face roster** on the board. |

---

## 7. Working functions (what actually runs)

Writers can turn each function into a “How it works” subsection. **Function** here means a working capability, not a programming API.

### 7.1 Sense

| Function | Definition | Typical inputs |
|---|---|---|
| **Capture** | Continuously grab the latest driver frame, cabin frame, and microphone window. Old frames are dropped so the detector never waits on a backlog. | CSI/USB cameras, USB/I2S mic |
| **Real-time detect** | Compute driver face, landmarks, eye opening, head pose, gaze, phone/hand/cup, seatbelt, identity. | Driver camera |
| **Cabin monitor** | Estimate seats, occupant types, objects in seat polygons. | Cabin camera, ~2 Hz |
| **Audio classify** | Score scream / fight-like sound; spot configured abusive words. | Microphone |
| **VLM request** | Occasionally send a frame and receive a short scene sentence / categories. | HTTP to on-board or local VLM server |

### 7.2 Decide

| Function | Definition |
|---|---|
| **Rule hold times** | An event must last long enough (for example eyes closed > ~1.5–2.5 s) so a blink is not an alert. |
| **Debounce / cooldown** | The same alert is not spammed every frame. |
| **Severity and score** | Cloud maps events to caution/emergency and adjusts a simple trip score (SOS hits harder than a distraction). |
| **Qualification** | Some vision events can be held or dropped if they do not meet product rules (implementation exists; treat “qualified alert” as “alert we are willing to page on”). |

### 7.3 Present in the cabin

| Function | Definition |
|---|---|
| **Paint dashboard** | Scale a fixed design to the physical screen (including ~7″ cabin displays). |
| **Show trip QR** | Poll the cloud for the open trip’s claim code; draw a scannable QR and the code in plain text. |
| **Consent buttons** | Record Accept/Deny for watch or talk without stopping detection. |

### 7.4 Move data off the vehicle

| Function | Definition |
|---|---|
| **Alert publish** | Write SQLite outbox, publish MQTT, delete only after broker acknowledgement. |
| **Trip list publish** | Retain a trip summary for the vehicle so history can survive a reboot. |
| **Media upload** | Clips, stills, recordings, talk playback use the cloud with a **device key** (never put that key in the consumer app). |
| **GPS sample** | Optional fixed or live position for the trip map. |

### 7.5 Authorise in the cloud

| Function | Definition |
|---|---|
| **Issue session** | OTP → bearer token for a person. |
| **List my trips** | Filter journeys by ride membership **or** (occupant + accepted watcher). |
| **Claim trip** | Redeem cabin code → occupant row. |
| **Watchers CRUD-lite** | Invite, accept; no “edit someone else’s sharing.” |
| **Gate ride reads** | `403` if you are not allowed on that trip/ride; `410` if the live trip has ended. |
| **Push fan-out** | Notify tokens of people who should hear this trip’s SOS/alerts. |

### 7.6 Consume on the phone

| Function | Definition |
|---|---|
| **Home** | `My trips` — not a hardcoded demo vehicle id. |
| **Open trip** | Snapshot of status, then a live socket for new alerts and analysis. |
| **Act** | SOS, ack, talk request, video request, share, telemetry. |

---

## 8. Alert catalogue (names to use in client docs)

Times and thresholds are **defaults**; fleets can retune. Severity in the app may group several of these.

**Driver / vision**

| Name | Plain definition |
|---|---|
| Eyes closed / drowsiness | Driver’s eyes shut or drowsy appearance for too long. |
| Head turned / gaze away / looking down | Attention not on the road for too long. |
| Phone usage | Phone involved in the driver’s hands or ear. |
| Smoking / drinking | Model or cup-near-mouth evidence held for a few seconds. |
| Seatbelt off | Driver belt not visible long enough. |
| Driver absent | No driver face. |

**Cabin / vision**

| Name | Plain definition |
|---|---|
| Child present | Child-scale face without an adult face in view. |
| Object on seat | Object left in a seat zone. |
| Occupancy change | Who is sitting where has changed. |
| Passenger aggressive | Cabin scene language indicating aggression (VLM category). |

**Audio**

| Name | Plain definition |
|---|---|
| Scream | Sudden screaming. |
| Altercation | Prolonged or overlapping shouting. |
| Abusive language | Matched forbidden words (content masked upstream). |

**Human / phone**

| Name | Plain definition |
|---|---|
| SOS | Explicit emergency from an entitled app user on that trip. |

---

## 9. Privacy and trust (language for clients)

| Principle | Definition |
|---|---|
| **Least data off-box** | Fast inference stays on the Jetson; the cloud stores events, metadata, stills, and short clips — not an endless full-trip movie. |
| **Entitlement** | Cameras always run for **in-cabin safety**; **remote viewing and talking** require trip rights and cabin consent. |
| **No shared vehicle password on the phone** | Families never receive the device media key. |
| **Trip-scoped sharing** | A parent sees Meera’s **claimed** cab trip, not every camera in the fleet. |
| **Driver roster ≠ passenger login** | Enrolling “Asha as driver 4827” does not create Meera’s phone account. |

---

## 10. Example story (use in outreach)

1. Cab B is a registered **device** on a **ride**.  
2. A **trip** starts; the Jetson screen shows a **QR**.  
3. **Meera** signs in with **OTP**, scans the QR, and becomes an **occupant**.  
4. **Priya** already **watches** Meera; Cab B now appears in Priya’s **My trips**.  
5. The **DMS** coaches the driver; if the driver uses a phone, an **alert** is stored on the board, uploaded, and can notify Priya.  
6. Priya may ask to **watch** or **talk**; the cabin **Accepts** or **Denies**.  
7. Meera can raise **SOS** from the phone.  
8. When the trip **ends**, live watch stops; the trip remains in history as allowed.

---

## 11. Suggested documentation set for the writer

| Deliverable | This guide’s job |
|---|---|
| One-pager / sales | Sections 1, 2, 6, 10 |
| User guide (guardian) | Sections 3, 5.2–5.8, 6.7–6.8, 10 |
| User guide (driver / cabin) | Sections 6.1–6.2, 6.6, 5.4 |
| Fleet / operator overview | Sections 4, 5.1, 7.4, 9 |
| FAQ | Section 6.9 and glossary |
| OTP / SMS setup | Section 13 |

Engineer-level API and MQTT details live elsewhere (`cloud/FRONTEND.md`, `README.md`). Do not copy those secrets or topic names into client PDFs.

---

## 12. Status note for honest outreach

This briefing matches the **implemented prototype**: Jetson in-cabin stack, guardian API (trips, occupants, watchers, OTP session via **MSG91 SMS**, QR claim source), and PySide cabin QR. Confirm with engineering before promising: certified ADAS, child-left-behind, or a second QR on OEM infotainment.

---

## 13. MSG91 account, Authkey, and OTP template

**Definition:** MSG91 is the **SMS provider**. The guardian **backend** generates the 6-digit login OTP and asks MSG91 to deliver it. The **phone app never holds** `MSG91_AUTHKEY` or `MSG91_TEMPLATE_ID`.

Official help:

- Signup / panel: [https://msg91.com](https://msg91.com) → [https://control.msg91.com](https://control.msg91.com)
- Authkey: [Where can I find my authentication key?](https://msg91.com/help/api/where-can-i-find-my-authentication-ke)
- OTP setup: [Step-by-step process to configure OTP](https://msg91.com/help/sendotp/step-by-step-process-to-configure-otp)
- India DLT: [Implement DLT in SMS](https://msg91.com/help/dlt-registration-in-india/step-by-step-guide-to-implement-dlt-in-sms)

### 13.1 Create the MSG91 account

1. Open [https://msg91.com](https://msg91.com) and **Sign up** (company email + Indian mobile is typical).
2. Verify email and the registered mobile (they send an OTP for the panel itself).
3. Complete company / GST details if the panel asks. Add **wallet credit** (OTP SMS is paid).
4. Log in at [https://control.msg91.com](https://control.msg91.com).

### 13.2 India DLT (required to send OTP SMS in India)

Without DLT, Authkey exists but SMS to Indian numbers is blocked.

1. Register the **entity** on a telecom DLT portal (Jio / Vi / Airtel / BSNL DLT — pick one).
2. Register a **Header / Sender ID** (6-character, for example `VMSGRD`).
3. Register an **SMS content template** for login OTP. The variable MSG91 injects is **`##OTP##`**. Example copy:

   `Your Elevatics VMS login code is ##OTP##. It expires in 5 minutes. Do not share this code.`

4. Wait for DLT **Approved**.
5. In MSG91: map **Entity ID**, **Header**, and **content template** (SMS → DLT / template mapping). Help: [Map SMS Content Template](https://msg91.com/help/dlt-registration-in-india/map-sms-content-template-on-msg91-api-panel).

Demo / international sandbox without Indian DLT will not reliably deliver to `+91` numbers.

### 13.3 Create the OTP template (this is `MSG91_TEMPLATE_ID`)

1. In the panel open **OTP** (SendOTP), not the generic “campaign SMS” flow.
2. **Create template**. Body must include **`##OTP##`** (exactly that token).
3. Attach the approved DLT header / template where the form asks.
4. Save. Copy the template id (long hex string). That value is **`MSG91_TEMPLATE_ID`**.

### 13.4 Create the Authkey (this is `MSG91_AUTHKEY`)

1. Top bar (or username menu) → **Authkey**.
2. Verify with OTP on the **registered** mobile.
3. **Create New**:
   - **Name:** `vms-guardian-api` (letters/numbers only, no special characters).
   - **Where are you integrating:** API / backend.
   - **Rule:** allow **OTP** (or all transactional SMS). A rule that blocks OTP will make login fail with `502`.
   - **IP security:** default is **on**. Render / cloud hosts change outbound IPs. Either **whitelist** the API server IPs or **turn IP security off** for this key (staging). If IP lock is on and Render is not listed, SMS fails.
4. **Create** → **copy the key once**. Store it as **`MSG91_AUTHKEY`**. Do not commit it to git or put it in the Expo app.

Disable a leaked key with **Authkey status**; mint a new one.

### 13.5 Put keys only on the guardian API

In `cloud/.env` or Render env (never in the phone `.env`):

```bash
MSG91_AUTHKEY=<paste Authkey>
MSG91_TEMPLATE_ID=<paste OTP template id>
MSG91_COUNTRY=91
MSG91_OTP_EXPIRY_MIN=5
GUARDIAN_AUTH_REQUIRED=1
SEED_DEMO=0
```

Restart the API. Then `POST /v1/session/otp` with a real Indian number. The JSON must **not** contain `code`. The handset should receive the SMS. Sign in with `POST /v1/session` `{ "phone", "code" }`.

Local desk without MSG91: `SEED_DEMO=1` or leave `GUARDIAN_AUTH_REQUIRED` off — the API still **echoes** `code` in JSON for testers.

### 13.6 What each secret is (definitions)

| Name | Definition | Who sees it |
|---|---|---|
| **Authkey** | MSG91 API password for *this* product. | Guardian API only |
| **Template ID** | Which DLT-approved OTP text MSG91 sends. Must contain `##OTP##`. | Guardian API only |
| **OTP code** | Six digits our backend generated. MSG91 only **delivers** it. | User’s SMS inbox; hashed on our server ~5 minutes |
| **Session token** | Login proof after OTP succeeds. | Phone app (`Authorization: Bearer`) |

### 13.7 Common failures

| Symptom | Likely cause |
|---|---|
| `503 SMS is not configured` | Authkey or template id missing, and production auth is on |
| `502 SMS send failed` | Bad Authkey, IP whitelist, empty wallet, or DLT/template mismatch |
| SMS never arrives | DLT not approved, `##OTP##` missing, or number not `91` + 10 digits |
| JSON still has `code` | `SEED_DEMO=1` or auth left off (desk mode) |
