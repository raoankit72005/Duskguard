"""One private SNS email topic per contact, with an opaque server-generated ID."""

import re, os, secrets
from core import require, DEFAULTS


def defaults(local):
    rows = []
    if local:
        rows = [
            dict(id="primary", name="Meera", email="meera@example.org", role="primary"),
            dict(id="backup", name="Vikram", email="vikram@example.org", role="backup"),
        ]
    return {"contacts": rows, "settings": DEFAULTS.copy(), "version": 0}


def topic(user, row):
    return os.environ["TOPIC_PREFIX"] + "contact-" + user + "-" + row["id"]


def confirmed(sns, user, row, local):
    if local:
        return True
    try:
        subs = sns.list_subscriptions_by_topic(TopicArn=topic(user, row))[
            "Subscriptions"
        ]
    except sns.exceptions.NotFoundException:
        return False
    return (
        len(subs) == 1
        and subs[0]["Protocol"] == "email"
        and subs[0]["SubscriptionArn"].startswith("arn:")
        and subs[0]["Endpoint"].lower() == row["email"]
    )


def directory(sns, user, profile, local):
    return [
        dict(r, confirmed=confirmed(sns, user, r, local)) for r in profile["contacts"]
    ]


def edit(sns, user, profile, d, now, local, persist):
    rows = profile["contacts"]
    action = d["action"]
    if action == "addContact":
        name = d["name"].strip()
        email = d["email"].strip().lower()
        require(d.get("permission") is True, "Confirm contact consent")
        require(len(rows) < 4 and 0 < len(name) <= 40, "Use up to four contacts")
        require(
            len(email) <= 200 and re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email),
            "Invalid email",
        )
        require(not any(r["email"] == email for r in rows), "Email already listed")
        times = [t for t in profile.get("invites", []) if now - t < 86400]
        require(len(times) < 8, "Daily invitation limit reached")
        profile["invites"] = times + [now]
        row = dict(
            name=name,
            email=email,
            id=secrets.token_hex(12),
            role="backup" if rows else "primary",
        )
        rows.append(row)
        persist()
        if not local:
            arn = topic(user, row)
            sns.create_topic(Name=arn.split(":")[-1])
            sns.subscribe(TopicArn=arn, Protocol="email", Endpoint=email)
        return
    row = next((r for r in rows if r["id"] == d["contactId"]), None)
    require(row, "Unknown contact")
    if action == "removeContact":
        rows.remove(row)
        if rows and row["role"] == "primary":
            rows[0]["role"] = "primary"
    else:
        require(action == "makePrimary")
        for r in rows:
            r["role"] = "primary" if r is row else "backup"
    persist()
    if not local and action == "removeContact":
        sns.delete_topic(TopicArn=topic(user, row))
