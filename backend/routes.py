import os, json, urllib.request as http
from concurrent.futures import ThreadPoolExecutor
from core import point, require, distance, rank


def fetch(url, data=None, key=None):
    req = http.Request(
        url,
        json.dumps(data).encode() if data else None,
        {"Content-Type": "application/json", "Authorization": key} if key else {},
    )
    with http.urlopen(req, timeout=8) as response:
        return json.load(response)


def weather(p):
    url = f"https://api.open-meteo.com/v1/forecast?latitude={p[0]}&longitude={p[1]}&current=visibility,is_day&daily=sunset&timezone=auto&timeformat=unixtime&forecast_days=1"
    w = fetch(url)
    return dict(
        visibility=int(w["current"]["visibility"]),
        dark=not bool(w["current"]["is_day"]),
        sunset=int(w["daily"]["sunset"][0]),
    )


def plan(data, hazards, now, key):
    a, b = point(data["from"]), point(data["to"])
    require(80 < distance(a, b) < 15000, "Choose points 80 m to 15 km apart")
    if os.getenv("LOCAL_DEMO"):
        mid = [(x + y) / 2 for x, y in zip(a, b)]
        paths = [[a, [mid[0] + d, mid[1] - d / 2], b] for d in (0, 0.002, -0.003)]
        routes = []
        for path in paths:
            m = sum(distance(x, y) for x, y in zip(path, path[1:]))
            routes.append(dict(path=path, meters=round(m), seconds=round(m / 1.3)))
        w = dict(visibility=520, dark=True, sunset=now - 1800)
    else:
        with ThreadPoolExecutor(2) as pool:
            forecast = pool.submit(weather, a)
            results = fetch(
                "https://api.openrouteservice.org/v2/directions/foot-walking/geojson",
                {
                    "coordinates": [a[::-1], b[::-1]],
                    "alternative_routes": {
                        "target_count": 3,
                        "share_factor": 0.8,
                        "weight_factor": 1.5,
                    },
                    "instructions": False,
                },
                key,
            )
            w = forecast.result()
        routes = []
        for f in results["features"]:
            stats = f["properties"]["summary"]
            path = [point(x[:2][::-1]) for x in f["geometry"]["coordinates"]]
            if 2 <= len(path) <= 3500 and 30 <= stats["duration"] <= 21600:
                routes.append(
                    dict(
                        path=path,
                        meters=round(stats["distance"]),
                        seconds=round(stats["duration"]),
                    )
                )
    require(routes, "No suitable walking route. Try a shorter journey.")
    return dict(routes=rank(routes, w, hazards, now), weather=w, hazards=hazards)
