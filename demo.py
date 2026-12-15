"""Loopback-only simulator. Mock AWS before importing the handler."""

import os, sys, time, json, threading
from http.server import BaseHTTPRequestHandler, HTTPServer

os.environ.update(
    TABLE="demo",
    LOCAL_DEMO="1",
    AWS_DEFAULT_REGION="us-east-1",
    AWS_ACCESS_KEY_ID="testing",
    AWS_SECRET_ACCESS_KEY="testing",
    AWS_EC2_METADATA_DISABLED="true",
)
sys.path.insert(0, "backend")
from moto import mock_aws
import boto3


def setup():
    boto3.client("dynamodb").create_table(
        TableName="demo",
        AttributeDefinitions=[dict(AttributeName="pk", AttributeType="S")],
        KeySchema=[dict(AttributeName="pk", KeyType="HASH")],
        BillingMode="PAY_PER_REQUEST",
    )


shift = 0
lock = threading.Lock()


def now():
    return int(time.time()) + shift


def work():
    while True:
        time.sleep(1)
        with lock:
            s = app.get("trip/demo")
            if s and s["state"] != "closed":
                app.handle("demo", dict(action="tick", id=s["id"]), now(), worker=True)


class Demo(BaseHTTPRequestHandler):
    def do_POST(self):
        global shift
        if self.headers.get("Content-Type") != "application/json" or self.path not in (
            "/journey",
            "/incident",
        ):
            return self.send_error(400)
        try:
            with lock:
                d = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                if self.path == "/journey" and d["action"] == "simulate":
                    s = app.get("trip/demo")
                    a, b = s["route"]["path"][0], s["route"]["path"][-1]

                    def beat(p):
                        app.handle(
                            "demo", dict(action="beat", point=p, id=s["id"]), now()
                        )

                    case = d["case"]
                    if case == "Stop":
                        beat(a)
                        for _ in range(10):
                            shift += 20
                            beat(a)
                    if case == "Deviation":
                        beat([a[0] + 0.006, a[1] - 0.006])
                    if case == "Arrival":
                        beat(b)
                    if case == "Offline":
                        shift += 80
                    if case == "Missed check":
                        shift += max(0, s.get("deadline", s["eta"] + 120) - now() + 1)
                    d = dict(action="tick", id=s["id"])
                result = app.handle("demo", d, now(), self.path == "/incident")
        except Exception as exc:
            result = {"error": str(exc)}
        self.send_response(400 if "error" in result else 200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(json.dumps(result).encode())


if __name__ == "__main__":
    with mock_aws():
        setup()
        import app

        threading.Thread(target=work, daemon=True).start()
        HTTPServer(("127.0.0.1", 8787), Demo).serve_forever()
