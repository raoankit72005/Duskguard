import React, { useState } from "react";
import {
  ArrowRight,
  Check,
  CheckCircle2,
  CloudFog,
  Copy,
  Footprints,
  Pause,
  Play,
  Share2,
  ShieldCheck,
  Siren,
  TriangleAlert,
  Wifi,
  WifiOff,
  X,
} from "lucide-react";
import { demo } from "./auth";
import { coord } from "./Controls";
export const clock = (t) =>
  t
    ? new Date(t * 1000).toLocaleTimeString([], {
        hour: "2-digit",
        minute: "2-digit",
      })
    : "—";
export const duration = (s) => Math.max(1, Math.ceil(s / 60)) + " min";
const timer = (t) => Math.floor(t / 60) + ":" + String(t % 60).padStart(2, "0");
export function Routes({ plan, index, choose, start, locked, cancel }) {
  const [consent, allow] = useState(false);
  const route = plan.routes[index],
    change = !!plan.current,
    w = plan.weather;
  return (
    <>
      <div className="weather">
        <CloudFog />
        <div>
          <b>
            {w.dark ? "After dark" : "Daylight"} · {w.visibility} m visibility
          </b>
          <p>
            Sunset {clock(w.sunset)}
            {demo ? " · Simulation" : ""}
          </p>
        </div>
      </div>
      <div className="row">
        <h3>{change ? "Updated routes" : "Walking routes"}</h3>
        <span className="muted">Lower cost is better</span>
      </div>
      {change && (
        <p>
          Remaining route cost {plan.current.score} ·{" "}
          {duration(plan.current.seconds)}.{" "}
          {plan.routes[0].score < plan.current.score
            ? "A lower-cost option is available."
            : "No lower-cost route found."}
        </p>
      )}
      <div className="routeList">
        {plan.routes.map((r, i) => (
          <button
            key={i}
            aria-pressed={i === index}
            className={"route " + (i === index ? "selected" : "")}
            onClick={() => choose(i)}
          >
            <span className="radio" />
            <div>
              <b>{duration(r.seconds)}</b>{" "}
              <span className="muted">{(r.meters / 1000).toFixed(2)} km</span>
            </div>
            {i === 0 && (!change || r.score < plan.current.score) && (
              <span className="chip">Best cost</span>
            )}
            <span>Cost {r.score}</span>
          </button>
        ))}
      </div>
      <details>
        <summary>What affects this score?</summary>
        <p>
          {Object.entries(route.cost)
            .map(([k, v]) => k + " " + v)
            .join(" · ")}
          . Estimates cannot guarantee safety.
        </p>
      </details>
      {!change && (
        <label className="consent">
          <input
            type="checkbox"
            checked={consent}
            onChange={(e) => allow(e.target.checked)}
          />
          I agree to location monitoring and sharing my journey with confirmed
          contacts during an alert.
        </label>
      )}
      <button
        className="primary"
        disabled={locked || (!change && !consent)}
        onClick={start}
      >
        <ShieldCheck />
        {change ? "Accept new route" : "Start escort"}
        <ArrowRight />
      </button>
      {change && <button onClick={cancel}>Keep current route</button>}
    </>
  );
}
export function LinkBox({ link, run }) {
  const [copied, set] = useState(false);
  if (!link)
    return (
      <button
        className="wide"
        onClick={() => {
          if (
            confirm(
              "Anyone with this private link can view your route and last GPS location for up to one hour. Create a link?",
            )
          )
            run("share", { consent: true });
        }}
      >
        <Share2 />
        Share live walk
      </button>
    );
  const url = location.origin + "/#live=" + link;
  return (
    <article className="stack">
      <b>Read-only link · up to one hour</b>
      <input
        readOnly
        aria-label="Live link"
        onFocus={(e) => e.target.select()}
        value={url}
      />
      <div className="row">
        <button
          onClick={async () => {
            try {
              await navigator.clipboard.writeText(url);
              set(true);
            } catch {
              window.prompt("Copy live link", url);
            }
          }}
        >
          <Copy />
          {copied ? "Copied" : "Copy"}
        </button>
        <a href={url} target="_blank" rel="noreferrer">
          Preview ↗
        </a>
        <button onClick={() => run("revoke")}>
          <X />
          Revoke
        </button>
      </div>
    </article>
  );
}
export function Walk({
  trip: t,
  now,
  run,
  guest,
  scope,
  link,
  demoLink,
  busy,
  warning,
  gpsError,
}) {
  const [pause, set] = useState(false);
  const checking = t.state === "check",
    alert = t.state === "alert",
    paused = t.state === "paused",
    due = checking ? t.deadline : paused ? t.pauseUntil : t.nextCheck;
  const left = Math.max(0, due - now),
    wait = Math.max(0, t.backupAt - now);
  const pct = t.progress || 0;
  const owner = !guest;
  return (
    <>
      <div className="row">
        <small>
          {owner
            ? "ACTIVE JOURNEY"
            : scope === "live"
              ? "LIVE VIEW · READ ONLY"
              : "TRUSTED CONTACT"}
        </small>
        <span className="chip">
          <Footprints />
          {(t.route.meters / 1000).toFixed(2)} km
        </span>
      </div>
      <h2 aria-live="polite">
        {alert
          ? "Safety alert"
          : checking
            ? owner
              ? "Are you safe?"
              : "Waiting for check-in"
            : paused
              ? "Walk paused"
              : "Walk in progress"}
      </h2>
      {t.reason && (
        <div className="notice">
          <TriangleAlert />
          {t.reason}
        </div>
      )}
      {!alert ? (
        <article className={"timer " + (checking ? "urgent" : "")}>
          <div className="row">
            <strong>{timer(left)}</strong>
            <span>
              {checking
                ? "to respond"
                : paused
                  ? "until pause check"
                  : "until check-in"}
            </span>
          </div>
          {!checking && (
            <>
              <div className="progress">
                <i style={{ width: pct + "%" }} />
              </div>
              <div className="row">
                <p>Route progress · {pct}%</p>
                <b>ETA {clock(t.eta)}</b>
              </div>
            </>
          )}
        </article>
      ) : (
        <article className="stack">
          <b>
            {t.ack
              ? "Alert acknowledged"
              : t.sent
                ? demo
                  ? "Primary alert simulated"
                  : "Primary alert submitted to SNS"
                : "Primary alert pending"}
          </b>
          {t.backupSent ? (
            <p>
              {demo
                ? "Backup alert simulated"
                : "Backup alert submitted to SNS"}
            </p>
          ) : (
            !t.ack && (
              <p>
                {t.hasBackup
                  ? "Backup alert in " + timer(wait)
                  : "No confirmed backup contact"}
              </p>
            )
          )}
          {now >= t.expiry && (
            <p>Alert link expired. Contact people directly.</p>
          )}
        </article>
      )}
      {owner ? (
        <>
          {checking && (
            <button className="primary" onClick={() => run("continue")}>
              <Check />
              I'm safe · keep walking
            </button>
          )}
          {!alert && (
            <button className="sos" onClick={() => run("sos")}>
              <Siren />
              Silent SOS
            </button>
          )}
          {!checking && !alert && (
            <>
              {paused ? (
                <button className="primary" onClick={() => run("resume")}>
                  <Play />
                  Resume walk
                </button>
              ) : (
                <button onClick={() => set(!pause)}>
                  <Pause />
                  Smart pause
                </button>
              )}
              {pause && !paused && (
                <article>
                  <p>
                    Check-in when the pause ends. GPS continues. SOS remains
                    available.
                  </p>
                  <div className="row">
                    {[5, 10, 15].map((n) => (
                      <button
                        disabled={busy}
                        key={n}
                        onClick={() => {
                          set(false);
                          run("pause", { minutes: n });
                        }}
                      >
                        {n} min
                      </button>
                    ))}
                  </div>
                </article>
              )}
            </>
          )}
          <button
            disabled={busy}
            onClick={() =>
              confirm("Confirm you are safe and end monitoring?") && run("safe")
            }
          >
            <CheckCircle2 />
            I'm safe · end journey
          </button>
        </>
      ) : scope === "incident" ? (
        <>
          <button
            className="primary"
            disabled={busy || t.ack}
            onClick={() => run("ack")}
          >
            {t.ack ? "Acknowledged" : "Acknowledge alert"}
          </button>
          <p>
            Try contacting the traveller. Acknowledging stops further
            escalation. Only the traveller can close this incident.
          </p>
        </>
      ) : (
        <p>Only the traveller can control this walk.</p>
      )}
      {warning}
      <article>
        <div className="inline">
          {t.connected ? <Wifi /> : <WifiOff />}
          <b>{t.connected ? "Recent heartbeat" : "Heartbeat missing"}</b>
          <span className="muted">{clock(t.beat)}</span>
        </div>
        <p>
          {t.fix ? "Last fix at " + clock(t.fix) : "Planned origin only"} ·{" "}
          {coord(t.last)}
        </p>
        {gpsError && <p>{gpsError}</p>}
      </article>
      {owner && (
        <>
          <LinkBox link={link} run={run} />
          {demo && (
            <details open className="sim">
              <summary>Simulator · no email</summary>
              <div className="wrap">
                {(alert
                  ? ["No acknowledgement"]
                  : paused
                    ? ["Skip pause", "Missed check"]
                    : checking
                      ? ["Missed check"]
                      : [
                          "Walk",
                          "Stop",
                          "Hazard",
                          "Deviation",
                          "Arrival",
                          "Offline",
                          "Missed check",
                        ]
                ).map((c) => (
                  <button
                    key={c}
                    disabled={busy || t.ack}
                    onClick={() => run("simulate", { case: c })}
                  >
                    {c}
                  </button>
                ))}
                {demoLink && (
                  <a
                    target="_blank"
                    rel="noreferrer"
                    href={"/#incident=" + demoLink}
                  >
                    Open contact dashboard ↗
                  </a>
                )}
              </div>
            </details>
          )}
          <p>
            Keep the app open for prompts and GPS. The cloud deadline stays
            active if this tab closes.
          </p>
        </>
      )}
    </>
  );
}
