import os, time, json, secrets, boto3, base64
from core import require, point, HAZARDS, act, start, public, message
from routes import plan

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
    require(isinstance(token, str) and len(token) == 97, "Invalid link")
    sid, secret = token.split(".", 1)
    user = get("link/" + sid)
    s = get("trip/" + user) if user else None
    require(
        s
        and s["id"] == sid
        and s["state"] == "alert"
        and now < s["expiry"]
        and secrets.compare_digest(s["token"], secret),
        "Link expired or revoked",
    )
    return user, s


def notify(user, s, now):
    if (
        s["state"] != "alert"
        or now >= s["expiry"]
        or s["sent"]
        or now < s.get("lease", 0)
    ):
        return
    s["lease"] = now + 30
    save(user, s)
    put("link/" + s["id"], user, s["expiry"])
    if not local:
        sns.publish(
            TopicArn=s["topic"],
            Subject="DuskGuard safety alert",
            Message=message(s, os.environ["ORIGIN"]),
        )
    for _ in range(5):
        current = get("trip/" + user)
        if current["id"] != s["id"] or current["state"] != "alert":
            return
        current["sent"] = True
        try:
            save(user, current)
            s.update(current)
            return
        except table.meta.client.exceptions.ConditionalCheckFailedException:
            continue
    raise RuntimeError("Notification receipt conflict")


def reports(now):
    return [h for h in (get("reports") or {}).get("items", []) if h["until"] > now]


def handle(user, d, now, guest=False, worker=False):
    action = d.get("action")
    if guest:
        require(action in ("view", "ack"))
        user, s = contact(d.get("token"), now)
    else:
        require(user)
        s = get("trip/" + user)
    if worker and (not s or s["id"] != d["id"] or s["state"] == "closed"):
        return {"done": True}
    if action == "report":
        require(d["kind"] in HAZARDS)
        old = get("reports") or {}
        items = [h for h in old.get("items", []) if h["until"] > now][-199:]
        items.append(dict(point=point(d["point"]), kind=d["kind"], until=now + 86400))
        put("reports", {"items": items}, now + 86400, old.get("version", 0))
        return {"hazards": items}
    if action == "plan":
        key = (
            None
            if local
            else boto3.client("ssm").get_parameter(
                Name=os.environ["KEY_PATH"], WithDecryption=True
            )["Parameter"]["Value"]
        )
        options = plan(d, reports(now), now, key)
        options.update(until=now + 900, planId=secrets.token_hex(12))
        for i, r in enumerate(options["routes"]):
            put(
                "plan/" + user + str(i),
                dict(route=r, until=now + 900, id=options["planId"]),
                now + 900,
            )
        return options
    if action == "start":
        require(d.get("consent") is True, "Location consent required")
        require(not s or s["state"] == "closed", "Journey already active")
        option = get("plan/" + user + str(int(d["index"])))
        require(
            option and option["until"] > now and option["id"] == d["planId"],
            "Recalculate routes",
        )
        trip = start(option["route"], now)
        trip["version"] = s["version"] if s else 0
        if not local:
            topic = os.environ["TOPIC_PREFIX"] + user
            subs = sns.list_subscriptions_by_topic(TopicArn=topic)["Subscriptions"]
            require(
                any(
                    x["Protocol"] == "email" and x["SubscriptionArn"].startswith("arn:")
                    for x in subs
                ),
                "Confirm an email subscription first",
            )
            trip["topic"] = topic
            sfn.start_execution(
                stateMachineArn=os.environ["MACHINE"],
                name=trip["id"],
                input=json.dumps(dict(user=user, id=trip["id"])),
            )
        save(user, trip)
        s = trip
    elif action not in ("view", "status"):
        require(
            s and s["state"] != "closed" and (guest or s["id"] == d.get("id")),
            "Refresh journey",
        )
        act(s, action, d, now)
        save(user, s)
        notify(user, s, now)
    if worker:
        return {"done": s["state"] == "alert" and now >= s["expiry"]}
    result = {"trip": public(s) if s and s["state"] != "closed" else None, "now": now}
    if not guest and action == "status" and not result["trip"]:
        result["hazards"] = reports(now)
    if local and s and s["token"] and not guest:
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
    except (ValueError, KeyError, TypeError, OverflowError) as err:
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
