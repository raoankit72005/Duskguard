import React, { useEffect, useRef } from "react";
import L from "leaflet";
import "leaflet/dist/leaflet.css";
export default function Map({
  a,
  b,
  paths,
  index,
  hazards,
  trip,
  pick,
  places,
  focus,
}) {
  const refit = useRef(),
    div = useRef(),
    map = useRef(),
    click = useRef();
  click.current = pick;
  useEffect(() => {
    const m = (map.current = L.map(div.current, { zoomControl: false }).setView(
      a || [23.415, 85.44],
      15,
    ));
    L.control.zoom({ position: "bottomright" }).addTo(m);
    L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
      maxZoom: 19,
      attribution:
        '© <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>',
    }).addTo(m);
    m.on("click", (e) => click.current([e.latlng.lat, e.latlng.lng]));
    const observer = new ResizeObserver(() => {
      m.invalidateSize();
      refit.current?.();
    });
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
    function pin(point, text, color, label) {
      if (!point) return;
      const marker = L.marker(point, {
        icon: L.divIcon({
          className: "pin",
          html: '<span style="background:' + color + '">' + text + "</span>",
          iconSize: [32, 32],
        }),
      }).addTo(group);
      if (label) {
        const el = document.createElement("span");
        el.textContent = label;
        marker.bindTooltip(el);
      }
    }
    const routes = paths.length ? paths : trip ? [trip.route] : [];
    const active = paths.length ? index : 0;
    routes.forEach((r, i) => {
      if (i !== active)
        L.polyline(r.path, {
          color: "#69668c",
          dashArray: "6 8",
          weight: 5,
        }).addTo(group);
    });
    if (routes[active]) {
      L.polyline(routes[active].path, {
        weight: 10,
        color: "white",
        opacity: 0.9,
      }).addTo(group);
      L.polyline(routes[active].path, { weight: 6, color: "#5145df" }).addTo(
        group,
      );
    }
    if (trip)
      L.polyline(trip.trail, { color: "#008679", weight: 5 }).addTo(group);
    pin(route?.[0] || a, "A", "#182346");
    pin(route?.at(-1) || b, "B", "#5145df");
    hazards.forEach((h) => pin(h.point, "!", "#b94813", h.kind));
    places.forEach((p, i) => pin(p.point, i + 1, "#00796b", p.name));
    if (trip?.fix)
      L.circleMarker(trip.last, {
        color: "white",
        fillColor: "#008679",
        radius: 10,
        fillOpacity: 1,
        weight: 3,
      }).addTo(group);
    return () => group.remove();
  }, [a, b, paths, index, hazards, trip, places]);
  const bounds = JSON.stringify(route || [a, b]);
  useEffect(() => {
    const m = map.current;
    refit.current = () => {
      if (route || (a && b))
        m.fitBounds(route || [a, b], {
          paddingTopLeft: [45, 68],
          paddingBottomRight: [46, 50],
          maxZoom: 17,
          animate: false,
        });
      else if (a || b) m.setView(a || b, 16);
    };
    refit.current();
  }, [bounds, trip?.id]);
  useEffect(() => {
    if (focus) map.current.setView(focus, 17);
    else refit.current?.();
  }, [focus]);
  return <div ref={div} className="map" aria-label="Journey map" />;
}
