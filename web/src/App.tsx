import maplibregl, { type GeoJSONSource, type LngLatBoundsLike } from "maplibre-gl";
import { useEffect, useRef, useState } from "react";

import {
  type Pass,
  describeDepth,
  describeZone,
  fetchPasses,
  fetchTracks,
  lookupPoint,
  utcToday,
} from "./api";
import { DEMO_BBOX } from "./config";
import PassList from "./PassList";
import { EMPTY, SENSOR_COLORS, bboxPolygon, footprintFeatures, mapStyle } from "./style";

/** Satellite families the map can show, with their legend. */
const FAMILIES = [
  { id: "sentinel-1", label: "Sentinel-1 (radar)", color: SENSOR_COLORS.s1 },
  { id: "sentinel-2", label: "Sentinel-2 (optical)", color: SENSOR_COLORS.s2 },
];
/** Days of passes listed from the chosen day. */
const PASS_DAYS = 3;
const LOADING = "Loading…";

interface Lookup {
  lon: number;
  lat: number;
  depth: string;
  zone: string;
}

function message(error: unknown): string {
  return error instanceof Error ? error.message : String(error);
}

function reason(result: PromiseSettledResult<unknown>): string {
  return result.status === "rejected" ? message(result.reason) : "";
}

/** Bounding box of a footprint, for fitting the map to it. */
function bounds(geometry: GeoJSON.Polygon | GeoJSON.MultiPolygon): LngLatBoundsLike {
  const rings = geometry.type === "Polygon" ? [geometry.coordinates] : geometry.coordinates;
  const points = rings.flat(2) as number[][];
  const lons = points.map((p) => p[0] ?? 0);
  const lats = points.map((p) => p[1] ?? 0);
  return [Math.min(...lons), Math.min(...lats), Math.max(...lons), Math.max(...lats)];
}

export default function App() {
  const container = useRef<HTMLDivElement>(null);
  const map = useRef<maplibregl.Map | null>(null);
  const [loaded, setLoaded] = useState(false);
  const [lookup, setLookup] = useState<Lookup | null>(null);
  const [day, setDay] = useState(utcToday());
  const [satellites, setSatellites] = useState(FAMILIES.map((f) => f.id));
  const [status, setStatus] = useState(LOADING);
  const [passes, setPasses] = useState<Pass[]>([]);
  const [selected, setSelected] = useState<number | null>(null);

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

  // Tracks and passes of the chosen day and satellites.
  useEffect(() => {
    if (!loaded) return;
    const source = (id: string) => map.current?.getSource<GeoJSONSource>(id);
    if (satellites.length === 0) {
      source("tracks")?.setData(EMPTY);
      source("footprints")?.setData(EMPTY);
      return;
    }
    let cancelled = false;
    Promise.all([
      fetchTracks(day, satellites),
      fetchPasses(bboxPolygon(DEMO_BBOX).geometry, day, satellites, PASS_DAYS),
    ])
      .then(([tracks, found]) => {
        if (cancelled) return;
        source("tracks")?.setData(tracks);
        source("footprints")?.setData(footprintFeatures(found));
        setPasses(found);
        setStatus(`${found.length} passes in ${PASS_DAYS} days from ${day} 00:00 UTC`);
      })
      .catch((error: unknown) => {
        if (!cancelled) setStatus(message(error));
      });
    return () => {
      cancelled = true;
    };
  }, [day, satellites, loaded]);

  // Highlight the selected pass and zoom to its swath.
  useEffect(() => {
    const pass = selected === null ? undefined : passes[selected];
    map.current
      ?.getSource<GeoJSONSource>("selected")
      ?.setData(pass ? footprintFeatures([pass]) : EMPTY);
    if (pass?.footprint) map.current?.fitBounds(bounds(pass.footprint), { padding: 80 });
  }, [selected, passes]);

  const reset = () => {
    setStatus(LOADING);
    setPasses([]);
    setSelected(null);
  };

  const toggle = (id: string) => {
    reset();
    setSatellites((current) =>
      current.includes(id) ? current.filter((s) => s !== id) : [...current, id],
    );
  };

  return (
    <div className="app">
      <aside className="panel">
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
          From{" "}
          <input
            type="date"
            value={day}
            required
            onChange={(event) => {
              if (!event.target.value) return;
              reset();
              setDay(event.target.value);
            }}
          />{" "}
          (UTC)
        </label>
        <fieldset className="legend">
          <legend>Satellites</legend>
          {FAMILIES.map((family) => (
            <label key={family.id}>
              <input
                type="checkbox"
                checked={satellites.includes(family.id)}
                onChange={() => toggle(family.id)}
              />
              <span className="swatch" style={{ background: family.color }} /> {family.label}
            </label>
          ))}
        </fieldset>
        <p className="hint" aria-live="polite">
          {satellites.length === 0 ? "Choose at least one satellite." : status}
        </p>
        {satellites.length > 0 && status !== LOADING && (
          <PassList passes={passes} selected={selected} onSelect={setSelected} />
        )}
        <p className="warning">Not for navigation. Boundaries have no legal value.</p>
      </aside>
      <div ref={container} className="map" role="region" aria-label="Map" />
    </div>
  );
}
