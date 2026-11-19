// Paste into the VMS Expo repo after EXPO_PUBLIC_TELEMETRY_URL points at the API.
// Env is only that URL. Do not set a ride id. Home is GET /v1/me/trips.

function authHeaders(token: string): HeadersInit {
  return {
    "Content-Type": "application/json",
    ...(token ? { Authorization: `Bearer ${token}` } : {}),
  };
}

async function requestOtp(telemetryUrl: string, phone: string, name = "") {
  const response = await fetch(`${telemetryUrl}/v1/session/otp`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ phone, name }),
  });
  if (!response.ok) throw new Error(`OTP failed (${response.status})`);
  return response.json() as Promise<{ ok: boolean; personId: string; code?: string; expiresAt: number }>;
}

async function createSession(telemetryUrl: string, phone: string, code: string) {
  const response = await fetch(`${telemetryUrl}/v1/session`, {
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

async function loadHome(telemetryUrl: string, token: string) {
  const me = await fetch(`${telemetryUrl}/v1/me`, { headers: authHeaders(token) });
  if (me.status === 401) throw new Error("sign in required");
  if (!me.ok) throw new Error(`Me failed (${me.status})`);
  const trips = await fetch(`${telemetryUrl}/v1/me/trips`, { headers: authHeaders(token) });
  if (!trips.ok) throw new Error(`Trips failed (${trips.status})`);
  return {
    me: await me.json(),
    trips: (await trips.json()).trips as Array<{ id: string; rideId: string; status: string }>,
  };
}

async function openTrip(telemetryUrl: string, token: string, tripId: string) {
  const response = await fetch(`${telemetryUrl}/v1/rides/${tripId}`, {
    headers: authHeaders(token),
  });
  if (response.status === 410) throw new Error("this trip link has ended");
  if (response.status === 403) throw new Error("not on this trip");
  if (!response.ok) throw new Error(`Trip failed (${response.status})`);
  return response.json();
}

function createSos(telemetryUrl: string, token: string) {
  return {
    async raise({ rideId, coordinate, passenger }: {
      rideId: string;
      coordinate: { latitude: number; longitude: number };
      passenger?: string;
    }) {
      const response = await fetch(`${telemetryUrl}/v1/rides/${rideId}/sos`, {
        method: "POST",
        headers: authHeaders(token),
        body: JSON.stringify({
          passenger,
          latitude: coordinate.latitude,
          longitude: coordinate.longitude,
          source: "phone",
        }),
      });
      if (!response.ok) {
        throw new Error(`SOS failed (${response.status})`);
      }
      const body = await response.json();
      return {
        id: body.id,
        at: body.at,
        topic: body.topic,
        origin: "device",
        note: body.note,
      };
    },
  };
}
