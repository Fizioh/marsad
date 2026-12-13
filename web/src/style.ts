import type { StyleSpecification } from "maplibre-gl";

import {
  ATTRIBUTION,
  DEMO_BBOX,
  GEBCO_LAYER,
  GEBCO_WMS,
  MARINE_REGIONS_LAYERS,
  MARINE_REGIONS_WMS,
} from "./config";

/** Line colours of the ground tracks: Sentinel-1 (radar) and Sentinel-2 (optical). */
export const SENSOR_COLORS = { s1: "#ff6b6b", s2: "#4ecdc4" };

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
      tracks: { type: "geojson", data: { type: "FeatureCollection", features: [] } },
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
          "line-color": ["match", ["get", "sensor"], "s1-iw", SENSOR_COLORS.s1, SENSOR_COLORS.s2],
          "line-width": 1.5,
          "line-opacity": 0.85,
        },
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
