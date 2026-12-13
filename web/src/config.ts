/** Settings of the map, shared by the components and the tests. */

/** Demonstration area of Marsad: Strait of Hormuz and Gulf of Oman (west, south, east, north). */
export const DEMO_BBOX: [number, number, number, number] = [54, 22, 60, "27"];

/** Base URL of the Marsad HTTP API, from VITE_MARSAD_API_URL. */
export const API_URL: string = (
  import.meta.env.VITE_MARSAD_API_URL ?? "http://127.0.0.1:8080"
).replace(/\/+$/, "");

/**
 * GEBCO web map service: the latest GEBCO grid as shaded relief. The map reads the
 * publisher's own service instead of tiles made by Marsad.
 */
export const GEBCO_WMS = "https://wms.gebco.net/mapserv";
export const GEBCO_LAYER = "GEBCO_LATEST";

/**
 * Marine Regions web map service (VLIZ). Boundaries are drawn from the publisher's service,
 * as VLIZ asks that its files are not offered for download elsewhere.
 */
export const MARINE_REGIONS_WMS = "https://geo.vliz.be/geoserver/MarineRegions/wms";
export const MARINE_REGIONS_LAYERS = ["MarineRegions:eez_boundaries", "MarineRegions:eez_12nm"];

export const ATTRIBUTION = {
  gebco:
    '<a href="https://www.gebco.net/">GEBCO Compilation Group (2026) GEBCO_2026 Grid</a>',
  marineRegions:
    '<a href="https://www.marineregions.org/">Flanders Marine Institute (2024). Maritime Boundaries Geodatabase, version 12</a>',
};
