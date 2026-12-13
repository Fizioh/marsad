import maplibregl from "maplibre-gl";
import { useEffect, useRef, useState } from "react";

import { describeDepth, describeZone, lookupPoint } from "./api";
import { DEMO_BBOX } from "./config";
import { mapStyle } from "./style";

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
  const [lookup, setLookup] = useState<Lookup | null>(null);

  useEffect(() => {
    if (!container.current) return;
    const map = new maplibregl.Map({
      container: container.current,
      style: mapStyle(),
      bounds: DEMO_BBOX,
      fitBoundsOptions: { padding: 40 },
      attributionControl: { compact: false },
    });
    map.addControl(new maplibregl.NavigationControl(), "top-right");
    map.addControl(new maplibregl.ScaleControl({ unit: "nautical" }), "bottom-left");
    map.on("click", async (event) => {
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
    return () => map.remove();
  }, []);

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
        <p className="warning">Not for navigation. Boundaries have no legal value.</p>
      </header>
      <div ref={container} className="map" role="region" aria-label="Map" />
    </div>
  );
}
