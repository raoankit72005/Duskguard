import React, { useEffect, useState } from "react";
import {
  Star,
  Trash2,
  Plus,
  RefreshCw,
  Search,
  LocateFixed,
  MapPin,
  ShieldCheck,
} from "lucide-react";
import { demo, request } from "./auth";
export const coord = (p) => (p ? p.map((v) => v.toFixed(5)).join(", ") : "");
export function Location({
  label,
  point,
  name,
  select,
  active,
  pick,
  center,
  locate,
  onSearch,
}) {
  const [q, type] = useState(null),
    [list, show] = useState([]),
    [note, msg] = useState("");
  useEffect(() => {
    if (!active) {
      type(null);
      show([]);
    }
  }, [active]);
  useEffect(() => {
    let live = true;
    show([]);
    msg("");
    if (!q || q.trim().length < 3) return;
    const delay = setTimeout(async () => {
      msg("Searching…");
      try {
        const { matches } = await request({
          action: "search",
          text: q,
          center,
        });
        if (live) {
          show(matches);
          msg(
            matches.length
              ? ""
              : demo
                ? "Try BIT, Library, Sports or Campus"
                : "No results",
          );
        }
      } catch {
        if (live) msg("Search unavailable. Select a point on the map.");
      }
    }, 450);
    return () => {
      live = false;
      clearTimeout(delay);
    };
  }, [q]);
  return (
    <div className={"location " + (active ? "highlight" : "")}>
      <span className="dot">{label}</span>
      <label>
        {label === "A" ? "Start" : "Destination"}
        <input
          aria-label={label === "A" ? "Start" : "Destination"}
          placeholder="Search or tap the map"
          value={q ?? (name || coord(point))}
          onFocus={(e) => {
            select();
            e.target.select();
          }}
          onChange={(e) => {
            type(e.target.value);
            onSearch(label);
          }}
        />
      </label>
      {locate ? (
        <button
          className="icon"
          aria-label="Use my location"
          title="Use my location"
          onClick={locate}
        >
          <LocateFixed />
        </button>
      ) : (
        <Search />
      )}
      {active && (note || list.length > 0) && (
        <div className="matches">
          {note && <p>{note}</p>}
          {list.map((x, i) => (
            <button
              key={i}
              onClick={() => {
                pick(x.point, x.name);
                type(null);
                show([]);
              }}
            >
              <MapPin />
              {x.name}
            </button>
          ))}
        </div>
      )}
    </div>
  );
}

export function Contacts({ profile, run, locked, busy }) {
  async function add(e) {
    e.preventDefault();
    const el = e.currentTarget;
    const d = Object.fromEntries(new FormData(el));
    if (await run("addContact", { ...d, permission: true })) el.reset();
  }
  return (
    <div className="stack">
      <div className="row">
        <h2>Trusted contacts</h2>
        <button
          className="icon"
          aria-label="Refresh contacts"
          onClick={() => run("profile")}
        >
          <RefreshCw />
        </button>
      </div>
      <p>
        Primary contacts receive the first alert. Confirmed backups receive a
        follow-up after {profile.settings.backup} minutes without
        acknowledgement.
      </p>
      {demo && (
        <div className="notice">
          Simulation uses sample contacts. No emails are sent.
        </div>
      )}
      {profile.contacts.map((c) => (
        <article key={c.id} className="person">
          <div className="row">
            <b>{c.name}</b>
            <span className="chip">{c.role}</span>
          </div>
          <p>{c.email}</p>
          <div className="row">
            <span className={c.confirmed ? "verified" : ""}>
              {c.confirmed ? "✓ Confirmed" : "Pending email confirmation"}
            </span>
            {!locked && (
              <div className="row">
                {c.role !== "primary" && (
                  <button
                    disabled={busy}
                    title="Make primary"
                    onClick={() => run("makePrimary", { contactId: c.id })}
                  >
                    <Star />
                    Make primary
                  </button>
                )}
                <button
                  className="icon"
                  disabled={busy}
                  aria-label={"Remove " + c.name}
                  onClick={() =>
                    confirm("Remove " + c.name + " from your contacts?") &&
                    run("removeContact", { contactId: c.id })
                  }
                >
                  <Trash2 />
                </button>
              </div>
            )}
          </div>
        </article>
      ))}
      {locked ? (
        <p>End the journey before changing contacts.</p>
      ) : (
        profile.contacts.length < 4 && (
          <form className="stack" onSubmit={add}>
            <label>
              Name
              <input
                name="name"
                maxLength={40}
                placeholder="Contact name"
                required
              />
            </label>
            <label>
              Email
              <input
                type="email"
                name="email"
                maxLength={200}
                placeholder="Contact email"
                required
              />
            </label>
            <label className="consent">
              <input type="checkbox" required />
              This person agreed to receive email invitations and alerts.
            </label>
            <button className="primary" disabled={busy}>
              <Plus />
              {demo ? "Add sample contact" : "Send invitation"}
            </button>
          </form>
        )
      )}
    </div>
  );
}

const choices = {
  stop: ["Stationary time", [3, 5, 8, 10]],
  deviation: ["Off-route distance", [50, 100, 200]],
  interval: ["Check-in frequency", [0, 10, 15, 30]],
  response: ["Response window", [1, 2, 3]],
  backup: ["Backup delay", [2, 3, 5]],
};
export function Settings({ profile, run, locked, busy }) {
  const [opts, set] = useState(profile.settings);
  return (
    <div className="stack">
      <h2>Safety settings</h2>
      <p>Changes apply to your next walk.</p>
      {Object.entries(choices).map(([k, [title, values]]) => (
        <label className="row" key={k}>
          {title}
          <select
            value={opts[k]}
            disabled={locked}
            onChange={(e) => set({ ...opts, [k]: Number(e.target.value) })}
          >
            {values.map((n) => (
              <option key={n} value={n}>
                {n ? n + (k === "deviation" ? " m" : " min") : "Arrival only"}
              </option>
            ))}
          </select>
        </label>
      ))}
      <article>
        <b>Stop alert after about {opts.stop + opts.response} minutes</b>
        <p>
          With regular GPS updates, a {opts.stop}-minute stop triggers a
          check-in. If you miss it, your primary contact is alerted after{" "}
          {opts.response} more minutes.
        </p>
      </article>
      {locked ? (
        <p>Settings are locked during a walk.</p>
      ) : (
        <button
          disabled={busy}
          className="primary"
          onClick={() => run("settings", { settings: opts })}
        >
          <ShieldCheck />
          Save settings
        </button>
      )}
    </div>
  );
}
