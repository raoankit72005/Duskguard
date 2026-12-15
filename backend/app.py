import os, time, json, secrets, boto3, base64
from core import (
    require,
    point,
    HAZARDS,
    act,
    start,
    public,
    message,
    tick,
    record,
    settings,
    compare,
    new_hazards,
    distance,
    schedule,
)
from routes import plan, search, nearby
import contacts

table = boto3.resource("dynamodb").Table(os.environ["TABLE"])
sns = boto3.client("sns")
sfn = boto3.client("stepfunctions")
local = bool(os.getenv("LOCAL_DEMO"))


def get(pk):
    item = table.get_item(Key={"pk": pk}, ConsistentRead=True).get("Item")
    return json.loads(item["body"]) if item else None


def put(pk, value, ttl, version=None):
    item = dict(pk=pk, body=json.dumps(value, separators=(",", ":")), ttl=ttl)
    options = {}
    if version is not None:
        item["revision"] = version + 1
        options = (
            dict(
                ConditionExpression="revision = :v",
                ExpressionAttributeValues={":v": version},
            )
            if version
            else dict(ConditionExpression="attribute_not_exists(pk)")
        )
        value["version"] = version + 1
        item["body"] = json.dumps(value, separators=(",", ":"))
    table.put_item(Item=item, **options)


def save(user, s):
    put("trip/" + user, s, s["ttl"], s.get("version", 0))


def contact(token, now):
    require(
        isinstance(token, str) and token.isascii() and len(token) == 97, "Invalid link"
    )
    sid, secret = token.split(".", 1)
    user = get("link/" + sid)
    s = get("trip/" + user) if user else None
    require(s and s["id"] == sid and s["state"] != "closed", "Link expired or revoked")
    if now < s.get("shareUntil", 0) and secrets.compare_digest(s["share"], secret):
        return user, s, "live"
    require(
        s["state"] == "alert"
        and now < s["expiry"]
        and secrets.compare_digest(s["token"], secret),
        "Link expired or revoked",
    )
    return user, s, "incident"


def notify(user, s, now):
    if s["state"] != "alert" or s["ack"] or now >= s["expiry"]:
        return
    put("link/" + s["id"], user, max(s["expiry"], s.get("shareUntil", 0)))
    for target in s["targets"]:
        backup = target["role"] == "backup"
        if backup and now < s["backupAt"]:
            continue
        if target["id"] in s["published"] or now < target.get("lease", 0):
            continue
        target["lease"] = now + 30
        save(user, s)
        if not local:
            try:
                sns.publish(
                    TopicArn=contacts.topic(user, target),
                    Subject=(
                        "DuskGuard safety alert"
                        if not backup
                        else "DuskGuard follow-up · no acknowledgement"
                    ),
                    Message=message(s, os.environ["ORIGIN"]),
                )
            except Exception as exc:
                print("SNS publish failed", type(exc).__name__)
                continue
        # Record the receipt even when a heartbeat raced our publish.
        for _ in range(5):
            current = get("trip/" + user)
            if current["id"] != s["id"] or current["state"] != "alert":
                return
            current["published"].append(target["id"])
            key = "backupSent" if backup else "sent"
            if not current[key]:
                record(
                    current,
                    now,
                    "Backup alert submitted" if backup else "Primary alert submitted",
                )
            current[key] = True
            try:
                save(user, current)
                s.update(current)
                if current["ack"]:
                    return
                break
            except table.meta.client.exceptions.ConditionalCheckFailedException:
                continue
        else:
            raise RuntimeError("Notification receipt conflict")


def reports(now):
    return [h for h in (get("reports") or {}).get("items", []) if h["until"] > now]


def routing_key():
    if local:
        return None
    return boto3.client("ssm").get_parameter(
        Name=os.environ["KEY_PATH"], WithDecryption=True
    )["Parameter"]["Value"]


def profile_for(user):
    return get("profile/" + user) or contacts.defaults(local)


def manage(user, d, now, s):
    action = d["action"]
    profile = profile_for(user)

    def persist():
        put("profile/" + user, profile, now + 365 * 86400, profile["version"])

    if action != "profile":
        require(not s or s["state"] == "closed", "End the walk before editing")
        if action == "settings":
            profile["settings"] = settings(d["settings"])
            persist()
        else:
            contacts.edit(sns, user, profile, d, now, local, persist)
    return dict(
        version=profile["version"],
        settings=profile["settings"],
        contacts=contacts.directory(sns, user, profile, local),
    )


def route_options(user, s, d, now):
    change = d["action"] == "replan"
    if change:
        require(
            s and s["id"] == d["id"] and s["state"] == "walking", "Walk unavailable"
        )
        require(s["fix"] and now - s["fix"] <= 75, "Wait for a recent GPS fix")
        d = {"from": s["last"], "to": s["route"]["path"][-1]}
    options = plan(d, reports(now), now, routing_key())
    options.update(until=now + (120 if change else 900), planId=secrets.token_hex(12))
    if change:
        options["current"] = compare(s, options, now)
    for i, r in enumerate(options["routes"]):
        put(
            "plan/" + user + "/" + str(i),
            dict(
                route=r,
                until=options["until"],
                id=options["planId"],
                seen=[h.get("id") for h in options["hazards"]],
                trip=s["id"] if change else None,
            ),
            options["until"],
        )
    return options


def option_for(user, d, now, sid=None):
    require(type(d["index"]) == int and 0 <= d["index"] < 3)
    option = get("plan/" + user + "/" + str(d["index"]))
    require(
        option
        and option["until"] > now
        and option["id"] == d["planId"]
        and option["trip"] == sid,
        "Recalculate routes",
    )
    return option


def begin(user, d, now, s):
    require(d.get("consent") is True, "Location consent required")
    require(not s or s["state"] == "closed", "Journey already active")
    option = option_for(user, d, now)
    profile = profile_for(user)
    targets = [
        dict(id=r["id"], role=r["role"])
        for r in contacts.directory(sns, user, profile, local)
        if r["confirmed"]
    ]
    require(
        any(t["role"] == "primary" for t in targets),
        "Confirm your primary contact first",
    )
    trip = start(option["route"], now, profile["settings"])
    trip.update(
        version=s["version"] if s else 0,
        targets=targets,
        hasBackup=len(targets) > 1,
        published=[],
        seen=option["seen"],
    )
    if not local:
        sfn.start_execution(
            stateMachineArn=os.environ["MACHINE"],
            name=trip["id"],
            input=json.dumps(dict(user=user, id=trip["id"])),
        )
    save(user, trip)
    return trip


def handle(user, d, now, guest=False, worker=False):
    action = d.get("action")
    if guest:
        require(action in ("view", "ack"))
        user, s, scope = contact(d.get("token"), now)
        require(action == "view" or scope == "incident", "Read-only link")
    else:
        require(user and action not in ("ack", "view"), "Contact link required")
        s = get("trip/" + user)
    if worker and (not s or s["id"] != d["id"] or s["state"] == "closed"):
        return {"done": True}
    if action in ("profile", "settings", "addContact", "removeContact", "makePrimary"):
        return manage(user, d, now, s)
    if action == "search":
        return dict(matches=search(d["text"], routing_key(), d.get("center")))
    if action == "nearby":
        return dict(places=nearby(d["point"]))
    if action == "report":
        require(d["kind"] in HAZARDS)
        old = get("reports") or {}
        items = [h for h in old.get("items", []) if h["until"] > now][-199:]
        items.append(
            dict(
                id=secrets.token_hex(8),
                point=point(d["point"]),
                kind=d["kind"],
                until=now + 86400,
            )
        )
        put("reports", {"items": items}, now + 86400, old.get("version", 0))
        return {"hazards": items}
    if action in ("plan", "replan"):
        return route_options(user, s, d, now)
    if action == "start":
        s = begin(user, d, now, s)
    elif action not in ("view", "status"):
        require(
            s and s["state"] != "closed" and (guest or s["id"] == d.get("id")),
            "Refresh journey",
        )
        if action in ("reroute", "dismiss"):
            tick(s, now)
            require(s["state"] == "walking", "Check journey status first")
            option = option_for(user, d, now, s["id"])
            require(s.get("lastPlan") != option["id"], "Route already processed")
            if action == "reroute":
                require(
                    s["fix"]
                    and now - s["fix"] <= 75
                    and distance(s["last"], option["route"]["path"][0]) <= 100,
                    "Location changed. Recalculate routes.",
                )
                due = s["nextCheck"] if s["settings"]["interval"] else s["limit"]
                s.update(
                    progress=0,
                    route=option["route"],
                    eta=min(s["limit"], now + option["route"]["seconds"]),
                )
                schedule(s, now)
                s["nextCheck"] = min(s["nextCheck"], due)
                record(s, now, "Route and arrival time updated")
            s["seen"] = option["seen"]
            s["lastPlan"] = option["id"]
        else:
            act(s, action, d, now)
        save(user, s)
        if action == "share":
            put("link/" + s["id"], user, max(s["shareUntil"], s["expiry"]))
        notify(user, s, now)
    if worker:
        return {"done": s["state"] == "alert" and now >= s["expiry"]}
    result = {"trip": public(s) if s and s["state"] != "closed" else None, "now": now}
    if guest:
        result["scope"] = scope
        for k in ("events", "settings", "shareUntil"):
            result["trip"].pop(k, None)
        return result
    if action == "status":
        result["hazards"] = reports(now)
        if s and s["state"] == "walking":
            result["ahead"] = new_hazards(s, result["hazards"])
    if s and now < s.get("shareUntil", 0):
        result["liveLink"] = s["id"] + "." + s["share"]
    if local and s and s["token"] and now < s["expiry"]:
        result["demoLink"] = s["id"] + "." + s["token"]
    return result


def handler(event, context):
    now = int(time.time())
    if "requestContext" not in event:
        return handle(
            event["user"], dict(action="tick", id=event["id"]), now, worker=True
        )
    status = 200
    try:
        ctx = event["requestContext"]
        guest = ctx["http"]["path"].endswith("/incident")
        user = None if guest else ctx["authorizer"]["jwt"]["claims"]["sub"]
        body = event["body"]
        if event.get("isBase64Encoded"):
            body = base64.b64decode(body)
        require(len(body) < 4096)
        data = json.loads(body)
        require(isinstance(data, dict))
        result = handle(user, data, now, guest)
    except table.meta.client.exceptions.ConditionalCheckFailedException:
        status, result = 409, {"error": "Update conflict. Retry."}
    except (AttributeError, ValueError, KeyError, TypeError, OverflowError) as err:
        status, result = 400, {
            "error": (
                str(err)
                if type(err) == ValueError and len(str(err)) < 65
                else "Invalid request or provider data"
            )
        }
    except Exception as err:
        print("Service error", type(err).__name__)
        status, result = 503, {
            "error": "Service unavailable. Refresh and verify journey or contact setup."
        }
    return {
        "statusCode": status,
        "headers": {"Content-Type": "application/json", "Cache-Control": "no-store"},
        "body": json.dumps(result),
    }
