import React, { useState, useEffect, useRef } from "react";
import { createRoot } from "react-dom/client";
import {
  Bell,
  Check,
  ChevronRight,
  Flag,
  HeartPulse,
  LogOut,
  MapPin,
  Moon,
  Route,
  Settings2,
  ShieldCheck,
  Sun,
  TriangleAlert,
  Users,
  X,
} from "lucide-react";
import { demo, configured, current, request } from "./auth";
import Access, { Logo } from "./Access";
import Map from "./Map";
import { Location, Contacts, Settings } from "./Controls";
import { Walk, Routes, clock } from "./Walk";
import "./style.css";

const params = new URLSearchParams(location.hash.slice(1)),
  guest = params.get("incident") || params.get("live");
const gps = { enableHighAccuracy: true, maximumAge: 5000, timeout: 12000 };
const starting = demo ? [23.412, 85.439] : null,
  ending = demo ? [23.4177, 85.4424] : null;
const tabs = [
  ["Walk", Route],
  ["Contacts", Users],
  ["Safety", Settings2],
  ["Updates", Bell],
];
function App() {
  const [signed, sign] = useState(
    Boolean(current()) && (!demo || location.hash !== "#home"),
  );
  const [dark, theme] = useState(localStorage.dgTheme === "dark");
  useEffect(() => {
    document.documentElement.dataset.theme = dark ? "dark" : "light";
    localStorage.dgTheme = dark ? "dark" : "light";
  }, [dark]);
  if (!configured) return <p>Missing Amplify configuration. See README.</p>;
  if (!signed && !guest)
    return (
      <Access
        done={() => {
          location.hash = "";
          sign(true);
        }}
      />
    );
  return (
    <Dashboard
      dark={dark}
      toggle={() => theme(!dark)}
      logout={() => {
        if (!demo) current()?.signOut();
        sign(false);
      }}
    />
  );
}

function Dashboard({ dark, toggle, logout }) {
  const [a, A] = useState(starting),
    [b, B] = useState(ending),
    [names, name] = useState(
      demo ? ["BIT Mesra · Main gate", "Campus bus stop"] : ["", ""],
    );
  const [mode, select] = useState(""),
    [hazards, markers] = useState([]),
    [plan, options] = useState(null),
    [index, choose] = useState(0);
  const [trip, update] = useState(null),
    [ready, loaded] = useState(false),
    [now, setNow] = useState(0),
    [offline, disconnect] = useState(false);
  const [error, fail] = useState(""),
    [busy, busyWith] = useState(""),
    [gpsError, notifyGps] = useState("");
  const [profile, setProfile] = useState(null),
    [tab, open] = useState("Walk"),
    [scope, access] = useState("");
  const [link, share] = useState(""),
    [demoLink, simulate] = useState(""),
    [ahead, warn] = useState([]),
    [places, near] = useState([]),
    [focus, zoom] = useState(null);
  const [message, say] = useState(""),
    [archive, history] = useState([]),
    [finding, find] = useState(false);
  const last = useRef(null),
    position = useRef(null),
    revision = useRef(0),
    auto = useRef(""),
    clockRef = useRef(0),
    pending = useRef(0);
  const tell = (text) => {
    say(text);
    setTimeout(() => say((old) => (old === text ? "" : old)), 3600);
  };
  function changeTab(t) {
    if (tab === "Nearby" && t !== "Nearby") {
      near([]);
      zoom(null);
    }
    open(t);
    select("");
    if (t === "Contacts" || t === "Safety") run("profile", {}, true);
  }
  function install(data) {
    if (data.hazards) markers(data.hazards);
    if (data.ahead) warn(data.ahead);
    if (data.contacts)
      setProfile((old) => (old?.version > data.version ? old : data));
    if (!("trip" in data)) return;
    const s = data.trip;
    if (s?.id !== last.current?.id || s?.state !== last.current?.state) {
      if (
        s?.state === "check" ||
        s?.state === "alert" ||
        s?.id !== last.current?.id
      ) {
        open("Walk");
        options(null);
        select("");
      }
      if (s?.state === "check" || s?.state === "alert") say("");
      if (!s) {
        warn([]);
        disconnect(false);
        notifyGps("");
        near([]);
        auto.current = "";
      }
    }
    last.current = s;
    update(s);
    loaded(true);
    clockRef.current = data.now - Date.now() / 1000;
    setNow(data.now);
    share(data.liveLink || "");
    simulate(data.demoLink || "");
    access(data.scope);
  }
  async function run(action, d = {}, quiet = false) {
    const id = last.current?.id;
    if (!quiet) {
      busyWith(action);
      fail("");
      pending.current++;
    }
    const seq = ++revision.current;
    try {
      const result = await request({ action, id, ...d }, guest);
      if (quiet && seq < revision.current && action !== "profile") return;
      if (["plan", "replan"].includes(action)) {
        if (
          action === "replan" &&
          (last.current?.id !== id || last.current?.state !== "walking")
        )
          return;
        if (action === "plan" && last.current) return;
        options(result);
        choose(0);
        select("");
      }
      if (
        action === "nearby" &&
        !(
          ["check", "alert"].includes(last.current?.state) &&
          !["check", "alert"].includes(trip?.state)
        )
      ) {
        near(result.places);
        open("Nearby");
      }
      if (action === "report") {
        select("");
        open("Walk");
        options(null);
        tell("Hazard reported for 24 hours");
      }
      if (action === "start" && result.trip && !result.trip.hasBackup)
        tell("No confirmed backup contact for this walk");
      if (action === "settings") {
        open("Walk");
        tell("Safety settings saved");
      }
      if (action === "addContact")
        tell(
          demo
            ? "Sample contact added"
            : "Invitation requested. Check confirmation status.",
        );
      if (action === "simulate")
        disconnect(
          ["Offline", "Missed check", "Stop", "Deviation", "Arrival"].includes(
            d.case,
          ),
        );
      if (["continue", "resume"].includes(action)) disconnect(false);
      if (action === "safe") {
        history([
          ...(last.current?.events || []),
          { text: "Safe arrival confirmed", at: result.now },
        ]);
        tell("Journey ended · links revoked");
      }
      if (["reroute", "dismiss"].includes(action)) {
        options(null);
        warn([]);
        tell(action === "reroute" ? "Route updated" : "Current route retained");
      }
      if (!quiet && "trip" in result) revision.current++;
      install(result);
      if (guest || quiet)
        fail((old) => (old.startsWith("Connection") || guest ? "" : old));
      return result;
    } catch (err) {
      if (guest) {
        update(null);
        loaded(true);
      }
      if (action === "reroute" || action === "dismiss") {
        options(null);
        auto.current = "";
      }
      fail(
        quiet && !guest
          ? "Connection or session error. Check your walk. " + err.message
          : err.message,
      );
    } finally {
      if (!quiet && !--pending.current) busyWith("");
    }
  }
  useEffect(() => {
    let active = true,
      running = false;
    async function poll() {
      if (!active || running) return;
      running = true;
      await run(guest ? "view" : "status", {}, true);
      running = false;
    }
    if (!guest) run("profile", {}, true);
    poll();
    const interval = setInterval(poll, 5000),
      clockTimer = setInterval(
        () => setNow(Math.floor(Date.now() / 1000 + clockRef.current)),
        1000,
      );
    return () => {
      active = false;
      clearInterval(interval);
      clearInterval(clockTimer);
    };
  }, []);
  useEffect(() => {
    if (!trip || guest || offline) return;
    position.current = null;
    const id = trip.id;
    let watch;
    if (!demo && navigator.geolocation)
      watch = navigator.geolocation.watchPosition(
        (p) => {
          if (p.coords.accuracy <= 80) {
            position.current = p;
            notifyGps("");
          } else notifyGps("Low GPS accuracy.");
        },
        () => notifyGps("GPS unavailable. Your countdown continues."),
        gps,
      );
    function beat() {
      if (id !== last.current?.id) return;
      const p = position.current,
        point = demo
          ? last.current.last
          : p && Date.now() - p.timestamp < 20000
            ? [p.coords.latitude, p.coords.longitude]
            : null;
      if (!demo && !point) notifyGps("Waiting for a fresh GPS fix.");
      run(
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
    const first = setTimeout(beat, 900),
      timer = setInterval(beat, 20000);
    return () => {
      clearInterval(timer);
      clearTimeout(first);
      if (watch !== undefined) navigator.geolocation.clearWatch(watch);
    };
  }, [trip?.id, offline]);
  useEffect(() => {
    if (
      !ahead.length ||
      trip?.state !== "walking" ||
      !trip.fix ||
      now - trip.fix > 75 ||
      busy ||
      plan
    )
      return;
    const key = trip.id + ahead.map((h) => h.id).join();
    if (auto.current !== key) {
      auto.current = key;
      run("replan");
    }
  }, [ahead, trip?.state, trip?.fix, busy, plan]);
  useEffect(() => {
    if (!plan) return;
    if (
      (plan.current && (!ahead.length || trip?.state !== "walking")) ||
      now >= plan.until
    ) {
      options(null);
      if (!plan.current) tell("Plan expired. Compare routes again.");
    }
  }, [plan, now, ahead, trip?.state]);
  function pick(p, label = "", target = mode) {
    if (guest || busy) return;
    if (tab === "Report" && target) {
      run("report", { kind: target, point: p });
      return;
    }
    if (trip || tab !== "Walk") return;
    const first = target === "A" || (!target && !a);
    if (first) {
      A(p);
      select("B");
    } else {
      B(p);
      select("");
    }
    name(first ? [label, names[1]] : [names[0], label]);
    options(null);
    near([]);
  }
  function locate() {
    if (!navigator.geolocation)
      return fail("GPS unavailable. Select a point on the map.");
    find(true);
    navigator.geolocation.getCurrentPosition(
      (p) => {
        find(false);
        pick([p.coords.latitude, p.coords.longitude], "My location", "A");
      },
      () => {
        find(false);
        fail("Location unavailable. Select a point on the map.");
      },
      gps,
    );
  }
  function nearby() {
    const p = trip?.last || a;
    if (!p) return fail("Set your start point first.");
    run("nearby", { point: p });
  }
  const links = tabs.map(([t, Icon]) => (
    <button
      key={t}
      className={tab === t ? "active" : ""}
      onClick={() => changeTab(t)}
    >
      <Icon />
      {t}
    </button>
  ));
  const routeView = plan && (
    <Routes
      key={plan.planId}
      plan={plan}
      index={index}
      choose={choose}
      locked={!!busy}
      start={() =>
        run(trip ? "reroute" : "start", {
          index,
          planId: plan.planId,
          consent: true,
        })
      }
      cancel={() => run("dismiss", { planId: plan.planId, index })}
    />
  );
  const warning = ahead.length > 0 && trip?.state === "walking" && (
    <div className="stack">
      <div className="notice">
        <TriangleAlert />
        New report ahead · {ahead[0].kind}
      </div>
      {routeView || (
        <button disabled={!!busy} onClick={() => run("replan")}>
          {busy === "replan" ? "Checking alternatives…" : "Find another route"}
        </button>
      )}
    </div>
  );
  function onSearch(target) {
    options(null);
    if (target === "A") {
      A(null);
      near([]);
    } else B(null);
    name(target === "A" ? ["", names[1]] : [names[0], ""]);
  }
  const planning = (
    <>
      <div>
        <small>WALKING ESCORT</small>
        <h2>Plan your walk</h2>
      </div>
      <div className="fields">
        <Location
          onSearch={onSearch}
          label="A"
          point={a}
          name={names[0]}
          select={() => select("A")}
          active={mode === "A"}
          pick={pick}
          locate={locate}
        />
        <Location
          onSearch={onSearch}
          label="B"
          point={b}
          name={names[1]}
          select={() => select("B")}
          active={mode === "B"}
          pick={pick}
          center={a}
        />
      </div>
      {finding && <p>Finding your location…</p>}
      {!plan ? (
        <>
          <button
            className="primary"
            disabled={!a || !b || !!busy}
            onClick={() => run("plan", { from: a, to: b })}
          >
            <Route />
            {busy === "plan" ? "Comparing…" : "Compare routes"}
            <ChevronRight />
          </button>
          <p>
            {demo
              ? "Try the sample walk or select points on the map. Routes, weather and places are simulated."
              : "Search shares queries and route planning shares coordinates with map and weather services."}
          </p>
          {profile && (
            <button className="info" onClick={() => changeTab("Contacts")}>
              <Users />
              <div>
                <b>Trusted contacts</b>
                <p>
                  {profile.contacts.filter((c) => c.confirmed).length} confirmed
                  ·{" "}
                  {profile.contacts.find((c) => c.role === "primary")?.name ||
                    "Add a primary contact"}
                </p>
              </div>
              <ChevronRight />
            </button>
          )}
          <button className="info" onClick={() => changeTab("Safety")}>
            <ShieldCheck />
            <div>
              <b>Safety settings</b>
              <p>
                {profile?.settings.stop || 3} min stop ·{" "}
                {profile?.settings.response || 2} min to respond
              </p>
            </div>
            <ChevronRight />
          </button>
        </>
      ) : (
        routeView
      )}
    </>
  );
  const events = trip?.events || archive;
  return (
    <>
      <header>
        <Logo />
        {!guest && <nav>{links}</nav>}
        <div className="inline">
          {demo && <span className="demo">Demo mode</span>}
          <button className="icon" aria-label="Toggle theme" onClick={toggle}>
            {dark ? <Sun /> : <Moon />}
          </button>
          {!guest && (
            <button
              className="icon"
              onClick={() => {
                if (
                  !trip ||
                  confirm("Signing out leaves the timer running. Sign out?")
                )
                  logout();
              }}
              title={demo ? "Landing page" : "Sign out"}
              aria-label="Sign out"
            >
              <LogOut />
            </button>
          )}
        </div>
      </header>
      <main className={"app " + (guest ? "visitor" : "")}>
        <section className="canvas">
          <Map
            {...{
              a: guest ? null : a,
              b: guest ? null : b,
              paths: plan?.routes || [],
              index,
              hazards,
              trip,
              pick,
              places,
              focus,
            }}
          />
          {!guest && (
            <div className="tools">
              <button onClick={nearby} disabled={busy === "nearby"}>
                <HeartPulse />
                {busy === "nearby" ? "Searching…" : "Nearby help"}
              </button>
              <button onClick={() => changeTab("Report")}>
                <Flag />
                Report hazard
              </button>
            </div>
          )}
          {(mode || trip) && (
            <div className="mapHint">
              {mode ? (
                tab === "Report" ? (
                  "Tap map to report · " + mode
                ) : (
                  "Tap map to set " + (mode === "A" ? "start" : "destination")
                )
              ) : (
                <>
                  <i /> Planned <i /> Recorded
                </>
              )}
            </div>
          )}
        </section>
        <aside key={tab + trip?.state}>
          {tab !== "Walk" && (
            <button className="back" onClick={() => changeTab("Walk")}>
              ← Back to walk
            </button>
          )}
          {error && (
            <div role="alert">
              {error}
              <button
                aria-label="Close message"
                className="icon"
                onClick={() => fail("")}
              >
                <X />
              </button>
            </div>
          )}
          {tab !== "Walk" && trip && trip.state !== "alert" && (
            <button className="sos" onClick={() => run("sos")}>
              Silent SOS
            </button>
          )}
          {tab === "Walk" &&
            (!ready ? (
              <p>Checking session…</p>
            ) : trip ? (
              <Walk
                {...{
                  trip,
                  now,
                  run,
                  guest,
                  scope,
                  link,
                  demoLink,
                  busy: !!busy,
                  warning,
                  gpsError,
                  offline,
                }}
              />
            ) : guest ? (
              <p>
                This private view is unavailable. Contact the traveller
                directly.
              </p>
            ) : (
              planning
            ))}
          {tab === "Contacts" && profile && (
            <Contacts {...{ profile, run, locked: !!trip, busy: !!busy }} />
          )}
          {tab === "Safety" && profile && (
            <Settings {...{ profile, run, locked: !!trip, busy: !!busy }} />
          )}
          {tab === "Updates" && (
            <>
              <h2>Notifications</h2>
              {!events.length && (
                <p>Check-ins and alerts will appear here during your walk.</p>
              )}
              {events
                .slice()
                .reverse()
                .map((e, i) => (
                  <article key={i}>
                    <b>{e.text}</b>
                    <p>{clock(e.at)}</p>
                  </article>
                ))}
            </>
          )}
          {tab === "Nearby" && (
            <>
              <h2>Nearby help</h2>
              <p>
                Distances are straight-line estimates from{" "}
                {trip?.fix ? "your last fix" : "your start"}. Opening hours,
                access and safety are unverified.
              </p>
              {!places.length && <p>No listings found within 2 km.</p>}
              {places.map((p, i) => (
                <button
                  className="info"
                  key={i}
                  onClick={() => zoom([...p.point])}
                >
                  <span className="dot">{i + 1}</span>
                  <div>
                    <b>{p.name}</b>
                    <p>
                      {p.kind} · {p.meters} m
                    </p>
                  </div>
                  <MapPin />
                </button>
              ))}
            </>
          )}
          {tab === "Report" && (
            <>
              <h2>Report a hazard</h2>
              <p>
                Select a category and tap the map to publish a 24-hour community
                report. Do not include private locations.
              </p>
              {["Dark road", "Broken light", "Dense fog", "Obstruction"].map(
                (k) => (
                  <button
                    key={k}
                    className={mode === k ? "selected" : ""}
                    onClick={() => select(k)}
                  >
                    <Flag />
                    {k}
                  </button>
                ),
              )}
            </>
          )}
          <footer>
            Conditions are estimates. Contact local emergency services in an
            emergency.
            {!demo && (
              <div>
                <a href="https://openrouteservice.org">openrouteservice</a> ·{" "}
                <a href="https://open-meteo.com">Open-Meteo</a> · OpenStreetMap
              </div>
            )}
          </footer>
        </aside>
      </main>
      {!guest && <nav className="mobile">{links}</nav>}
      {message && (
        <div role="status" className="toast">
          <Check />
          {message}
        </div>
      )}
    </>
  );
}
createRoot(document.getElementById("root")).render(<App />);
