import unittest
from unittest.mock import patch
import demo
from moto import mock_aws

aws = mock_aws()
aws.start()
demo.setup()
import app
from core import distance, offset

A = [23.41, 85.44]
B = [23.42, 85.44]
T = 1900000000


class Service(unittest.TestCase):
    def setUp(self):
        self.u = self._testMethodName
        app.table.delete_item(Key={"pk": "reports"})
        self.plan = app.handle(self.u, {"action": "plan", "from": A, "to": B}, T)
        self.data = dict(
            action="start", index=0, consent=True, planId=self.plan["planId"]
        )
        self.s = app.handle(self.u, self.data, T)["trip"]
        self.sid = self.s["id"]

    def call(self, action, t=T, **kw):
        return app.handle(self.u, dict(action=action, id=self.sid, **kw), t)

    def test_offline(self):
        self.call("beat", point=A)
        eta = self.s["eta"]
        s = self.call("tick", eta)["trip"]
        self.assertFalse(s["connected"])
        self.assertEqual(s["fix"], T)
        self.assertEqual(self.call("tick", eta + 119)["trip"]["state"], "check")
        self.assertTrue(self.call("tick", eta + 120)["trip"]["sent"])

    def test_ownership(self):
        with self.assertRaises(ValueError):
            app.handle("other", dict(action="safe", id=self.sid), T)
        with self.assertRaises(ValueError):
            app.handle(self.u, self.data, T)
        self.call("safe")
        with self.assertRaises(ValueError):
            app.handle(self.u, {**self.data, "consent": False}, T)

    def test_stale_worker(self):
        self.call("safe")
        app.handle(self.u, self.data, T)
        self.assertTrue(
            app.handle(self.u, dict(action="tick", id=self.sid), T + 9999, worker=True)[
                "done"
            ]
        )
        self.assertEqual(self.call("status")["trip"]["state"], "walking")

    def test_link(self):
        token = self.call("sos")["demoLink"]

        def guest(action, t=T, key=token):
            return app.handle(None, dict(action=action, token=key), t, guest=True)[
                "trip"
            ]

        with self.assertRaises(ValueError):
            guest("safe")
        with self.assertRaises(ValueError):
            guest("view", key=token[:-1] + "!")
        self.assertTrue(guest("ack")["ack"])
        self.assertEqual(guest("view")["state"], "alert")
        self.assertNotIn("token", guest("view"))
        with self.assertRaises(ValueError):
            guest("view", T + 3600)
        self.call("safe")
        with self.assertRaises(ValueError):
            guest("view")

    def test_arrival(self):
        self.assertEqual(
            self.call("beat", point=B)["trip"]["reason"], "Near destination"
        )
        self.assertEqual(self.call("continue", T + 10)["trip"]["state"], "walking")

    def test_stop(self):
        for delta in range(0, 181, 20):
            s = self.call("beat", T + delta, point=A)["trip"]
        self.assertIn("Stopped", s["reason"])

    def test_deviation(self):
        self.assertEqual(
            self.call("beat", point=[23.41, 85.46])["trip"]["reason"], "Off route"
        )

    def test_speed(self):
        self.call("beat", point=A)
        self.assertIn(
            "speed", self.call("beat", T + 10, point=[23.411, 85.44])["trip"]["reason"]
        )

    def test_direction(self):
        self.call("beat", point=[23.412, 85.44])
        self.assertIn(
            "away", self.call("beat", T + 30, point=[23.411, 85.44])["trip"]["reason"]
        )

    def test_distance(self):
        self.assertAlmostEqual(distance(A, B), 1112, delta=2)
        self.assertLess(offset([23.415, 85.44], [A, B]), 1)

    def test_report(self):
        self.call("report", point=[23.415, 85.44], kind="Dense fog")
        plan = app.handle(self.u, {"action": "plan", "from": A, "to": B}, T)
        self.assertTrue(any(r["cost"]["Reports"] for r in plan["routes"]))
        self.assertFalse(app.reports(T + 86401))

    def test_cloud(self):
        self.call("safe")
        app.put("profile/" + self.u, app.contacts.defaults(True), T + 10000)
        with patch.object(app, "local", False), patch.object(
            app, "sns"
        ) as sns, patch.object(app, "sfn") as sfn, patch.dict(
            app.os.environ,
            TOPIC_PREFIX="arn:",
            MACHINE="test",
            ORIGIN="https://example.org",
        ):
            sns.list_subscriptions_by_topic.return_value = {
                "Subscriptions": [
                    dict(
                        Protocol="email",
                        SubscriptionArn="arn:ok",
                        Endpoint="meera@example.org",
                    )
                ]
            }
            self.sid = app.handle(self.u, self.data, T)["trip"]["id"]
            sfn.start_execution.assert_called_once()
            self.call("sos")
            self.call("tick", T + 70)
            sns.publish.assert_called_once()
            self.assertIn(
                "https://example.org/#incident=",
                sns.publish.call_args.kwargs["Message"],
            )

    def test_pause(self):
        s = self.call("pause", minutes=5)["trip"]
        self.assertEqual(s["eta"], self.s["eta"] + 300)
        self.assertEqual(self.call("beat", T + 60, point=B)["trip"]["state"], "paused")
        self.assertEqual(self.call("tick", T + 300)["trip"]["reason"], "Pause ended")
        self.assertTrue(self.call("tick", T + 420)["trip"]["sent"])

    def test_resume(self):
        self.call("pause", minutes=10)
        s = self.call("resume", T + 70)["trip"]
        self.assertEqual(s["eta"], self.s["eta"] + 70)
        self.assertEqual(s["state"], "walking")
        self.call("pause", T + 80, minutes=15)
        self.assertTrue(self.call("sos", T + 90)["trip"]["sent"])

    def test_read_only(self):
        token = self.call("share", consent=True)["liveLink"]

        def access(action="view", at=T):
            return app.handle(None, dict(action=action, token=token), at, guest=True)

        self.assertEqual(access()["scope"], "live")
        self.assertNotIn("liveLink", access())
        with self.assertRaises(ValueError):
            access(at=T + 3600)
        self.call("sos")
        with self.assertRaises(ValueError):
            access("ack")
        self.call("revoke")
        with self.assertRaises(ValueError):
            access()

    def test_backup(self):
        self.call("sos")
        self.assertFalse(self.call("tick", T + 179)["trip"]["backupSent"])
        self.assertTrue(self.call("tick", T + 180)["trip"]["backupSent"])
        self.call("tick", T + 400)
        self.assertEqual(app.get("trip/" + self.u)["published"], ["primary", "backup"])

    def test_ack_suppresses_backup(self):
        token = self.call("sos")["demoLink"]
        app.handle(None, dict(action="ack", token=token), T + 60, guest=True)
        self.assertFalse(self.call("tick", T + 200)["trip"]["backupSent"])

    def test_settings(self):
        with self.assertRaises(ValueError):
            self.call("settings", settings={"stop": 0})
        self.call("safe")
        with self.assertRaises(ValueError):
            self.call("settings", settings={"stop": 0})
        self.call("settings", settings=dict(stop=8, interval=10))
        s = app.handle(self.u, self.data, T)["trip"]
        self.sid = s["id"]
        self.assertEqual(s["nextCheck"], T + 600)
        for i in range(0, 480, 20):
            self.assertEqual(
                self.call("beat", T + i, point=A)["trip"]["state"], "walking"
            )
        self.assertEqual(self.call("beat", T + 480, point=A)["trip"]["state"], "check")
        self.assertTrue(self.call("tick", T + 600)["trip"]["sent"])

    def test_contact_management(self):
        self.call("safe")
        self.call("addContact", name="A", email="a@example.com", permission=True)
        self.call("makePrimary", contactId="backup")
        rows = self.call("removeContact", contactId="primary")["contacts"]
        self.assertEqual(rows[0]["role"], "primary")
        self.assertEqual(len(rows), 2)
        self.assertNotEqual(rows, self.call_other_profile())

    def call_other_profile(self):
        return app.handle("someone", dict(action="profile"), T)["contacts"]

    def test_reroute(self):
        self.call("beat", point=A)
        self.call("report", point=[23.415, 85.44], kind="Broken light")
        self.assertTrue(self.call("status")["ahead"])
        option = self.call("replan")
        self.assertLess(option["routes"][0]["score"], option["current"]["score"])
        self.assertEqual(self.call("status")["trip"]["route"], self.s["route"])
        result = self.call("reroute", T + 10, index=0, planId=option["planId"])["trip"]
        self.assertEqual(result["eta"], T + 10 + result["route"]["seconds"])
        self.assertFalse(self.call("status", T + 10)["ahead"])

    def test_nearby_and_search(self):
        self.assertTrue(self.call("search", text="BIT")["matches"])
        places = self.call("nearby", point=A)["places"]
        self.assertLess(places[0]["meters"], places[-1]["meters"])

    def test_alert_cannot_be_acknowledged_via_owner_route(self):
        self.call("sos")
        with self.assertRaises(ValueError):
            self.call("ack")
        self.assertFalse(self.call("status")["trip"]["ack"])

    def test_bad_settings_and_pause(self):
        for bad in [0, True, 6, -3]:
            with self.assertRaises(ValueError):
                self.call("pause", minutes=bad)
        self.call("safe")
        for bad in [
            {"deviation": 0},
            {"response": False},
            {"interval": -30},
            {"backup": 100},
            {"secret": 1},
        ]:
            with self.assertRaises(ValueError):
                self.call("settings", settings=bad)

    def test_stale_replan(self):
        with self.assertRaises(ValueError):
            self.call("replan")
        self.call("beat", point=A)
        choice = self.call("replan")
        with self.assertRaises(ValueError):
            self.call("reroute", T + 130, index=0, planId=choice["planId"])
        self.assertEqual(self.call("status", T + 131)["trip"]["route"], self.s["route"])

    def test_replacement_and_end_revoke_live_token(self):
        token = self.call("share", consent=True)["liveLink"]
        new = self.call("share", consent=True)["liveLink"]
        with self.assertRaises(ValueError):
            app.handle(None, dict(action="view", token=token), T, guest=True)
        self.call("safe")
        with self.assertRaises(ValueError):
            app.handle(None, dict(action="view", token=new), T, guest=True)

    def test_cloud_backup_and_retry(self):
        with patch.object(app, "local", False), patch.object(
            app, "sns"
        ) as sns, patch.dict(
            app.os.environ, TOPIC_PREFIX="arn:", ORIGIN="https://example.org"
        ):
            sns.publish.side_effect = [RuntimeError("provider down"), {}, {}]
            self.assertFalse(self.call("sos")["trip"]["sent"])
            self.call("tick", T + 20)
            self.assertEqual(sns.publish.call_count, 1)
            self.assertTrue(self.call("tick", T + 31)["trip"]["sent"])
            self.call("tick", T + 185)
            self.assertEqual(sns.publish.call_count, 3)
            self.assertTrue(
                sns.publish.call_args.kwargs["TopicArn"].endswith("-backup")
            )

    def test_pending_contact_cannot_start(self):
        self.call("safe")
        app.put("profile/" + self.u, app.contacts.defaults(True), T + 10000)
        with patch.object(app, "local", False), patch.object(
            app, "sns"
        ) as sns, patch.dict(app.os.environ, TOPIC_PREFIX="arn:"):
            sns.list_subscriptions_by_topic.return_value = {
                "Subscriptions": [
                    dict(
                        Protocol="email",
                        SubscriptionArn="PendingConfirmation",
                        Endpoint="meera@example.org",
                    )
                ]
            }
            with self.assertRaises(ValueError):
                app.handle(self.u, self.data, T + 10)

    def test_progress(self):
        self.call("beat", point=A)
        s = self.call("beat", T + 60, point=[23.415, 85.44])["trip"]
        self.assertEqual(s["progress"], 50)
        self.assertEqual(self.call("beat", T + 120, point=B)["trip"]["progress"], 100)
