"""Journey rules. All deadlines use server epoch seconds."""

from math import radians, sin, cos, asin, sqrt, hypot, isfinite
from secrets import token_hex
from datetime import datetime, timezone

HAZARDS = {"Dark road": 10, "Broken light": 8, "Dense fog": 12, "Obstruction": 7}


def require(ok, msg="Invalid request"):
    if not ok:
        raise ValueError(msg)


def point(p):
    require(
        isinstance(p, list)
        and len(p) == 2
        and all(type(x) in (float, int) and isfinite(x) for x in p)
    )
    require(abs(p[0]) <= 85 and abs(p[1]) <= 180)
    return p


def distance(a, b):
    lat, lon = map(radians, a)
    y, x = map(radians, b)
    return 12742000 * asin(
        sqrt(
            min(
                1, sin((lat - y) / 2) ** 2 + cos(lat) * cos(y) * sin((lon - x) / 2) ** 2
            )
        )
    )


def offset(p, path):
    # Project onto each segment in a local tangent plane.
    k = cos(radians(p[0]))
    xy = [((x - p[1]) * k * 111195, (y - p[0]) * 111195) for y, x in path]
    best = float("inf")
    for (x, y), (u, v) in zip(xy, xy[1:]):
        dx, dy = u - x, v - y
        f = max(0, min(1, -(x * dx + y * dy) / (dx * dx + dy * dy or 1)))
        best = min(best, hypot(x + dx * f, y + dy * f))
    return best


def rank(routes, weather, hazards, now):
    for route in routes:
        hours = route["seconds"] / 3600
        dark = weather["dark"] or now + route["seconds"] >= weather["sunset"]
        fog = max(0, 1 - weather["visibility"] / 2000)
        nearby = [h for h in hazards if offset(h["point"], route["path"]) <= 60]
        route["cost"] = {
            "Distance": round(route["meters"] / 200, 1),
            "Time": round(hours * 12, 1),
            "Darkness": round(hours * 16 * dark, 1),
            "Visibility": round(hours * 25 * fog, 1),
            "Reports": sum(HAZARDS[h["kind"]] for h in nearby),
        }
        route["score"] = round(sum(route["cost"].values()), 1)
    return sorted(routes, key=lambda r: r["score"])


DEFAULTS = {"stop": 3, "deviation": 100, "interval": 0, "response": 2, "backup": 3}


def settings(values):
    require(isinstance(values, dict) and not set(values) - set(DEFAULTS))
    opts = {**DEFAULTS, **values}
    for k, choices in dict(
        stop=(3, 5, 8, 10),
        deviation=(50, 100, 200),
        interval=(0, 10, 15, 30),
        response=(1, 2, 3),
        backup=(2, 3, 5),
    ).items():
        require(type(opts[k]) is int and opts[k] in choices, "Invalid safety setting")
    return opts


def schedule(s, now):
    interval = s["settings"]["interval"] * 60
    s["nextCheck"] = min(s["eta"], now + interval) if interval else s["eta"]


def record(s, now, text):
    s["events"] = (s.get("events", []) + [dict(at=now, text=text)])[-30:]


def start(route, now, options=None):
    p = route["path"][0]
    s = dict(
        progress=0,
        settings=settings(options or {}),
        started=now,
        share="",
        shareUntil=0,
        backupSent=False,
        id=token_hex(16),
        state="walking",
        route=route,
        limit=now + 28800,
        eta=now + route["seconds"],
        last=p,
        fix=None,
        beat=now,
        connected=True,
        anchor=p,
        since=now,
        trail=[],
        reason="",
        sent=False,
        ack=False,
        token="",
        expiry=0,
        ttl=now + 172800,
    )

    schedule(s, now)
    record(s, now, "Escort started")
    return s


def check(s, reason, now):
    if s["state"] == "walking":
        s.update(
            state="check", reason=reason, deadline=now + s["settings"]["response"] * 60
        )
        record(s, now, reason)


def alert(s, reason, now):
    if s["state"] in ("walking", "paused", "check"):
        s.update(
            state="alert",
            reason=reason,
            token=token_hex(32),
            expiry=now + 3600,
            backupAt=now + s["settings"]["backup"] * 60,
        )
        record(s, now, "Alert · " + reason)


def tick(s, now):
    s["connected"] = now - s["beat"] < 75
    if s["state"] == "paused" and now >= s["pauseUntil"]:
        s["state"] = "walking"
        check(s, "Pause ended", s["pauseUntil"])
    if s["state"] == "walking" and now >= s["nextCheck"]:
        check(
            s,
            "Arrival time reached" if now >= s["eta"] else "Scheduled check-in",
            s["nextCheck"],
        )
    if s["state"] == "check" and now >= s["deadline"]:
        alert(s, "Missed check-in · " + s["reason"], now)


def locate(s, p, now, age=0):
    point(p)
    path = s["route"]["path"]
    old = s["last"]
    stamp = now - age
    if s["fix"] is not None and stamp <= s["fix"]:
        return
    dt = stamp - s["fix"] if s["fix"] is not None else 0
    step = distance(old, p)
    if offset(p, path) <= s["settings"]["deviation"]:
        future = remaining({**s, "last": p})
        length = sum(distance(a, b) for a, b in zip(path, path[1:]))
        left = sum(distance(a, b) for a, b in zip(future, future[1:]))
        s["progress"] = max(0, min(100, round(100 * (1 - left / max(length, 1)))))
    if s["state"] == "paused":
        s.update(last=p, fix=stamp, trail=(s["trail"] + [p])[-400:])
        return
    if now < s.get("resume", 0) and distance(p, path[-1]) > 45:
        s.update(anchor=p, since=now)
    elif distance(p, path[-1]) <= 45 and not s.get("arrival_seen"):
        s["arrival_seen"] = True
        check(s, "Near destination", now)
    elif offset(p, path) > s["settings"]["deviation"]:
        check(s, "Off route", now)
    elif 5 <= dt <= 60 and step / dt > 7 and step / dt - s.get("speed", 1) > 4:
        check(s, "Sudden speed increase", now)
    elif dt and distance(p, path[-1]) - distance(old, path[-1]) > 45:
        check(s, "Moving away from destination", now)
    if distance(p, path[-1]) > 80:
        s["arrival_seen"] = False
    if s["fix"] is None or distance(p, s["anchor"]) > 25 or dt > 75:
        s.update(anchor=p, since=now)
    elif now - s["since"] >= s["settings"]["stop"] * 60:
        check(s, f"Stopped for {s['settings']['stop']} minutes", now)
    if dt:
        s["speed"] = step / dt
    s.update(last=p, fix=stamp, trail=(s["trail"] + [p])[-400:])


def act(s, action, data, now):
    tick(s, now)
    if action == "beat":
        s.update(beat=now, connected=True)
        if data.get("point") is not None:
            age = data.get("age", 0)
            require(type(age) == int and 0 <= age <= 20)
            locate(s, data["point"], now, age)
    elif action == "pause":
        minutes = data.get("minutes")
        require(
            s["state"] == "walking" and type(minutes) == int and minutes in (5, 10, 15),
            "Cannot pause now",
        )
        until = now + minutes * 60
        require(until < s["limit"], "Pause exceeds journey limit")
        s.update(
            state="paused",
            pauseUntil=until,
            eta=min(s["limit"], s["eta"] + minutes * 60),
            nextCheck=until,
        )
        record(s, now, f"Paused for {minutes} min")
    elif action == "resume":
        require(s["state"] == "paused", "Respond to the check-in")
        s.update(
            state="walking",
            eta=s["eta"] - (s["pauseUntil"] - now),
            anchor=s["last"],
            since=now,
        )
        schedule(s, now)
        record(s, now, "Walk resumed")
    elif action == "share":
        require(
            data.get("consent") is True and now < s["limit"], "Confirm sharing first"
        )
        s.update(share=token_hex(32), shareUntil=min(now + 3600, s["limit"]))
        record(s, now, "Live link created")
    elif action == "revoke":
        s.update(share="", shareUntil=0)
        record(s, now, "Live link revoked")
    elif action == "sos":
        alert(s, "Silent SOS", now)
    elif action == "continue":
        require(
            s["state"] == "check" and now < s["limit"],
            "Check-in expired or eight-hour limit reached",
        )
        s.update(
            state="walking",
            reason="",
            since=now,
            resume=now + 60,
            eta=min(s["limit"], max(s["eta"], now + 300)),
        )
        schedule(s, now)
        record(s, now, "Safety confirmed · continuing")
    elif action == "safe":
        s.update(
            state="closed", share="", shareUntil=0, token="", expiry=0, ttl=now + 3600
        )
    elif action == "ack":
        require(s["state"] == "alert")
        if not s["ack"]:
            record(s, now, "Alert acknowledged")
        s["ack"] = True
    else:
        require(action == "tick")


def public(s):
    return {
        k: s[k]
        for k in (
            "id",
            "state",
            "reason",
            "connected",
            "beat",
            "fix",
            "last",
            "trail",
            "route",
            "eta",
            "deadline",
            "ack",
            "sent",
            "expiry",
            "nextCheck",
            "pauseUntil",
            "backupAt",
            "backupSent",
            "started",
            "settings",
            "events",
            "progress",
            "hasBackup",
            "shareUntil",
        )
        if k in s
    }


def message(s, origin):
    stamp = lambda t: datetime.fromtimestamp(t, timezone.utc).isoformat()
    fix = (
        str(s["last"]) + " at " + stamp(s["fix"])
        if s["fix"]
        else "No GPS fix. Planned origin only: " + str(s["last"])
    )
    return "\n".join(
        [
            s["reason"],
            "Last location: " + fix,
            "Heartbeat: "
            + ("recent" if s["connected"] else "missing")
            + " at "
            + stamp(s["beat"]),
            "Private tracking link expires " + stamp(s["expiry"]),
            origin + "/#incident=" + s["id"] + "." + s["token"],
            "Contact the traveller. If danger is imminent contact local emergency services.",
        ]
    )


def remaining(s):
    path = s["route"]["path"]
    p = s["last"]
    i = min(range(1, len(path)), key=lambda i: offset(p, [path[i - 1], path[i]]))
    return [p] + path[i:]


def new_hazards(s, items):
    path = remaining(s)
    return [
        h
        for h in items
        if h.get("id")
        and h["id"] not in s.get("seen", [])
        and offset(h["point"], path) <= 60
    ]


def compare(s, options, now):
    path = remaining(s)
    meters = sum(distance(x, y) for x, y in zip(path, path[1:]))
    r = s["route"]
    current = dict(
        path=path,
        meters=round(meters),
        seconds=round(meters * r["seconds"] / max(1, r["meters"])),
    )
    rank([current], options["weather"], options["hazards"], now)
    return current
