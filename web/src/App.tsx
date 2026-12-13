import maplibregl, { type GeoJSONSource } from "maplibre-gl";
import { useEffect, useRef, useState } from "react";

import { describeDepth, describeZone, fetchTracks, lookupPoint, utcToday } from "./api";
import { DEMO_BBOX } from "./config";
import { SENSOR_COLORS, mapStyle } from "./style";

const SATELLITES = ["sentinel-1", "sentinel-2"];
const LOADING_TRACKS = "Loading ground tracks…";

interface Lookup {
  lon: number;
  lat: number;
  depth: string;
  zone: string;
}

function reason(result: PromiseSettledResult<unknown>): string {
  return result.status === "rejected"
    ? result.reason instanceof Error
      ? result.reason.message
      : String(result.reason)
    : "";
}

export default function App() {
  const container = useRef<HTMLDivElement>(null);
  const map = useRef<maplibregl.Map | null>(null);
  const [loaded, setLoaded] = useState(false);
  const [lookup, setLookup] = useState<Lookup | null>(null);
  const [day, setDay] = useState(utcToday());
  const [trackStatus, setTrackStatus] = useState(LOADING_TRACKS);

  useEffect(() => {
    if (!container.current) return;
    const instance = new maplibregl.Map({
      container: container.current,
      style: mapStyle(),
      bounds: DEMO_BBOX,
      fitBoundsOptions: { padding: 40 },
      attributionControl: { compact: false },
    });
    map.current = instance;
    instance.addControl(new maplibregl.NavigationControl(), "top-right");
    instance.addControl(new maplibregl.ScaleControl({ unit: "nautical" }), "bottom-left");
    instance.on("load", () => setLoaded(true));
    instance.on("click", async (event) => {
      const { lng: lon, lat } = event.lngLat.wrap();
      setLookup({ lon, lat, depth: "…", zone: "…" });
      const { depth, zone } = await lookupPoint(lon, lat);
      setLookup({
        lon,
        lat,
        depth: depth.status === "fulfilled" ? describeDepth(depth.value) : reason(depth),
        zone: zone.status === "fulfilled" ? describeZone(zone.value) : reason(zone),
      });
    });
    return () => {
      map.current = null;
      instance.remove();
    };
  }, []);

  useEffect(() => {
    if (!loaded) return;
    let cancelled = false;
    fetchTracks(day, SATELLITES)
      .then((tracks) => {
        if (cancelled) return;
        map.current?.getSource<GeoJSONSource>("tracks")?.setData(tracks);
        setTrackStatus(`${tracks.features.length} satellites, 24 h from ${day} 00:00 UTC`);
      })
      .catch((error: unknown) => {
        if (!cancelled) setTrackStatus(error instanceof Error ? error.message : String(error));
      });
    return () => {
      cancelled = true;
    };
  }, [day, loaded]);

  return (
    <div className="app">
      <header className="panel">
        <h1>Marsad</h1>
        <p>Which satellite sees which sea area, and when.</p>
        {lookup ? (
          <dl aria-live="polite">
            <dt>Point</dt>
            <dd>
              {lookup.lat.toFixed(4)}° N, {lookup.lon.toFixed(4)}° E
            </dd>
            <dt>Depth</dt>
            <dd>{lookup.depth}</dd>
            <dt>Zone</dt>
            <dd>{lookup.zone}</dd>
          </dl>
        ) : (
          <p className="hint">Click the sea for its depth and maritime zone.</p>
        )}
        <label className="day">
          Ground tracks for{" "}
          <input
            type="date"
            value={day}
            required
            onChange={(event) => {
              if (!event.target.value) return;
              setTrackStatus(LOADING_TRACKS);
              setDay(event.target.value);
            }}
          />{" "}
          (UTC)
        </label>
        <ul className="legend">
          <li>
            <span style={{ background: SENSOR_COLORS.s1 }} /> Sentinel-1 (radar)
          </li>
          <li>
            <span style={{ background: SENSOR_COLORS.s2 }} /> Sentinel-2 (optical)
          </li>
        </ul>
        <p className="hint" aria-live="polite">
          {trackStatus}
        </p>
        <p className="warning">Not for navigation. Boundaries have no legal value.</p>
      </header>
      <div ref={container} className="map" role="region" aria-label="Map" />
    </div>
  );
}
