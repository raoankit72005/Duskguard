import React, { useEffect, useRef } from "react";
import L from "leaflet";
import "leaflet/dist/leaflet.css";
export default function Map({ a, b, paths, index, hazards, trip, pick }) {
  const div = useRef(),
    map = useRef(),
    click = useRef();
  click.current = pick;
  useEffect(() => {
    const m = (map.current = L.map(div.current, { zoomControl: false }).setView(
      a || [23.414, 85.44],
      15,
    ));
    L.control.zoom({ position: "bottomright" }).addTo(m);
    L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
      maxZoom: 19,
      attribution:
        '© <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>',
    }).addTo(m);
    m.on("click", (e) => click.current([e.latlng.lat, e.latlng.lng]));
    const observer = new ResizeObserver(() => m.invalidateSize());
    observer.observe(div.current);
    return () => {
      observer.disconnect();
      m.remove();
    };
  }, []);
  const route = trip?.route.path;
  useEffect(() => {
    const m = map.current,
      group = L.layerGroup().addTo(m);
    const pin = (point, text, color) =>
      point &&
      L.marker(point, {
        icon: L.divIcon({
          className: "pin",
          html: '<span style="background:' + color + '">' + text + "</span>",
          iconSize: [32, 32],
        }),
      }).addTo(group);
    const routes = trip ? [trip.route] : paths;
    const active = trip ? 0 : index;
    routes.forEach((r, i) => {
      if (i !== active)
        L.polyline(r.path, {
          color: "#64748b",
          dashArray: "6 8",
          weight: 5,
        }).addTo(group);
    });
    if (routes[active])
      L.polyline(routes[active].path, { weight: 6, color: "#0d8072" }).addTo(
        group,
      );
    if (trip)
      L.polyline(trip.trail, { color: "#6b43e0", weight: 4 }).addTo(group);
    pin(route?.[0] || a, "A", "#152d40");
    pin(route?.at(-1) || b, "B", "#087e6e");
    hazards.forEach((h) =>
      L.circleMarker(h.point, { color: "#c04c10", radius: 9, fillOpacity: 0.8 })
        .bindTooltip(h.kind)
        .addTo(group),
    );
    if (trip?.fix)
      L.circleMarker(trip.last, {
        color: "white",
        fillColor: "#6b43e0",
        radius: 10,
        fillOpacity: 1,
        weight: 3,
      }).addTo(group);
    return () => group.remove();
  }, [a, b, paths, index, hazards, trip]);
  useEffect(() => {
    const m = map.current;
    if (route || (a && b))
      m.fitBounds(route || [a, b], { padding: [48, 48], maxZoom: 17 });
    else if (a) m.setView(a, 16);
  }, [a, b, trip?.id]);
  return <div ref={div} className="map" />;
}
