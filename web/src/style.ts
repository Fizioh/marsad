import type { ExpressionSpecification, StyleSpecification } from "maplibre-gl";

import {
  ATTRIBUTION,
  DEMO_BBOX,
  GEBCO_LAYER,
  GEBCO_WMS,
  MARINE_REGIONS_LAYERS,
  MARINE_REGIONS_WMS,
} from "./config";

/** Colours of the sensors: radar (Sentinel-1, NISAR), optical (Sentinel-2, Landsat), VIIRS. */
export const SENSOR_COLORS = {
  s1: "#ff6b6b",
  s2: "#4ecdc4",
  landsat: "#ffd166",
  nisar: "#c77dff",
  viirs: "#f4a261",
};

/** MapLibre expression giving the colour of a feature from its `sensor` property. */
const SENSOR_COLOR_EXPRESSION: ExpressionSpecification = [
  "match",
  ["get", "sensor"],
  "s1-iw",
  SENSOR_COLORS.s1,
  "landsat-oli",
  SENSOR_COLORS.landsat,
  "nisar-lsar",
  SENSOR_COLORS.nisar,
  "viirs",
  SENSOR_COLORS.viirs,
  SENSOR_COLORS.s2,
];

/** CSS class of a sensor (pass) or a catalogue collection (image). */
export function sensorClass(
  sensorOrCollection: string,
): "s1" | "s2" | "landsat" | "nisar" | "viirs" {
  if (sensorOrCollection.startsWith("s1") || sensorOrCollection.startsWith("sentinel-1")) {
    return "s1";
  }
  if (sensorOrCollection.startsWith("landsat")) return "landsat";
  if (sensorOrCollection.toLowerCase().startsWith("nisar")) return "nisar";
  if (sensorOrCollection === "viirs" || /^VJ\d02DNB/.test(sensorOrCollection)) return "viirs";
  return "s2";
}

/** An empty GeoJSON source, filled once the API answers. */
export const EMPTY: GeoJSON.FeatureCollection = { type: "FeatureCollection", features: [] };

/** Tile URL template of a WMS GetMap request in Web Mercator, for a MapLibre raster source. */
export function wmsTileUrl(base: string, layers: string[], transparent: boolean): string {
  const params = new URLSearchParams({
    service: "WMS",
    request: "GetMap",
    version: "1.1.1",
    layers: layers.join(","),
    styles: "",
    format: "image/png",
    transparent: String(transparent),
    srs: "EPSG:3857",
    width: "256",
    height: "256",
  });
  // {bbox-epsg-3857} must stay unescaped for MapLibre to fill it in.
  return `${base}?${params.toString()}&bbox={bbox-epsg-3857}`;
}

/** GeoJSON outline of a bounding box. */
export function bboxPolygon([west, south, east, north]: [number, number, number, number]) {
  return {
    type: "Feature" as const,
    properties: {},
    geometry: {
      type: "Polygon" as const,
      coordinates: [
        [
          [west, south],
          [east, south],
          [east, north],
          [west, north],
          [west, south],
        ],
      ],
    },
  };
}

/**
 * Opacity of a swath: at most ``alone``, less when its sensor passes many times. VIIRS sees
 * the whole area at each of its dozen passes in 3 days: added up, they would hide the sea.
 */
function swathOpacity(alone: number): ExpressionSpecification {
  return ["min", alone, ["/", 0.3, ["get", "passes"]]];
}

/** Footprints of passes as a FeatureCollection, with their sensor and how often it passes. */
export function footprintFeatures(
  passes: { sensor: string; footprint: GeoJSON.Polygon | GeoJSON.MultiPolygon | null }[],
): GeoJSON.FeatureCollection {
  const count = new Map<string, number>();
  for (const { sensor } of passes) count.set(sensor, (count.get(sensor) ?? 0) + 1);
  return {
    type: "FeatureCollection",
    features: passes.flatMap((pass) =>
      pass.footprint
        ? [
            {
              type: "Feature" as const,
              geometry: pass.footprint,
              properties: { sensor: pass.sensor, passes: count.get(pass.sensor) ?? 1 },
            },
          ]
        : [],
    ),
  };
}

/** Sensor key of a catalogue collection, for the colours shared with the passes. */
export function collectionSensor(collection: string): string {
  if (collection.startsWith("sentinel-1")) return "s1-iw";
  if (collection.toLowerCase().startsWith("nisar")) return "nisar-lsar";
  if (/^VJ\d02DNB/.test(collection)) return "viirs";
  return collection.startsWith("landsat") ? "landsat-oli" : "s2-msi";
}

/** Map style: GEBCO relief, Marine Regions boundaries, and the demonstration area. */
export function mapStyle(): StyleSpecification {
  return {
    version: 8,
    sources: {
      gebco: {
        type: "raster",
        tiles: [wmsTileUrl(GEBCO_WMS, [GEBCO_LAYER], false)],
        tileSize: 256,
        attribution: ATTRIBUTION.gebco,
      },
      zones: {
        type: "raster",
        tiles: [wmsTileUrl(MARINE_REGIONS_WMS, MARINE_REGIONS_LAYERS, true)],
        tileSize: 256,
        attribution: ATTRIBUTION.marineRegions,
      },
      demo: { type: "geojson", data: bboxPolygon(DEMO_BBOX) },
      tracks: { type: "geojson", data: EMPTY },
      footprints: { type: "geojson", data: EMPTY },
      images: { type: "geojson", data: EMPTY },
      selected: { type: "geojson", data: EMPTY },
    },
    layers: [
      { id: "background", type: "background", paint: { "background-color": "#0b2a4a" } },
      { id: "bathymetry", type: "raster", source: "gebco" },
      { id: "maritime-zones", type: "raster", source: "zones", paint: { "raster-opacity": 0.9 } },
      {
        id: "ground-tracks",
        type: "line",
        source: "tracks",
        paint: {
          "line-color": SENSOR_COLOR_EXPRESSION,
          "line-width": 1.5,
          "line-opacity": 0.85,
        },
      },
      {
        id: "swaths",
        type: "fill",
        source: "footprints",
        paint: { "fill-color": "#ffffff", "fill-opacity": swathOpacity(0.08) },
      },
      {
        id: "image-footprints",
        type: "line",
        source: "images",
        paint: {
          "line-color": SENSOR_COLOR_EXPRESSION,
          "line-width": 1,
          "line-opacity": 0.6,
        },
      },
      {
        id: "selected-swath",
        type: "fill",
        source: "selected",
        paint: {
          "fill-color": SENSOR_COLOR_EXPRESSION,
          "fill-opacity": 0.45,
        },
      },
      {
        id: "selected-swath-outline",
        type: "line",
        source: "selected",
        paint: { "line-color": "#ffffff", "line-width": 1.5 },
      },
      {
        id: "demo-area",
        type: "line",
        source: "demo",
        paint: { "line-color": "#ffd166", "line-width": 2, "line-dasharray": [2, 2] },
      },
    ],
  };
}
