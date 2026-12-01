#!/usr/bin/env python3
"""Render the iOS guardian/passenger screen board. Blue mono lines are API notes."""

from pathlib import Path

OUT = Path(__file__).with_name("guardian-ios-ui.html")
SCREENS: list[tuple[str, str, str]] = []


def add(sid: str, filename: str, label: str, inner: str) -> None:
    SCREENS.append((sid, filename, label, inner))


def ic(name: str, size: int = 24) -> str:
    p = {
        "home": '<path d="M4 10.6 12 4l8 6.6V20a1 1 0 0 1-1 1h-5.2v-6.2H10.2V21H5a1 1 0 0 1-1-1z"/>',
        "bell": '<path d="M6 9.2a6 6 0 0 1 12 0c0 4.2 1.6 5.6 1.6 5.6H4.4S6 13.4 6 9.2z"/><path d="M10 18.6a2 2 0 0 0 4 0"/>',
        "people": '<path d="M8.2 11.2a2.6 2.6 0 1 0 0-5.2 2.6 2.6 0 0 0 0 5.2zM16.4 10.4a2.2 2.2 0 1 0 0-4.4 2.2 2.2 0 0 0 0 4.4z"/><path d="M3.6 19.2v-1.1c0-2.2 2-3.6 4.6-3.6s4.6 1.4 4.6 3.6v1.1"/><path d="M13 14.7c1.8.3 4.2 1.3 4.2 3.4v1.1"/>',
        "person": '<circle cx="12" cy="8" r="3.2"/><path d="M5.2 19.2v-1c0-2.6 2.6-4.4 6.8-4.4s6.8 1.8 6.8 4.4v1"/>',
        "back": '<path d="M14.5 5.5 8 12l6.5 6.5"/>',
        "next": '<path d="M9.5 5.5 16 12l-6.5 6.5"/>',
        "video": '<rect x="3.5" y="6.5" width="12" height="11" rx="2"/><path d="M15.5 10.5 20.5 8v8l-5-2.5z"/>',
        "cam": '<path d="M4 8.5h3l1.4-2h7.2L17 8.5h3a1 1 0 0 1 1 1v8a1 1 0 0 1-1 1H4a1 1 0 0 1-1-1v-8a1 1 0 0 1 1-1z"/><circle cx="12" cy="13" r="2.6"/>',
        "mic": '<rect x="9" y="3.5" width="6" height="10" rx="3"/><path d="M6.5 11.5a5.5 5.5 0 0 0 11 0M12 17v3.2M9 20.2h6"/>',
        "sos": '<circle cx="12" cy="12" r="8"/><path d="M12 8v5M12 16.2h.01"/>',
        "share": '<path d="M12 4v10"/><path d="M8 8l4-4 4 4"/><path d="M6 12.5V19a1 1 0 0 0 1 1h10a1 1 0 0 0 1-1v-6.5"/>',
        "pin": '<path d="M12 21s6-5.2 6-10a6 6 0 1 0-12 0c0 4.8 6 10 6 10z"/><circle cx="12" cy="11" r="1.8"/>',
        "clock": '<circle cx="12" cy="12" r="8"/><path d="M12 8v4.5l3 2"/>',
        "photo": '<rect x="4" y="5" width="16" height="14" rx="2"/><circle cx="9" cy="10" r="1.4"/><path d="M4 15.5 9 12l3 2.5 2.5-2 5.5 4"/>',
        "dot": '<circle cx="12" cy="12" r="4" fill="currentColor" stroke="none"/>',
    }[name]
    return (
        f'<svg class="ic" width="{size}" height="{size}" viewBox="0 0 24 24" '
        f'fill="none" stroke="currentColor" stroke-width="1.8" '
        f'stroke-linecap="round" stroke-linejoin="round">{p}</svg>'
    )


def status(light: bool = False) -> str:
    cls = "status light" if light else "status"
    return f"""
    <div class="{cls}">
      <span class="time">16:28</span>
      <span class="island"></span>
      <span class="sys">
        <svg width="17" height="12" viewBox="0 0 17 12" fill="currentColor"><rect x="0" y="7" width="3" height="5" rx="0.6"/><rect x="4.5" y="5" width="3" height="7" rx="0.6"/><rect x="9" y="2.5" width="3" height="9.5" rx="0.6"/><rect x="13.5" y="0" width="3" height="12" rx="0.6"/></svg>
        <svg width="16" height="12" viewBox="0 0 16 12" fill="currentColor"><path d="M8 2.2c2.4 0 4.6.9 6.2 2.4l-1.3 1.3A6.7 6.7 0 0 0 8 4.2a6.7 6.7 0 0 0-4.9 1.7L1.8 4.6A8.6 8.6 0 0 1 8 2.2z"/><path d="M8 5.6c1.5 0 2.8.6 3.8 1.5L10.5 8.4A3.6 3.6 0 0 0 8 7.4c-.9 0-1.8.3-2.5 1L4.2 7.1A5.4 5.4 0 0 1 8 5.6z"/><circle cx="8" cy="10.4" r="1.3"/></svg>
        <svg width="25" height="12" viewBox="0 0 25 12"><rect x="0.5" y="0.5" width="21" height="11" rx="2.5" stroke="currentColor" fill="none"/><rect x="2" y="2" width="14" height="8" rx="1" fill="currentColor"/><path d="M23 4.2v3.6c.8-.3 1.4-1 1.4-1.8s-.6-1.5-1.4-1.8z" fill="currentColor"/></svg>
      </span>
    </div>"""


def safe() -> str:
    return '<div class="safe"><i></i></div>'


def api(text: str) -> str:
    return f'<div class="api"><i>API</i><span>{text}</span></div>'


def titles(title: str, sub: str = "") -> str:
    sub_html = f'<p class="sub">{sub}</p>' if sub else ""
    return f'<div class="titles"><h1>{title}</h1>{sub_html}</div>'


def nav(back: str) -> str:
    return f'<div class="nav"><span class="back">{ic("back", 20)}{back}</span></div>'


GUARDIAN_TABS = [
    ("home", "Home"),
    ("bell", "Alerts"),
    ("people", "People"),
    ("person", "You"),
]
PASSENGER_TABS = [
    ("home", "Home"),
    ("clock", "Rides"),
    ("people", "Guardians"),
    ("person", "You"),
]


def tabbar(active: str, who: str) -> str:
    items = GUARDIAN_TABS if who == "g" else PASSENGER_TABS
    bits = []
    for name, label in items:
        on = " on" if label == active else ""
        badge = '<i class="badge"></i>' if who == "g" and label == "Alerts" else ""
        bits.append(
            f'<div class="tab{on}"><span class="tic">{ic(name)}{badge}</span>{label}</div>'
        )
    return f'<div class="tabbar">{"".join(bits)}<i class="homeind"></i></div>'


def shell(body: str, tab: str | None = None, who: str = "g", dark: bool = False) -> str:
    foot = tabbar(tab, who) if tab else safe()
    cls = " dark" if dark else ""
    return f'<div class="screen{cls}">{body}{foot}</div>'


def avatar(letter: str, tone: str) -> str:
    return f'<div class="av {tone}">{letter}</div>'


def pill(text: str, tone: str) -> str:
    return f'<span class="pill {tone}">{text}</span>'


def map_svg(mode: str) -> str:
    if mode == "ended":
        route, puck, halo = "#C7C7CC", "#8E8E93", "rgba(142,142,147,.18)"
    else:
        route, puck, halo = "#007AFF", "#1C1C1E", "rgba(255,149,0,.22)"
    return f"""
    <svg class="map" viewBox="0 0 390 250" preserveAspectRatio="xMidYMid slice">
      <rect width="390" height="250" fill="#E7EDF2"/>
      <ellipse cx="78" cy="168" rx="54" ry="30" fill="#D7E7D6"/>
      <ellipse cx="312" cy="58" rx="46" ry="26" fill="#D7E7D6"/>
      <g stroke="#F8FAFB" stroke-linecap="square">
        <path d="M-10 48 H410" stroke-width="16"/>
        <path d="M-10 118 H410" stroke-width="20"/>
        <path d="M-10 186 H410" stroke-width="14"/>
        <path d="M58 -10 V270" stroke-width="14"/>
        <path d="M148 -10 V270" stroke-width="18"/>
        <path d="M246 -10 V270" stroke-width="14"/>
        <path d="M328 -10 V270" stroke-width="12"/>
      </g>
      <g stroke="#F8FAFB" stroke-width="6">
        <path d="M0 82 H390"/><path d="M0 152 H390"/>
        <path d="M104 0 V250"/><path d="M198 0 V250"/><path d="M286 0 V250"/>
      </g>
      <path d="M24 186 C 80 178, 120 162, 160 156 S 210 148, 236 146" fill="none" stroke="{route}" stroke-width="4" stroke-linecap="round"/>
      <g transform="translate(236 146)">
        <circle r="16" fill="{halo}"/>
        <circle r="11" fill="#fff"/>
        <path d="M0 -7.2 L6.2 6.2 L0 3.1 L-6.2 6.2 Z" fill="{puck}" transform="rotate(-18)"/>
      </g>
    </svg>"""


def ride_sheet(ended: bool = False, passenger: bool = False) -> str:
    if ended:
        head = f"""
        <div class="kicker">Passenger</div>
        <div class="who">Meera</div>
        <div class="meta">{pill("Ended", "neutral")} <span class="quiet">Thu 26 Nov · score 60</span></div>
        <p class="copy">This journey is over. You can still open alerts and clips.</p>
        {api("GET /v1/rides/{tripId} — speed, seats, camera blanked")}
        <div class="group" style="margin-top:10px">
          <div class="row link"><div class="growtxt"><b>Alerts</b><small>Clips still open</small></div>{ic("next", 18)}</div>
          <div class="sep"></div>
          <div class="row link"><div class="growtxt"><b>Notices</b><small>SOS and share notes</small></div>{ic("next", 18)}</div>
        </div>
        {api("Live actions return 410. WS closes 4410.")}
        """
        return head
    if passenger:
        actions = f"""
        <div class="tiles">
          <div class="tile">{ic("share", 22)}<b>Share</b><em>POST /v1/rides/{{rideId}}/share</em></div>
          <div class="tile sos">{ic("sos", 22)}<b>SOS</b><em>POST /v1/rides/{{rideId}}/sos</em></div>
        </div>
        <div class="group" style="margin-top:8px">
          <div class="row">
            <div class="growtxt"><b>Show on the map</b><small>This phone’s location, while the trip is open</small></div>
            <div class="sw"><i></i></div>
          </div>
        </div>
        {api("POST /v1/rides/{rideId}/telemetry")}
        <div class="group" style="margin-top:8px">
          <div class="row link"><div class="growtxt"><b>Alerts</b><small>View only · no acknowledge</small></div>{ic("next", 18)}</div>
          <div class="sep"></div>
          <div class="row link"><div class="growtxt"><b>Notices</b><small>SOS and share notes</small></div>{ic("next", 18)}</div>
        </div>
        """
        kicker = "Your trip"
        name = "On a ride"
    else:
        actions = f"""
        <div class="tiles">
          <div class="tile">{ic("video", 22)}<b>Watch</b><em>GET /v1/rides/{{rideId}}/video</em></div>
          <div class="tile">{ic("photo", 22)}<b>Photo</b><em>GET /v1/rides/{{rideId}}/frames/live</em></div>
          <div class="tile">{ic("mic", 22)}<b>Talk</b><em>POST /v1/rides/{{rideId}}/video/talk</em></div>
          <div class="tile sos">{ic("sos", 22)}<b>SOS</b><em>POST /v1/rides/{{rideId}}/sos</em></div>
        </div>
        <div class="group" style="margin-top:8px">
          <div class="row link"><div class="growtxt"><b>Alerts <span class="hint">3 open</span></b></div>{ic("next", 18)}</div>
          <div class="sep"></div>
          <div class="row link"><div class="growtxt"><b>Snaps &amp; recordings</b></div>{ic("next", 18)}</div>
          <div class="sep"></div>
          <div class="row link"><div class="growtxt"><b>Notices</b></div>{ic("next", 18)}</div>
        </div>
        """
        kicker = "Passenger"
        name = "Meera"
    seats = """
      <div class="sh"><span>Seats</span><span class="ap">GET /v1/rides/{rideId}/cabin</span></div>
      <div class="seats">
        <div class="seat in"><b>Driver</b><span>In</span></div>
        <div class="seat out"><b>Front</b><span>Empty</span></div>
        <div class="seat in"><b>Rear L</b><span>In</span></div>
        <div class="seat out"><b>Rear R</b><span>Empty</span></div>
      </div>"""
    scene = """
      <div class="sh"><span>Scene</span><span class="ap">GET /v1/rides/{rideId}/analysis</span></div>
      <div class="group scene">
        <div><b>Driver</b> Looking forward, focused.</div>
        <div><b>Cabin</b> Passenger looking at a phone.</div>
      </div>"""
    return f"""
      <div class="kicker">{kicker}</div>
      <div class="who">{name}</div>
      <div class="meta">{pill("Caution", "caution")} {pill("Distracted", "bad")} {pill("Online", "ok")}</div>
      <div class="quiet driverline">{"35 min · Emily Carter, driver" if not passenger else "35 min so far"}</div>
      <div class="stats">
        <div><b>60</b><span>Score</span></div>
        <div><b>34</b><span>km/h</span></div>
        <div><b>12</b><span>min ETA</span></div>
      </div>
      {api("GET /v1/rides/{tripId} · WS /v1/rides/{rideId}/live")}
      {seats}
      {scene}
      {actions}
    """


def build() -> None:
    # 1 role
    add(
        "phone-role",
        "01-who.png",
        "Shared · Who are you — the number keeps one role",
        shell(
            status()
            + titles("Who are you?", "Pick the role this phone number will keep.")
            + """
            <div class="pad">
              <div class="choice">
                <div class="cicon">"""
            + ic("pin", 22)
            + """</div>
                <div class="growtxt"><b>Passenger</b><small>Scan the cab QR and start your trip.</small></div>
                """
            + ic("next", 18)
            + """
              </div>
              <div class="choice">
                <div class="cicon blue">"""
            + ic("people", 22)
            + """</div>
                <div class="growtxt"><b>Guardian</b><small>Follow trips of people who added your number.</small></div>
                """
            + ic("next", 18)
            + """
              </div>
              <p class="footnote">This number will be registered with this role.</p>
              """
            + api("POST /v1/session/otp · body.role = passenger | guardian")
            + """
            </div>"""
        ),
    )

    # 2 sign in
    add(
        "phone-signin",
        "02-sign-in.png",
        "Shared · Your number — ask for the SMS code",
        shell(
            status()
            + nav("Back")
            + titles("Your number", "Signing in as Guardian.")
            + """
            <div class="pad">
              <div class="chip">Guardian</div>
              <div class="group" style="margin-top:14px">
                <div class="field"><span>Phone</span><b>+91 98450 11008</b></div>
                <div class="sep"></div>
                <div class="field"><span>Name</span><b>Priya</b></div>
              </div>
              <p class="footnote">Passengers who added this number will be linked automatically.</p>
              <div class="btn">Send code</div>
              """
            + api("POST /v1/session/otp · { phone, name, role }")
            + api("409 · this number is registered as a passenger")
            + """
            </div>"""
        ),
    )

    # 3 otp
    add(
        "phone-otp",
        "03-code.png",
        "Shared · Enter code — create the session",
        shell(
            status()
            + nav("Back")
            + titles("Enter the code", "Sent to +91 98450 11008")
            + """
            <div class="pad">
              <div class="digits">
                <i>4</i><i>8</i><i>2</i><i>9</i><i>1</i><i class="cur">6</i>
              </div>
              <div class="btn" style="margin-top:22px">Continue</div>
              <div class="textbtn">Send again</div>
              """
            + api("POST /v1/session · { phone, code }")
            + api("Saves token, role, personId · 401 wrong or expired code")
            + """
            </div>"""
        ),
    )

    # 4 guardian home
    add(
        "phone-g-home",
        "04-guardian-home.png",
        "Guardian · Home — the live trip, then the ride list",
        shell(
            status()
            + titles("Home", "Priya")
            + """
            <div class="pad">
              <div class="banner">Linked to 2 passengers by your phone number</div>
              """
            + api("GET /v1/me/passengers")
            + """
              <div class="sh"><span>Now</span></div>
              <div class="hero">
                <div class="row" style="padding:0">
                  """
            + avatar("M", "m")
            + """
                  <div class="growtxt"><b>Meera</b><small>On a ride · 35 min so far</small></div>
                  """
            + pill("Live", "ok")
            + """
                </div>
                <div class="pills">"""
            + pill("Caution", "caution")
            + pill("Distracted", "bad")
            + pill("Online", "ok")
            + """</div>
                <div class="btn">Open ride</div>
                """
            + api("GET /v1/me · currentTrip · then GET /v1/rides/{tripId}")
            + """
              </div>
              <div class="sh"><span>Rides</span><span class="ap">GET /v1/me/trips</span></div>
              <div class="group">
                <div class="row link">
                  """
            + avatar("M", "m")
            + """
                  <div class="growtxt"><b>Meera</b><small>Ended · Thu 26 Nov · score 60 · Caution · 2 alerts</small></div>
                  """
            + ic("next", 18)
            + """
                </div>
                <div class="sep inset"></div>
                <div class="row link">
                  """
            + avatar("M", "m")
            + """
                  <div class="growtxt"><b>Meera</b><small>Ended · Wed 25 Nov · score 74 · 0 alerts</small></div>
                  """
            + ic("next", 18)
            + """
                </div>
              </div>
            </div>""",
            tab="Home",
        ),
    )

    # 5 empty
    add(
        "phone-g-empty",
        "05-guardian-empty.png",
        "Guardian · Home empty — no scan, no camera",
        shell(
            status()
            + titles("Home", "Priya")
            + """
            <div class="empty">
              <svg width="148" height="88" viewBox="0 0 148 88" fill="none" stroke="#1C1C1E" stroke-width="2.2">
                <path d="M18 58h112a6 6 0 0 0 6-6V46a8 8 0 0 0-3-6L116 24a10 10 0 0 0-8-4H48a10 10 0 0 0-8 4L15 40a8 8 0 0 0-3 6v6a6 6 0 0 0 6 6z"/>
                <path d="M40 20 52 36h44L84 20"/>
                <circle cx="42" cy="64" r="10"/><circle cx="106" cy="64" r="10"/>
              </svg>
              <h2>No trips yet</h2>
              <p>Ask your passenger to add this number in their app.</p>
              """
            + api("GET /v1/me/trips → trips: []")
            + """
              <p class="footnote">There is no cab code on a guardian phone.</p>
            </div>""",
            tab="Home",
        ),
    )

    # 6 ride
    add(
        "phone-g-ride",
        "06-guardian-ride.png",
        "Guardian · Ride — status, map, seats, scene, actions",
        shell(
            f"""
            <div class="mapstage">
              {map_svg("live")}
              {status()}
              <div class="backpill">{ic("back", 18)} Rides</div>
            </div>
            <div class="sheet"><div class="grabber"></div>
              {ride_sheet(False, False)}
            </div>
            """
        ),
    )

    # 7 ended
    add(
        "phone-g-ended",
        "07-ride-ended.png",
        "Guardian · Ride ended — history stays, live stops",
        shell(
            f"""
            <div class="mapstage short">
              {map_svg("ended")}
              {status()}
              <div class="backpill">{ic("back", 18)} Rides</div>
            </div>
            <div class="sheet"><div class="grabber"></div>
              {ride_sheet(True, False)}
            </div>
            """
        ),
    )

    # 8 live
    add(
        "phone-g-live",
        "08-live.png",
        "Guardian · Live — cameras after Watch",
        shell(
            status(light=True)
            + f"""
            <div class="livenav"><span class="back light">{ic("back", 20)} Ride</span><b>Live</b><span></span></div>
            <div class="pad tight">
              <div class="seg"><span class="on">Both</span><span>Driver</span><span>Cabin</span></div>
              <div class="videos">
                <div class="vid warm">
                  <i class="tag">Driver</i>
                  <svg viewBox="0 0 200 120"><circle cx="100" cy="48" r="18" fill="#3a332e"/><ellipse cx="100" cy="108" rx="36" ry="28" fill="#3a332e"/></svg>
                  <p>The driver is looking forward with a focused expression.</p>
                </div>
                <div class="vid cool">
                  <i class="tag">Cabin</i>
                  <svg viewBox="0 0 200 120"><circle cx="100" cy="48" r="18" fill="#2c333c"/><ellipse cx="100" cy="108" rx="36" ry="28" fill="#2c333c"/></svg>
                  <p>The passenger is looking at a phone.</p>
                </div>
              </div>
              <div class="pills center">"""
            + pill("Distracted", "bad")
            + pill("Online", "ok")
            + pill("Cameras on", "ok")
            + f"""</div>
              {api("GET /v1/rides/{rideId}/video · tracks driver, cabin")}
              {api("Scene text · WS analysis · GET /analysis?channel=dms|cms")}
            </div>
            <div class="controls">
              <div><span class="ctl end">{ic("video", 20)}</span><small>End</small><em>POST …/video/cancel</em></div>
              <div><span class="ctl">{ic("mic", 20)}</span><small>Talk</small><em>POST …/video/talk</em></div>
              <div><span class="ctl">{ic("cam", 20)}</span><small>Snap</small><em>POST …/snapshots</em></div>
            </div>
            """,
            dark=True,
        ),
    )

    # 9 waiting
    add(
        "phone-g-wait",
        "09-live-waiting.png",
        "Guardian · Connecting — cab is joining this trip",
        shell(
            status()
            + nav("Ride")
            + """
            <div class="empty">
              <div class="halo">"""
            + ic("video", 32)
            + """</div>
              <h2>Connecting</h2>
              <p>The cab joins this trip’s room in a moment. Stay on this screen.</p>
              <div class="btn ghost">Cancel request</div>
              """
            + api("GET /v1/rides/{rideId}/video → token for this trip room")
            + api("Talk waits the same way · POST /v1/rides/{rideId}/video/talk")
            + api("Cancel · POST /v1/rides/{rideId}/video/cancel")
            + """
            </div>"""
        ),
    )

    # 10 denied
    add(
        "phone-g-denied",
        "10-video-off.png",
        "Guardian · Video off — passenger turned watch or talk off",
        shell(
            status()
            + nav("Ride")
            + """
            <div class="empty">
              <div class="halo red">"""
            + ic("video", 32)
            + """</div>
              <h2>Live video is off</h2>
              <p>Meera turned off live video for you. Talk stays off if that switch is off too.</p>
              """
            + api("GET /video → 403 watch is not allowed")
            + api("POST /video/talk → 403 talk is not allowed")
            + """
              <p class="footnote">She changes this under Guardians on her phone.</p>
            </div>"""
        ),
    )

    # 11 photo
    add(
        "phone-g-photo",
        "11-live-photo.png",
        "Guardian · Live photo — one still, not the video room",
        shell(
            status()
            + nav("Ride")
            + titles("Live photo", "A still from the car. Not the live room.")
            + """
            <div class="pad">
              <div class="seg"><span class="on">Driver</span><span>Cabin</span></div>
              <div class="still">
                <svg viewBox="0 0 360 200"><rect width="360" height="200" fill="#1c1c1e"/><circle cx="180" cy="78" r="28" fill="#3a332e"/><ellipse cx="180" cy="168" rx="54" ry="40" fill="#3a332e"/></svg>
                <p>The driver is looking forward with a focused expression.</p>
              </div>
              """
            + api("GET /v1/rides/{rideId}/frames/live?channel=dms|cms")
            + api("404 until the first frame · load the url with the bearer token")
            + """
            </div>"""
        ),
    )

    # 12 sos
    add(
        "phone-sos",
        "12-sos.png",
        "Both · SOS confirm — from the open ride",
        shell(
            f"""
            <div class="dim">
              {status()}
              <div class="alertbox">
                <h3>Send SOS?</h3>
                <p>This marks the trip as emergency and notifies the people linked to it.</p>
                <div class="locline"><span>Include this phone’s location</span><div class="sw sm"><i></i></div></div>
                <div class="alertbtns"><span class="go">Send SOS</span><span>Cancel</span></div>
              </div>
              <div class="pad">
                {api("POST /v1/rides/{rideId}/sos · { latitude?, longitude?, source: phone }")}
                {api("410 after the trip ends · safetyStatus becomes emergency")}
              </div>
            </div>
            """
        ),
    )

    # 13 alerts
    add(
        "phone-g-alerts",
        "13-alerts.png",
        "Guardian · Alerts — this ride only, with acknowledge",
        shell(
            status()
            + titles("Alerts", "Meera · this ride · 3 open")
            + """
            <div class="pad">
              <div class="seg"><span class="on">All</span><span>Open</span><span>Caution</span><span>Emergency</span></div>
              <div class="seg" style="margin-top:8px"><span class="on">Both</span><span>Driver</span><span>Cabin</span></div>
              """
            + api("GET /v1/rides/{rideId}/alerts?status=all&amp;startedAt=")
            + """
              <p class="tiny">status caution = info, low, medium. emergency = high, critical. channel dms = driver, cms = cabin.</p>
              <div class="acard">
                <div class="atop"><i class="rd"></i><div class="growtxt"><b>Eyes off the road</b><small>Just now · High · Open · Clip on the way</small></div><span class="ack">Acknowledge</span></div>
                """
            + api("POST /v1/alerts/{alertId}/ack · clipId null, retry")
            + """
              </div>
              <div class="acard">
                <div class="atop"><i class="rd"></i><div class="growtxt"><b>Phone while driving</b><small>1 min ago · High · Open · Clip ready</small></div><span class="ack">Clip</span></div>
                """
            + api("GET /v1/rides/{rideId}/clips/{clipId}")
            + """
              </div>
              <div class="acard done">
                <div class="atop"><i class="gy"></i><div class="growtxt"><b>Harsh braking</b><small>8 min ago · Acknowledged</small></div></div>
              </div>
            </div>""",
            tab="Alerts",
        ),
    )

    # 14 clip
    add(
        "phone-g-clip",
        "14-clip.png",
        "Both · Clip — evidence for one alert",
        shell(
            status()
            + nav("Alerts")
            + titles("Clip", "Eyes off the road · Driver")
            + """
            <div class="pad">
              <div class="still tall">
                <svg viewBox="0 0 360 220"><rect width="360" height="220" fill="#161616"/><circle cx="180" cy="86" r="26" fill="#3a332e"/><ellipse cx="180" cy="176" rx="52" ry="36" fill="#3a332e"/><text x="16" y="28" fill="#fff" font-size="13" font-family="Noto Sans">16:27</text></svg>
              </div>
              <div class="group" style="margin-top:12px">
                <div class="row"><div class="growtxt"><b>Driver</b><small>Frames, then video when videoUrl is set</small></div></div>
              </div>
              """
            + api("GET /v1/rides/{rideId}/clips/{clipId}")
            + api("Load frames[].url and videoUrl with the bearer token")
            + """
            </div>"""
        ),
    )

    # 15 media
    add(
        "phone-g-media",
        "15-captures.png",
        "Guardian · Snaps and recordings — your own only",
        shell(
            status()
            + nav("Ride")
            + titles("Snaps &amp; recordings", "Saved by you on this ride.")
            + f"""
            <div class="pad">
              <div class="sh"><span>Snaps</span><span class="ap">GET /v1/rides/{{rideId}}/snapshots</span></div>
              <div class="group">
                <div class="row">
                  <div class="thumb"></div>
                  <div class="growtxt"><b>Driver</b><small>16:27 · dms</small></div>
                </div>
              </div>
              <div class="btn ghost">{ic("cam", 18)} Take a snap</div>
              {api("POST /v1/rides/{rideId}/snapshots · { channel: dms | cms }")}
              <div class="sh"><span>Recordings</span><span class="ap">GET /v1/rides/{{rideId}}/recordings</span></div>
              <div class="group">
                <div class="row">
                  <div class="growtxt"><b>Ready · audio</b><small>16:27 · play when status is ready</small></div>
                  <span class="ack">Stop</span>
                </div>
              </div>
              <div class="btn ghost"><i class="rec"></i> Record</div>
              {api("POST /v1/rides/{rideId}/recordings · stop POST …/recordings/{id}/cancel")}
            </div>"""
        ),
    )

    # 16 notices
    add(
        "phone-g-notices",
        "16-notices.png",
        "Both · Notices — written by SOS and share",
        shell(
            status()
            + nav("Ride")
            + titles("Notices", "SOS and share write a notice for this trip.")
            + """
            <div class="pad">
              <div class="group">
                <div class="row">
                  <div class="growtxt"><b>SOS raised</b><small>Meera raised SOS. Notified Priya · 16:22</small></div>
                </div>
                <div class="sep"></div>
                <div class="row">
                  <div class="growtxt"><b>Trip link refreshed</b><small>vms://trip/trip-meera · 16:10</small></div>
                </div>
              </div>
              """
            + api("GET /v1/rides/{rideId}/notices?startedAt=")
            + """
              <p class="footnote">Nothing is typed here. The list stays empty until SOS or share.</p>
            </div>"""
        ),
    )

    # 17 people
    add(
        "phone-g-people",
        "17-people.png",
        "Guardian · People — passengers who added this number",
        shell(
            status()
            + titles("People", "Linked by your phone number. Leave stops their trips on this phone.")
            + f"""
            <div class="pad">
              <div class="group">
                <div class="row">
                  {avatar("M", "m")}
                  <div class="growtxt"><b>Meera</b><small>Added you as Mother<br>+91 98450 22016</small></div>
                  <span class="leave">Leave</span>
                </div>
                <div class="sep inset"></div>
                <div class="row">
                  {avatar("A", "a")}
                  <div class="growtxt"><b>Arun</b><small>Added you as Brother<br>+91 98450 33021</small></div>
                  <span class="leave">Leave</span>
                </div>
              </div>
              {api("GET /v1/me/passengers")}
              {api("DELETE /v1/me/passengers/{id} · Leave")}
            </div>""",
            tab="People",
        ),
    )

    # 18 you
    add(
        "phone-you",
        "18-you.png",
        "Both · You — account, push, sign out",
        shell(
            status()
            + titles("You", "Your account")
            + f"""
            <div class="pad">
              <div class="group">
                <div class="row">
                  {avatar("P", "p")}
                  <div class="growtxt"><b>Priya</b><small>+91 98450 11008</small></div>
                  {pill("Guardian", "neutral")}
                </div>
              </div>
              {api("GET /v1/me · personId, name, phone, role")}
              <p class="footnote">This number keeps this role. It cannot be switched.</p>
              <div class="group">
                <div class="row link">
                  <div class="growtxt"><b>Notifications</b><small>Alerts, and when a trip starts</small></div>
                  {ic("next", 18)}
                </div>
              </div>
              {api("POST /v1/devices/{personId}/push-token")}
              <div class="group" style="margin-top:8px">
                <div class="row"><div class="growtxt"><b class="danger">Sign out</b><small>Deletes the token on this phone</small></div></div>
              </div>
              {api("No sign-out route. 401 returns to sign in.")}
            </div>""",
            tab="You",
        ),
    )

    # 19 passenger home
    add(
        "phone-p-home",
        "19-passenger-home.png",
        "Passenger · Home — join this cab",
        shell(
            status()
            + titles("Home", "Hello, Meera")
            + """
            <div class="pad">
              <div class="quietline">No trip right now</div>
              <div class="hero">
                <h3>Join this cab</h3>
                <p class="copy">The code on the cab screen joins you to this ride. It is not your login code.</p>
                <div class="btn">Scan QR</div>
                <div class="btn ghost">Enter cabin code</div>
                """
            + api("POST /v1/trips/claim · { code }")
            + """
              </div>
              <p class="footnote">Past rides are on the Rides tab. People who follow you are under Guardians.</p>
            </div>""",
            tab="Home",
            who="p",
        ),
    )

    # 20 cabin code
    add(
        "phone-p-code",
        "20-cabin-code.png",
        "Passenger · Cabin code — scan or type, then claim",
        shell(
            status()
            + nav("Home")
            + titles("Cabin code", "On the cab screen. It dies when the trip ends.")
            + """
            <div class="pad">
              <div class="finder">
                <i></i><i></i><i></i><i></i>
                <span>Point at the QR</span>
              </div>
              <div class="or">or enter the code</div>
              <div class="codefield">A3F19C</div>
              <div class="btn">Join ride</div>
              """
            + api("POST /v1/trips/claim · { code } → tripId, rideId")
            + api("404 · that code is not an open trip")
            + """
            </div>"""
        ),
    )

    # 21 passenger ride
    add(
        "phone-p-ride",
        "21-passenger-ride.png",
        "Passenger · Ride — share, SOS, phone location. No camera controls.",
        shell(
            f"""
            <div class="mapstage">
              {map_svg("live")}
              {status()}
              <div class="backpill">{ic("back", 18)} Home</div>
            </div>
            <div class="sheet"><div class="grabber"></div>
              {ride_sheet(False, True)}
            </div>
            """
        ),
    )

    # 22 passenger alerts
    add(
        "phone-p-alerts",
        "22-passenger-alerts.png",
        "Passenger · Alerts — same list, no acknowledge",
        shell(
            status()
            + nav("Ride")
            + titles("Alerts", "Your trip · view only")
            + """
            <div class="pad">
              <div class="seg"><span class="on">All</span><span>Open</span><span>Caution</span><span>Emergency</span></div>
              """
            + api("GET /v1/rides/{rideId}/alerts?status=all&amp;startedAt=")
            + """
              <div class="acard">
                <div class="atop"><i class="rd"></i><div class="growtxt"><b>Phone while driving</b><small>1 min ago · High · Clip ready</small></div><span class="ack">Clip</span></div>
              </div>
              <div class="acard done">
                <div class="atop"><i class="gy"></i><div class="growtxt"><b>Harsh braking</b><small>8 min ago</small></div></div>
              </div>
              <p class="footnote">Acknowledge is on the guardian phone. POST /v1/alerts/{id}/ack is not shown here.</p>
            </div>"""
        ),
    )

    # 23 guardians
    add(
        "phone-p-guardians",
        "23-guardians.png",
        "Passenger · Guardians — add by phone, switches, remove",
        shell(
            status()
            + titles("Guardians", "They’ll get alerts for your trips. She can watch live video when you leave it on.")
            + f"""
            <div class="pad">
              <div class="group">
                <div class="field ph"><span>Phone</span></div>
                <div class="sep"></div>
                <div class="field ph"><span>Name (optional)</span></div>
                <div class="sep"></div>
                <div class="field ph"><span>Relationship (optional)</span></div>
              </div>
              <div class="btn" style="margin-top:10px">Add guardian</div>
              {api("POST /v1/me/guardians · { phone, name?, relationship? }")}
              <div class="sh"><span>Yours</span><span class="ap">GET /v1/me/guardians</span></div>
              <div class="group">
                <div class="row">
                  {avatar("P", "p")}
                  <div class="growtxt"><b>Priya</b><small>Mother · Linked</small></div>
                </div>
                <div class="sep"></div>
                <div class="row"><div class="growtxt"><b>Alerts <span class="hint">notify</span></b></div><div class="sw"><i></i></div></div>
                <div class="sep"></div>
                <div class="row"><div class="growtxt"><b>Live video <span class="hint">watch</span></b></div><div class="sw"><i></i></div></div>
                <div class="sep"></div>
                <div class="row"><div class="growtxt"><b>Speak <span class="hint">talk</span></b></div><div class="sw"><i></i></div></div>
                <div class="sep"></div>
                <div class="row"><b class="danger">Remove</b></div>
              </div>
              {api("PATCH /v1/me/guardians/{id} · DELETE /v1/me/guardians/{id}")}
              <div class="group" style="margin-top:8px">
                <div class="row">
                  {avatar("A", "a")}
                  <div class="growtxt"><b>Arun</b><small>Brother · Waiting for sign-up</small></div>
                </div>
              </div>
            </div>""",
            tab="Guardians",
            who="p",
        ),
    )

    # 24 rides
    add(
        "phone-p-rides",
        "24-passenger-rides.png",
        "Passenger · Rides — trips she joined",
        shell(
            status()
            + titles("Rides", "Trips you joined")
            + f"""
            <div class="pad">
              {api("GET /v1/me/trips")}
              <div class="group">
                <div class="row link">
                  <div class="growtxt"><b>Thu 26 Nov</b><small>Ended · score 60 · Caution · 2 alerts</small></div>
                  {ic("next", 18)}
                </div>
                <div class="sep"></div>
                <div class="row link">
                  <div class="growtxt"><b>Wed 25 Nov</b><small>Ended · score 74 · 0 alerts</small></div>
                  {ic("next", 18)}
                </div>
                <div class="sep"></div>
                <div class="row link">
                  <div class="growtxt"><b>Tue 24 Nov</b><small>Ended · score 90 · Safe · 0 alerts</small></div>
                  {ic("next", 18)}
                </div>
              </div>
              <p class="footnote">An open trip would show Live and sit first. There is no scan button on this tab.</p>
            </div>""",
            tab="Rides",
            who="p",
        ),
    )


CSS = r"""
@font-face { font-family: NS; src: url("file:///usr/share/fonts/truetype/noto/NotoSans-Regular.ttf"); font-weight: 400; }
@font-face { font-family: NS; src: url("file:///usr/share/fonts/truetype/noto/NotoSans-Bold.ttf"); font-weight: 700; }
@font-face { font-family: NM; src: url("file:///usr/share/fonts/truetype/noto/NotoSansMono-Regular.ttf"); font-weight: 400; }
* { box-sizing: border-box; }
html, body { margin: 0; background: #D8D8DE; color: #1C1C1E; font-family: NS, "Noto Sans", sans-serif; }
.intro { max-width: 920px; margin: 0 auto; padding: 28px 24px 8px; }
.intro h1 { font-size: 28px; margin: 0 0 8px; letter-spacing: -0.4px; }
.intro p { margin: 0 0 8px; font-size: 15px; line-height: 1.45; color: #3A3A3C; }
.wrap { display: flex; flex-wrap: wrap; gap: 28px; padding: 20px 24px 64px; align-items: flex-start; justify-content: center; }
.frame-label { font-size: 13px; line-height: 1.35; margin: 0 0 8px; color: #3A3A3C; font-weight: 700; max-width: 390px; }
.phone { width: 390px; height: 844px; background: #F2F2F7; overflow: hidden; position: relative; }
.screen { height: 844px; display: flex; flex-direction: column; background: #F2F2F7; }
.screen.dark { background: #000; color: #fff; }
.status { height: 54px; flex-shrink: 0; display: flex; align-items: flex-end; justify-content: space-between; padding: 0 18px 6px; position: relative; z-index: 3; }
.status.light, .screen.dark .status { color: #fff; }
.time { font-weight: 700; font-size: 16px; letter-spacing: -0.3px; }
.island { position: absolute; left: 50%; top: 11px; width: 118px; height: 34px; transform: translateX(-50%); background: #000; border-radius: 18px; }
.screen.dark .island { background: #0A0A0A; box-shadow: inset 0 0 0 1px #222; }
.sys { display: flex; align-items: center; gap: 5px; }
.nav { height: 40px; flex-shrink: 0; display: flex; align-items: center; padding: 0 8px; }
.back, .backpill { display: inline-flex; align-items: center; gap: 1px; color: #007AFF; font-weight: 700; font-size: 17px; }
.back.light { color: #fff; }
.titles { padding: 0 16px 6px; flex-shrink: 0; }
h1 { margin: 0; font-size: 32px; line-height: 1.05; letter-spacing: -0.7px; font-weight: 700; }
.sub { margin: 4px 0 0; color: #8E8E93; font-size: 14px; line-height: 1.3; }
.pad { padding: 0 16px 8px; }
.screen > .pad { flex: 1 1 auto; min-height: 0; overflow: hidden; }
.screen > .dim { flex: 1; min-height: 0; height: auto; }
.pad.tight { padding-top: 0; }
.footnote, .copy { color: #8E8E93; font-size: 13px; line-height: 1.35; margin: 8px 0; }
.tiny { color: #8E8E93; font-size: 11px; line-height: 1.35; margin: 6px 0; }
.api { display: flex; gap: 6px; align-items: flex-start; margin: 4px 0; color: #0A4FA8; font-family: NM, "Noto Sans Mono", monospace; font-size: 10px; line-height: 1.35; }
.api i { font-style: normal; font-family: NS, "Noto Sans", sans-serif; font-size: 8px; font-weight: 700; letter-spacing: .4px; color: #fff; background: #007AFF; border-radius: 3px; padding: 1px 4px; margin-top: 1px; flex-shrink: 0; }
.api span { word-break: break-word; }
.sh { display: flex; justify-content: space-between; align-items: baseline; gap: 8px; padding: 8px 2px 4px; }
.sh span:first-child { font-size: 12px; font-weight: 700; letter-spacing: .5px; text-transform: uppercase; color: #8E8E93; }
.ap { font-family: NM, monospace; font-size: 9px; color: #0A4FA8; text-align: right; }
.group { background: #fff; border-radius: 14px; overflow: hidden; }
.row { display: flex; align-items: center; gap: 10px; padding: 8px 12px; min-height: 44px; }
.row.link .ic { color: #C7C7CC; flex-shrink: 0; }
.sep { height: 0.5px; background: rgba(60,60,67,.16); margin-left: 12px; }
.sep.inset { margin-left: 58px; }
.growtxt { flex: 1; min-width: 0; }
.growtxt b, .field b, .who, .acard b { font-weight: 700; }
.growtxt b { display: block; font-size: 16px; letter-spacing: -0.2px; }
.growtxt small, .quiet { display: block; color: #8E8E93; font-size: 12px; line-height: 1.3; margin-top: 1px; }
.av { width: 36px; height: 36px; border-radius: 50%; display: flex; align-items: center; justify-content: center; font-weight: 700; color: #fff; flex-shrink: 0; }
.av.m { background: #FF375F; } .av.p { background: #007AFF; } .av.a { background: #AF52DE; } .av.e { background: #8E8E93; font-size: 14px; }
.pill { display: inline-flex; align-items: center; height: 22px; padding: 0 8px; border-radius: 11px; font-size: 12px; font-weight: 700; }
.pill.ok { background: #E5F8EC; color: #1B7F3A; }
.pill.caution { background: #FFF4E5; color: #C45500; }
.pill.bad { background: #FDECEC; color: #D70015; }
.pill.neutral { background: #EFEFF4; color: #3A3A3C; }
.pills { display: flex; flex-wrap: wrap; gap: 6px; margin: 10px 0; }
.pills.center { justify-content: center; }
.btn { height: 48px; border-radius: 14px; background: #007AFF; color: #fff; font-weight: 700; font-size: 17px; display: flex; align-items: center; justify-content: center; gap: 6px; margin-top: 8px; }
.btn.ghost { background: #fff; color: #007AFF; }
.screen.dark .btn.ghost { background: #1C1C1E; }
.textbtn { text-align: center; color: #007AFF; font-weight: 700; margin-top: 14px; font-size: 16px; }
.choice { display: flex; align-items: center; gap: 12px; background: #fff; border-radius: 16px; padding: 14px; margin-bottom: 10px; }
.choice .ic { color: #C7C7CC; }
.cicon { width: 42px; height: 42px; border-radius: 12px; background: #F2F2F7; color: #1C1C1E; display: flex; align-items: center; justify-content: center; flex-shrink: 0; }
.cicon.blue { background: #E8F2FF; color: #007AFF; }
.chip { display: inline-flex; height: 28px; align-items: center; padding: 0 10px; border-radius: 14px; background: #E8F2FF; color: #007AFF; font-weight: 700; font-size: 13px; }
.field { display: flex; justify-content: space-between; align-items: center; min-height: 42px; padding: 0 14px; font-size: 16px; }
.field.ph span { color: #C7C7CC; }
.digits { display: flex; gap: 8px; }
.digits i { width: 48px; height: 56px; border-radius: 12px; background: #fff; display: flex; align-items: center; justify-content: center; font-style: normal; font-weight: 700; font-size: 26px; }
.digits i.cur { box-shadow: inset 0 0 0 2px #007AFF; }
.banner { background: #E8F2FF; color: #0A4FA8; border-radius: 12px; padding: 10px 12px; font-size: 13px; font-weight: 700; line-height: 1.35; }
.hero { background: #fff; border-radius: 18px; padding: 14px; margin-top: 4px; }
.hero h3 { margin: 0 0 4px; font-size: 20px; }
.quietline { color: #8E8E93; font-size: 13px; font-weight: 700; margin: 2px 2px 8px; }
.empty { flex: 1; display: flex; flex-direction: column; align-items: center; justify-content: center; text-align: center; padding: 0 32px 24px; }
.empty h2 { margin: 14px 0 6px; font-size: 22px; letter-spacing: -0.3px; }
.empty p { margin: 0; color: #8E8E93; font-size: 15px; line-height: 1.4; }
.empty .api { text-align: left; align-self: stretch; }
.halo { width: 84px; height: 84px; border-radius: 42px; background: #E8F2FF; color: #007AFF; display: flex; align-items: center; justify-content: center; }
.halo.red { background: #FDECEC; color: #D70015; }
.tabbar { height: 82px; flex-shrink: 0; margin-top: auto; background: rgba(255,255,255,.94); border-top: 0.5px solid rgba(60,60,67,.18); display: flex; padding: 6px 4px 0; position: relative; }
.tab { flex: 1; display: flex; flex-direction: column; align-items: center; gap: 2px; color: #8E8E93; font-size: 10px; font-weight: 700; }
.tab.on { color: #007AFF; }
.tic { position: relative; height: 26px; }
.badge { position: absolute; right: -4px; top: -1px; width: 8px; height: 8px; background: #FF3B30; border-radius: 50%; border: 1.5px solid #fff; }
.safe { height: 28px; flex-shrink: 0; margin-top: auto; display: flex; align-items: flex-end; justify-content: center; padding-bottom: 8px; }
.safe i, .homeind { width: 134px; height: 5px; border-radius: 3px; background: #1C1C1E; display: block; }
.screen.dark .safe i { background: rgba(255,255,255,.9); }
.homeind { position: absolute; left: 50%; bottom: 8px; transform: translateX(-50%); }
.mapstage { position: relative; height: 128px; flex-shrink: 0; }
.mapstage.short { height: 188px; }
.map { position: absolute; inset: 0; width: 100%; height: 100%; }
.mapstage .status { position: absolute; top: 0; left: 0; right: 0; }
.backpill { position: absolute; top: 58px; left: 14px; z-index: 4; height: 34px; padding: 0 12px 0 6px; background: rgba(255,255,255,.94); border-radius: 17px; box-shadow: 0 2px 8px rgba(0,0,0,.12); font-size: 16px; }
.sheet { flex: 1; min-height: 0; background: #F2F2F7; border-radius: 18px 18px 0 0; margin-top: -16px; position: relative; z-index: 2; padding: 6px 14px 0; overflow: hidden; }
.grabber { width: 36px; height: 5px; border-radius: 3px; background: #D1D1D6; margin: 2px auto 6px; }
.kicker { font-size: 12px; font-weight: 700; letter-spacing: .4px; text-transform: uppercase; color: #8E8E93; }
.who { font-size: 26px; font-weight: 700; letter-spacing: -0.6px; line-height: 1.05; }
.hint { color: #8E8E93; font-weight: 400; font-size: 13px; }
.meta { display: flex; align-items: center; gap: 6px; margin: 6px 0; }
.meta .quiet { margin: 0; }
.driverline { margin: -2px 0 6px; font-size: 12px; }
.stats { display: grid; grid-template-columns: 1fr 1fr 1fr; background: #fff; border-radius: 14px; padding: 8px 0; text-align: center; }
.stats b { display: block; font-size: 18px; }
.stats span { font-size: 11px; color: #8E8E93; font-weight: 700; }
.seats { display: grid; grid-template-columns: repeat(4, 1fr); gap: 6px; }
.seat { background: #fff; border-radius: 12px; text-align: center; padding: 7px 2px; }
.seat b { display: block; font-size: 11px; color: #3A3A3C; }
.seat span { font-size: 12px; font-weight: 700; }
.seat.in span { color: #1B7F3A; } .seat.out span { color: #AEAEB2; }
.scene { padding: 8px 12px; font-size: 13px; line-height: 1.35; }
.scene b { font-size: 12px; margin-right: 4px; }
.scene div + div { margin-top: 3px; }
.tiles { display: grid; grid-template-columns: 1fr 1fr; gap: 8px; margin-top: 8px; }
.tile { background: #fff; border-radius: 14px; padding: 7px 8px 6px; }
.tile .ic { color: #007AFF; }
.tile b { display: block; font-size: 15px; margin-top: 2px; }
.tile em { display: block; font-style: normal; font-family: NM, monospace; font-size: 8.5px; color: #0A4FA8; line-height: 1.25; margin-top: 2px; }
.tile.sos { background: #FFF1F0; } .tile.sos .ic, .tile.sos b { color: #D70015; } .tile.sos em { color: #9F1239; }
.driver { margin-top: 8px; }
.livenav { height: 36px; display: grid; grid-template-columns: 1fr auto 1fr; align-items: center; padding: 0 12px; }
.livenav b { font-size: 17px; }
.seg { display: flex; background: rgba(120,120,128,.16); border-radius: 9px; padding: 2px; height: 32px; }
.screen.dark .seg { background: #2C2C2E; }
.seg span { flex: 1; display: flex; align-items: center; justify-content: center; font-size: 13px; font-weight: 700; border-radius: 7px; color: #1C1C1E; }
.screen.dark .seg span { color: #fff; }
.seg span.on { background: #fff; color: #1C1C1E; box-shadow: 0 1px 2px rgba(0,0,0,.12); }
.videos { display: grid; gap: 8px; margin-top: 8px; }
.vid { position: relative; height: 168px; border-radius: 16px; overflow: hidden; background: #1a1a1a; }
.vid svg { width: 100%; height: 118px; display: block; }
.vid.warm { background: linear-gradient(#2a241f, #141210); }
.vid.cool { background: linear-gradient(#1c2430, #10141a); }
.vid p { margin: 0; padding: 6px 10px 8px; font-size: 12px; line-height: 1.3; color: #F2F2F7; }
.tag { position: absolute; top: 8px; left: 8px; background: rgba(0,0,0,.45); color: #fff; font-style: normal; font-size: 11px; font-weight: 700; padding: 3px 7px; border-radius: 8px; }
.controls { display: flex; justify-content: space-around; padding: 4px 8px 2px; flex-shrink: 0; }
.controls div { width: 108px; text-align: center; }
.controls small { display: block; font-size: 12px; font-weight: 700; margin-top: 4px; }
.controls em { display: block; font-style: normal; font-family: NM, monospace; font-size: 8px; color: #8ECAFF; line-height: 1.25; }
.ctl { width: 52px; height: 52px; border-radius: 26px; background: #2C2C2E; display: inline-flex; align-items: center; justify-content: center; }
.ctl.end { background: #FF3B30; }
.still { margin-top: 10px; border-radius: 16px; overflow: hidden; background: #111; }
.still svg { width: 100%; height: 200px; display: block; }
.still.tall svg { height: 230px; }
.still p { margin: 0; padding: 10px 12px 12px; color: #F2F2F7; font-size: 14px; }
.dim { height: 100%; background: rgba(0,0,0,.35); display: flex; flex-direction: column; }
.alertbox { margin: 150px 42px 0; background: rgba(255,255,255,.96); border-radius: 16px; overflow: hidden; text-align: center; color: #1C1C1E; }
.alertbox h3 { margin: 16px 16px 4px; font-size: 17px; }
.alertbox p { margin: 0 16px 10px; font-size: 13px; color: #3A3A3C; line-height: 1.35; }
.locline { display: flex; align-items: center; justify-content: space-between; padding: 8px 14px 12px; font-size: 13px; font-weight: 700; }
.alertbtns span { display: block; padding: 12px; font-weight: 700; font-size: 17px; color: #007AFF; border-top: 0.5px solid rgba(60,60,67,.18); }
.alertbtns .go { color: #D70015; }
.dim .pad { margin-top: 16px; }
.acard { background: #fff; border-radius: 14px; padding: 10px 12px; margin-top: 8px; }
.atop { display: flex; align-items: center; gap: 8px; }
.rd, .gy { width: 8px; height: 8px; border-radius: 50%; background: #FF3B30; flex-shrink: 0; }
.gy { background: #C7C7CC; }
.ack { height: 30px; padding: 0 10px; border-radius: 15px; background: #E8F2FF; color: #007AFF; font-size: 13px; font-weight: 700; display: inline-flex; align-items: center; flex-shrink: 0; }
.leave { height: 30px; padding: 0 10px; border-radius: 15px; background: #FDECEC; color: #D70015; font-size: 13px; font-weight: 700; display: inline-flex; align-items: center; }
.danger { color: #D70015; }
.sw { width: 48px; height: 28px; border-radius: 14px; background: #34C759; position: relative; flex-shrink: 0; }
.sw i { position: absolute; width: 24px; height: 24px; border-radius: 50%; background: #fff; top: 2px; right: 2px; box-shadow: 0 1px 3px rgba(0,0,0,.25); }
.sw.sm { width: 42px; height: 26px; } .sw.sm i { width: 22px; height: 22px; }
.rec { width: 10px; height: 10px; border-radius: 50%; background: #FF3B30; display: inline-block; }
.thumb { width: 54px; height: 40px; border-radius: 8px; background: linear-gradient(#3a332e, #1a1614); flex-shrink: 0; }
.finder { height: 210px; border-radius: 18px; background: #1C1C1E; position: relative; display: flex; align-items: flex-end; justify-content: center; }
.finder span { color: #fff; font-weight: 700; margin-bottom: 16px; font-size: 14px; }
.finder i { position: absolute; width: 22px; height: 22px; border: 3px solid #fff; }
.finder i:nth-child(1) { top: 16px; left: 16px; border-right: 0; border-bottom: 0; }
.finder i:nth-child(2) { top: 16px; right: 16px; border-left: 0; border-bottom: 0; }
.finder i:nth-child(3) { bottom: 46px; left: 16px; border-right: 0; border-top: 0; }
.finder i:nth-child(4) { bottom: 46px; right: 16px; border-left: 0; border-top: 0; }
.or { text-align: center; color: #8E8E93; font-size: 13px; margin: 12px 0 8px; }
.codefield { height: 56px; border-radius: 14px; background: #fff; display: flex; align-items: center; justify-content: center; font-family: NM, monospace; font-size: 28px; letter-spacing: 6px; font-weight: 700; }
body.shot { background: #F2F2F7; }
body.shot .intro, body.shot .frame-label { display: none; }
body.shot .wrap { display: block; padding: 0; }
body.shot .phone { border-radius: 0; }
"""


def main() -> None:
    build()
    frames = []
    manifest = []
    for sid, filename, label, inner in SCREENS:
        frames.append(
            f'<article class="frame" id="frame-{sid}"><p class="frame-label">{label}</p>'
            f'<div class="phone" id="{sid}">{inner}</div></article>'
        )
        manifest.append({"id": sid, "file": filename, "label": label})
    html = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8"/>
<title>Guardian app — iOS screens</title>
<style>{CSS}</style>
</head>
<body>
<header class="intro">
  <h1>Guardian app — iOS screens</h1>
  <p>One page, one job. Blue API lines are engineering notes for the handoff. They are not rider-facing copy. Names are the product examples: Priya is the guardian, Meera is the passenger.</p>
  <p>Guardian tabs: Home, Alerts, People, You. A ride opens on top of Home. Passenger tabs: Home, Rides, Guardians, You. The guardian phone never scans a cab code.</p>
</header>
<main class="wrap">
{"".join(frames)}
</main>
<script>
const shot = new URLSearchParams(location.search).get("shot");
if (shot) {{
  document.body.classList.add("shot");
  document.querySelectorAll(".frame").forEach((frame) => {{
    if (!frame.querySelector("#" + CSS.escape(shot))) frame.remove();
  }});
}}
</script>
</body>
</html>
"""
    OUT.write_text(html, encoding="utf-8")
    Path(__file__).with_name("ios-ui-manifest.json").write_text(
        __import__("json").dumps(manifest, indent=2), encoding="utf-8"
    )
    print(f"wrote {OUT} ({len(SCREENS)} screens)")


if __name__ == "__main__":
    main()
