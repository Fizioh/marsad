import * as maplibregl from "maplibre-gl";
import type { GeoJSONSource, LngLatBoundsLike } from "maplibre-gl";
import { useEffect, useRef, useState } from "react";

import {
  type Acquisition,
  CHECK_DAYS,
  IMAGE_DAYS,
  type Image,
  type Pass,
  describeDepth,
  describeZone,
  fetchAcquisitions,
  fetchImages,
  fetchPasses,
  fetchTracks,
  lookupPoint,
} from "./api";
import { DEMO_BBOX } from "./config";
import { formatPoint } from "./coordinates";
import AcquisitionList from "./AcquisitionList";
import ImageList from "./ImageList";
import PassList from "./PassList";
import SharePanel from "./SharePanel";
import Timeline from "./Timeline";
import {
  EMPTY,
  SENSOR_COLORS,
  bboxPolygon,
  collectionSensor,
  footprintFeatures,
  mapStyle,
} from "./style";
import { isNear } from "./timeline";
import { type List, PASS_DAYS, type ViewState, parseView, viewSearch } from "./view";

/** Satellite families the map can show, with their legend. */
const FAMILIES = [
  { id: "sentinel-1", label: "Sentinel-1 (radar)", color: SENSOR_COLORS.s1 },
  { id: "sentinel-2", label: "Sentinel-2 (optical)", color: SENSOR_COLORS.s2 },
  { id: "landsat", label: "Landsat 8 and 9 (optical)", color: SENSOR_COLORS.landsat },
  { id: "nisar", label: "NISAR (radar)", color: SENSOR_COLORS.nisar },
  { id: "viirs", label: "VIIRS, NOAA-20 and 21 (day and night)", color: SENSOR_COLORS.viirs },
];
const LOADING = "Loading…";

const VIEW_LABELS: Record<List, string> = {
  passes: "Predicted passes",
  images: "Catalogue images",
  checks: `Last ${CHECK_DAYS} days`,
};

/** Images as footprints, coloured like the passes of the same sensor. */
function imageFeatures(images: Image[]) {
  return footprintFeatures(
    images.map((image) => ({
      sensor: collectionSensor(image.collection),
      footprint: image.footprint,
    })),
  );
}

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

/** Below this width the panels are around the map, not over it (see App.css). */
const STACKED = "(width <= 720px)";

/**
 * Padding that keeps what the map is fitted to out from under the panel (left) and the
 * timeline (bottom), plus ``margin`` pixels, less on a small map.
 */
function freePadding(map: HTMLElement, margin: number) {
  const { clientWidth: width, clientHeight: height } = map;
  const around = Math.min(margin, width / 10, height / 10);
  if (window.matchMedia(STACKED).matches) return around;
  return {
    top: around,
    right: around,
    bottom: around + Math.min(280, height * 0.4),
    left: around + Math.min(364, width * 0.5),
  };
}

export default function App() {
  const container = useRef<HTMLDivElement>(null);
  const map = useRef<maplibregl.Map | null>(null);
  const panel = useRef<HTMLElement>(null);
  const [loaded, setLoaded] = useState(false);
  const [lookup, setLookup] = useState<Lookup | null>(null);
  // The view a link asked for; kept in the address bar as it changes, so it can be shared.
  const [initial] = useState(() => parseView(window.location.search));
  const [day, setDay] = useState(initial.day);
  const [satellites, setSatellites] = useState(initial.satellites);
  const [status, setStatus] = useState(LOADING);
  const [passes, setPasses] = useState<Pass[]>([]);
  const [selected, setSelected] = useState<number | null>(null);
  // Moment picked on the timeline; null shows every pass.
  const [time, setTime] = useState<number | null>(null);
  const [view, setView] = useState<List>(initial.list);
  const [sharing, setSharing] = useState(false);
  const [images, setImages] = useState<Image[]>([]);
  const [imageStatus, setImageStatus] = useState(LOADING);
  const [acquisitions, setAcquisitions] = useState<Acquisition[] | null>(null);
  const [checkError, setCheckError] = useState("");

  const shared: ViewState = { day, satellites, list: view };
  const search = viewSearch(shared);
  useEffect(() => {
    if (window.location.search !== search) {
      window.history.replaceState(null, "", `${window.location.pathname}${search}`);
    }
  }, [search]);

  useEffect(() => {
    if (!container.current) return;
    const instance = new maplibregl.Map({
      container: container.current,
      style: mapStyle(),
      bounds: DEMO_BBOX,
      fitBoundsOptions: { padding: freePadding(container.current, 40) },
      // Folded behind a button by MapLibre once the map moves, on narrow screens only.
      attributionControl: {},
    });
    map.current = instance;
    instance.addControl(new maplibregl.NavigationControl(), "top-right");
    instance.addControl(new maplibregl.ScaleControl({ unit: "nautical" }), "bottom-left");
    // Not "load", which waits for every tile: the passes must show even when the services
    // behind the background map are slow or down.
    instance.on("style.load", () => setLoaded(true));
    instance.on("click", async (event) => {
      const { lng: lon, lat } = event.lngLat.wrap();
      setLookup({ lon, lat, depth: "…", zone: "…" });
      // On a phone the panel may be scrolled down its list: show the answer.
      if (window.matchMedia(STACKED).matches) panel.current?.scrollTo({ top: 0 });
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
    // The catalogue is a separate service: its failure leaves the passes shown.
    fetchImages(bboxPolygon(DEMO_BBOX).geometry, day, satellites)
      .then((found) => {
        if (cancelled) return;
        setImages(found);
        setImageStatus(`${found.length} images in the ${IMAGE_DAYS} days up to ${day}`);
      })
      .catch((error: unknown) => {
        if (!cancelled) setImageStatus(message(error));
      });
    Promise.all([
      fetchTracks(day, satellites),
      fetchPasses(bboxPolygon(DEMO_BBOX).geometry, day, satellites, PASS_DAYS),
    ])
      .then(([tracks, found]) => {
        if (cancelled) return;
        source("tracks")?.setData(tracks);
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

  // Past passes and their images: a slow query, made only when that list is shown.
  useEffect(() => {
    if (view !== "checks" || acquisitions !== null || satellites.length === 0) return;
    let cancelled = false;
    fetchAcquisitions(bboxPolygon(DEMO_BBOX).geometry, satellites)
      .then((found) => {
        if (!cancelled) setAcquisitions(found);
      })
      .catch((error: unknown) => {
        if (!cancelled) setCheckError(message(error));
      });
    return () => {
      cancelled = true;
    };
  }, [view, satellites, acquisitions]);

  // Swaths of the passes near the timeline's moment, or of every pass.
  useEffect(() => {
    if (!loaded) return;
    const shown = time === null ? passes : passes.filter((pass) => isNear(pass, time));
    map.current?.getSource<GeoJSONSource>("footprints")?.setData(footprintFeatures(shown));
  }, [loaded, passes, time]);

  // Outlines of the catalogue images, with their list only: a hundred of them hide the passes.
  useEffect(() => {
    if (!loaded) return;
    const shown = view === "images" ? images : [];
    map.current?.getSource<GeoJSONSource>("images")?.setData(imageFeatures(shown));
  }, [loaded, view, images]);

  // Highlight the selected pass or image and zoom to its footprint.
  useEffect(() => {
    const index = selected ?? -1;
    const data =
      view === "passes"
        ? passes[index] && footprintFeatures([passes[index]])
        : images[index] && imageFeatures([images[index]]);
    map.current?.getSource<GeoJSONSource>("selected")?.setData(data ?? EMPTY);
    const geometry = (view === "passes" ? passes[index] : images[index])?.footprint;
    if (geometry && container.current) {
      map.current?.fitBounds(bounds(geometry), { padding: freePadding(container.current, 80) });
    }
  }, [selected, view, passes, images]);

  const reset = () => {
    setStatus(LOADING);
    setImageStatus(LOADING);
    setPasses([]);
    setImages([]);
    setSelected(null);
    setTime(null);
  };

  const toggle = (id: string) => {
    reset();
    setAcquisitions(null);
    setCheckError("");
    setSatellites((current) =>
      current.includes(id) ? current.filter((s) => s !== id) : [...current, id],
    );
  };

  return (
    <div className="app">
      <aside ref={panel} className="panel">
        <h1>Marsad</h1>
        <p>Which satellite sees which sea area, and when.</p>
        {lookup ? (
          <dl aria-live="polite">
            <dt>Point</dt>
            <dd>
              {formatPoint(lookup.lon, lookup.lat)}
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
        <div className="views" role="radiogroup" aria-label="List">
          {(["passes", "images", "checks"] as const).map((name) => (
            <label key={name}>
              <input
                type="radio"
                name="view"
                checked={view === name}
                onChange={() => {
                  setSelected(null);
                  setView(name);
                }}
              />{" "}
              {VIEW_LABELS[name]}
            </label>
          ))}
        </div>
        <p className="hint" aria-live="polite">
          {satellites.length === 0
            ? "Choose at least one satellite."
            : view === "passes"
              ? status
              : view === "images"
                ? imageStatus
                : checkError ||
                  (acquisitions === null
                    ? "Checking past passes against the catalogue…"
                    : `Passes of the last ${CHECK_DAYS} days`)}
        </p>
        {satellites.length > 0 && view === "passes" && status !== LOADING && (
          <PassList passes={passes} selected={selected} onSelect={setSelected} />
        )}
        {satellites.length > 0 && view === "images" && imageStatus !== LOADING && (
          <ImageList images={images} selected={selected} onSelect={setSelected} />
        )}
        {satellites.length > 0 && view === "checks" && acquisitions && (
          <AcquisitionList acquisitions={acquisitions} />
        )}
        <button type="button" aria-expanded={sharing} onClick={() => setSharing((open) => !open)}>
          Share this view
        </button>
        {sharing && <SharePanel view={shared} />}
        <p className="warning">Not for navigation. Boundaries have no legal value.</p>
      </aside>
      <div ref={container} className="map" role="region" aria-label="Map" />
      {satellites.length > 0 && view === "passes" && passes.length > 0 && (
        <Timeline
          passes={passes}
          day={day}
          days={PASS_DAYS}
          time={time}
          onTime={setTime}
          selected={selected}
          onSelect={setSelected}
        />
      )}
    </div>
  );
}
