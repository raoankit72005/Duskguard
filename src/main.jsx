import React, { useState, useEffect, useRef } from "react";
import { createRoot } from "react-dom/client";
import { demo, configured, current, login, request } from "./auth";
import Map from "./Map";
import "./style.css";

const incident = new URLSearchParams(location.hash.slice(1)).get("incident");
const clock = (t) =>
  t ? new Date(t * 1000).toLocaleTimeString() : "No GPS fix";
const coord = (p) =>
  p ? p.map((v) => v.toFixed(5)).join(", ") : "Choose on map";
const gps = { enableHighAccuracy: true, maximumAge: 5000, timeout: 12000 };
function Login({ done }) {
  const [change, setChange] = useState(false),
    [error, fail] = useState("");
  async function submit(e) {
    e.preventDefault();
    const form = e.currentTarget;
    try {
      if (await login(form.email.value, form.password.value, change)) done();
      else {
        setChange(true);
        form.password.value = "";
        fail("");
      }
    } catch (err) {
      fail(err.message);
    }
  }
  return (
    <form className="login" onSubmit={submit}>
      <small>WINTER WALKING ESCORT</small>
      <h1>Don't just track the journey. Protect it.</h1>
      <p>
        {change
          ? "Choose a permanent password with 12+ characters, mixed case, a number and a symbol."
          : "Sign in with your traveller invitation."}
      </p>
      <input
        type="email"
        name="email"
        required
        readOnly={change}
        placeholder="Email address"
      />
      <input
        type="password"
        name="password"
        required
        placeholder={change ? "New password" : "Password"}
      />
      <button className="primary">{change ? "Set password" : "Sign in"}</button>
      <p role="alert">{error}</p>
    </form>
  );
}

function Dashboard() {
  const [a, A] = useState(demo ? [23.412, 85.439] : null),
    [b, B] = useState(demo ? [23.419, 85.449] : null);
  const [mode, setMode] = useState(demo ? "B" : "A"),
    [hazards, H] = useState([]),
    [plan, P] = useState(null),
    [index, I] = useState(0);
  const [trip, T] = useState(null),
    [error, E] = useState(""),
    [busy, Q] = useState(false),
    [consent, C] = useState(false);
  const [offline, O] = useState(false),
    [link, K] = useState(""),
    [now, N] = useState(0),
    [ready, R] = useState(false);
  const latest = useRef(0),
    position = useRef(null),
    [gpsError, G] = useState("");
  async function call(action, data = {}, quiet = false) {
    const seq = ++latest.current;
    if (!quiet) Q(true);
    try {
      const result = await request({ action, id: trip?.id, ...data }, incident);
      if (seq < latest.current && quiet) return;
      if (action === "start" || action === "safe") latest.current++;
      if ("trip" in result) {
        T(result.trip);
        N(result.now);
        R(true);
        K(result.demoLink || "");
      }
      if (result.hazards) H(result.hazards);
      if (action === "plan") {
        P(result);
        I(0);
      }
      if (action === "report") {
        P(null);
        setMode("B");
      }
      if (action === "continue") O(false);
      if (action === "safe") {
        C(false);
        O(false);
        P(null);
        G("");
      }
      if (!quiet || incident) E("");
      else E((old) => (old.startsWith("Connection") ? "" : old));
    } catch (err) {
      if (incident) {
        T(null);
        R(true);
      }
      E(
        quiet && !incident
          ? "Connection or session error. Cloud timer may still run. " +
              err.message
          : err.message,
      );
    } finally {
      if (!quiet) Q(false);
    }
  }
  useEffect(() => {
    let pending = false;
    const poll = async () => {
      if (pending) return;
      pending = true;
      try {
        await call(incident ? "view" : "status", {}, true);
      } finally {
        pending = false;
      }
    };
    poll();
    const timer = setInterval(poll, 5000);
    const tick = setInterval(() => N((n) => n + 1), 1000);
    return () => {
      clearInterval(timer);
      clearInterval(tick);
    };
  }, []);
  useEffect(() => {
    if (!trip || incident || offline) return;
    let watch;
    position.current = null;
    if (!demo && navigator.geolocation)
      watch = navigator.geolocation.watchPosition(
        (p) => {
          if (p.coords.accuracy <= 80) {
            position.current = p;
            G("");
          } else G("Low GPS accuracy. Waiting for a better fix.");
        },
        () => G("GPS unavailable. The cloud timer continues."),
        gps,
      );
    function send() {
      const p = position.current;
      const point = demo
        ? trip.route.path[0]
        : p && Date.now() - p.timestamp < 20000
          ? [p.coords.latitude, p.coords.longitude]
          : null;
      if (!demo && !point) G("Waiting for a recent GPS fix.");
      call(
        "beat",
        {
          point,
          age:
            demo || !point
              ? 0
              : Math.max(0, Math.floor((Date.now() - p.timestamp) / 1000)),
        },
        true,
      );
    }
    const first = setTimeout(send, 1500),
      timer = setInterval(send, 20000);
    return () => {
      if (watch !== undefined) navigator.geolocation.clearWatch(watch);
      clearTimeout(first);
      clearInterval(timer);
    };
  }, [trip?.id, offline]);
  function pick(p) {
    if (trip || incident || busy) return;
    if (mode === "A") {
      A(p);
      setMode("B");
    } else if (mode === "B") B(p);
    else call("report", { kind: mode, point: p });
    P(null);
  }
  const paths = plan?.routes || [],
    selected = paths[index],
    w = plan?.weather;
  const remaining = trip
    ? Math.max(0, (trip.state === "check" ? trip.deadline : trip.eta) - now)
    : 0;
  const alert = trip?.state === "alert";
  return (
    <main>
      <section className="canvas">
        <Map {...{ a, b, paths, index, hazards, trip, pick }} />
        <div className="badge">
          {trip
            ? "Teal · planned   /   Violet · recorded"
            : incident
              ? "Private incident"
              : mode === "A"
                ? "Tap to set start"
                : mode === "B"
                  ? "Tap to set destination"
                  : "Tap to publish · " + mode}
        </div>
      </section>
      <aside>
        {error && <p role="alert">{error}</p>}
        {!ready ? (
          <p>Checking session…</p>
        ) : trip ? (
          <>
            <small>{incident ? "TRUSTED CONTACT" : "ACTIVE JOURNEY"}</small>
            <h1 aria-live="polite">
              {alert
                ? "Safety alert"
                : trip.state === "check"
                  ? "Are you safe?"
                  : "Walk in progress"}
            </h1>
            {trip.reason && <strong>{trip.reason}</strong>}
            {!alert ? (
              <div className="counter">
                {Math.floor(remaining / 60)}:
                {String(remaining % 60).padStart(2, "0")}{" "}
                <span>
                  {trip.state === "check" ? "to respond" : "until check-in"}
                </span>
              </div>
            ) : (
              <p role="status">
                {trip.ack
                  ? "Contact acknowledged"
                  : trip.sent
                    ? demo
                      ? "Simulated notification"
                      : "Submitted to SNS · awaiting acknowledgement"
                    : "Notification pending"}
              </p>
            )}
            {!incident && (
              <>
                {trip.state === "check" && (
                  <button className="primary" onClick={() => call("continue")}>
                    I'm safe · keep walking
                  </button>
                )}
                {!alert && (
                  <button className="sos" onClick={() => call("sos")}>
                    Silent SOS
                  </button>
                )}
                <button
                  disabled={busy}
                  onClick={() => {
                    if (confirm("Confirm you are safe and end monitoring?"))
                      call("safe");
                  }}
                >
                  I'm safe · end journey
                </button>
              </>
            )}
            {incident && (
              <button
                disabled={busy || trip.ack}
                className="primary"
                onClick={() => call("ack")}
              >
                {trip.ack ? "Acknowledged" : "Acknowledge alert"}
              </button>
            )}
            <article>
              <b>{trip.connected ? "Recent heartbeat" : "Heartbeat missing"}</b>
              <p>Last heartbeat · {clock(trip.beat)}</p>
              <p>
                {trip.fix ? "Last GPS" : "Planned origin"} · {coord(trip.last)}
              </p>
              <p>{clock(trip.fix)}</p>
              {gpsError && <p>{gpsError}</p>}
            </article>
            {incident ? (
              <p>
                Try contacting the traveller. Acknowledging leaves the incident
                open. The traveller must confirm safety.
              </p>
            ) : (
              <p>
                Keep this tab open for GPS and check-ins. A missed two-minute
                check-in triggers an alert even if this tab closes.
              </p>
            )}
            {demo && !incident && (
              <article>
                <small>SIMULATOR · NO EMAIL</small>
                <div className="flex flex-wrap gap-2">
                  {[
                    "Stop",
                    "Deviation",
                    "Arrival",
                    "Offline",
                    "Missed check",
                  ].map((c) => (
                    <button
                      key={c}
                      disabled={busy || alert}
                      onClick={() => {
                        O(true);
                        call("simulate", { case: c });
                      }}
                    >
                      {c}
                    </button>
                  ))}
                </div>
                {link && (
                  <a
                    target="_blank"
                    rel="noreferrer"
                    href={"#incident=" + link}
                  >
                    Open contact dashboard ↗
                  </a>
                )}
              </article>
            )}
          </>
        ) : (
          !incident && (
            <>
              <small>WALKING ROUTES</small>
              <h1>Plan your walk</h1>
              {["A", "B"].map((v, i) => (
                <button
                  key={v}
                  className={"field " + (mode === v ? "chosen" : "")}
                  onClick={() => setMode(v)}
                >
                  <b>
                    {v} · {i ? "Destination" : "Starting point"}
                  </b>
                  <span>{coord(i ? b : a)}</span>
                </button>
              ))}
              {!demo && (
                <button
                  onClick={() =>
                    navigator.geolocation?.getCurrentPosition(
                      (p) => {
                        A([p.coords.latitude, p.coords.longitude]);
                        P(null);
                        setMode("B");
                      },
                      () => E("Location unavailable. Pick a start on the map."),
                      gps,
                    )
                  }
                >
                  Use my location
                </button>
              )}
              <select
                value={["A", "B"].includes(mode) ? "" : mode}
                onChange={(e) => setMode(e.target.value || "B")}
              >
                <option value="">Report a hazard on the map</option>
                {["Dark road", "Broken light", "Dense fog", "Obstruction"].map(
                  (h) => (
                    <option key={h}>{h}</option>
                  ),
                )}
              </select>
              <p>
                Reports are shared with other travellers for 24 hours. Route
                planning shares points with routing and weather providers.
              </p>
              <button
                className="primary"
                disabled={!a || !b || busy}
                onClick={() => call("plan", { from: a, to: b })}
              >
                {busy ? "Working…" : "Compare routes"}
              </button>
              {plan && (
                <>
                  <p>
                    {w.dark ? "After dark" : "Daylight"} · {w.visibility} m
                    visibility · Sunset {clock(w.sunset)}
                  </p>
                  {paths.map((r, i) => (
                    <button
                      key={i}
                      className={"field " + (i === index ? "chosen" : "")}
                      onClick={() => I(i)}
                    >
                      <b>
                        {i ? "Option " + (i + 1) : "Recommended"} ·{" "}
                        {Math.ceil(r.seconds / 60)} min
                      </b>
                      <span>
                        {(r.meters / 1000).toFixed(2)} km · Cost {r.score}
                      </span>
                    </button>
                  ))}
                  <p>
                    Lower cost is preferred.{" "}
                    {Object.entries(selected.cost)
                      .map(([k, v]) => k + " " + v)
                      .join(" · ")}
                  </p>
                  <label className="flex items-start gap-2">
                    <input
                      type="checkbox"
                      checked={consent}
                      onChange={(e) => C(e.target.checked)}
                    />
                    I consent to location monitoring and sharing my trip with my
                    confirmed contacts during an alert.
                  </label>
                  <button
                    className="primary"
                    disabled={!consent || busy}
                    onClick={() =>
                      call("start", { index, consent, planId: plan.planId })
                    }
                  >
                    Start escort
                  </button>
                </>
              )}
            </>
          )
        )}
        <footer>
          {!demo && (
            <div>
              Routes ©{" "}
              <a href="https://openrouteservice.org/">openrouteservice</a> ·
              Weather by <a href="https://open-meteo.com/">Open-Meteo</a>
            </div>
          )}
          Estimated conditions cannot guarantee safety. In an emergency, contact
          local emergency services directly.
        </footer>
      </aside>
    </main>
  );
}

function App() {
  const [signed, S] = useState(Boolean(current()));
  return (
    <>
      <header>
        <div>
          <i>◒</i> DuskGuard
        </div>
        {demo ? (
          <strong>Simulation · no alerts sent</strong>
        ) : signed && !incident ? (
          <button
            onClick={() => {
              current().signOut();
              S(false);
            }}
          >
            Sign out
          </button>
        ) : (
          <span>Winter escort</span>
        )}
      </header>
      {!configured ? (
        <p>Missing Amplify configuration. See README.</p>
      ) : signed || incident ? (
        <Dashboard />
      ) : (
        <Login done={() => S(true)} />
      )}
    </>
  );
}
createRoot(document.getElementById("root")).render(<App />);
