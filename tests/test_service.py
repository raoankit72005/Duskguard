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
        with patch.object(app, "local", False), patch.object(
            app, "sns"
        ) as sns, patch.object(app, "sfn") as sfn, patch.dict(
            app.os.environ,
            TOPIC_PREFIX="arn:",
            MACHINE="test",
            ORIGIN="https://example.org",
        ):
            sns.list_subscriptions_by_topic.return_value = {
                "Subscriptions": [dict(Protocol="email", SubscriptionArn="arn:ok")]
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
