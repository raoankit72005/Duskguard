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


def start(route, now):
    p = route["path"][0]
    return dict(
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


def check(s, reason, now):
    if s["state"] == "walking":
        s.update(state="check", reason=reason, deadline=now + 120)


def alert(s, reason, now):
    if s["state"] in ("walking", "check"):
        s.update(state="alert", reason=reason, token=token_hex(32), expiry=now + 3600)


def tick(s, now):
    s["connected"] = now - s["beat"] < 75
    if s["state"] == "walking" and now >= s["eta"]:
        check(s, "Arrival time reached", s["eta"])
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
    if now < s.get("resume", 0) and distance(p, path[-1]) > 45:
        s.update(anchor=p, since=now)
    elif distance(p, path[-1]) <= 45 and not s.get("arrival_seen"):
        s["arrival_seen"] = True
        check(s, "Near destination", now)
    elif offset(p, path) > 100:
        check(s, "Off route", now)
    elif 5 <= dt <= 60 and step / dt > 7 and step / dt - s.get("speed", 1) > 4:
        check(s, "Sudden speed increase", now)
    elif dt and distance(p, path[-1]) - distance(old, path[-1]) > 45:
        check(s, "Moving away from destination", now)
    if distance(p, path[-1]) > 80:
        s["arrival_seen"] = False
    if s["fix"] is None or distance(p, s["anchor"]) > 25 or dt > 75:
        s.update(anchor=p, since=now)
    elif now - s["since"] >= 180:
        check(s, "Stopped for three minutes", now)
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
    elif action == "safe":
        s.update(state="closed", token="", expiry=0, ttl=now + 3600)
    elif action == "ack":
        require(s["state"] == "alert")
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
