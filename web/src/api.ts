import { API_URL } from "./config";

/** Answer of GET /v1/depth (DepthResult). */
export interface Depth {
  status: "sea" | "land" | "out_of_coverage";
  depth_m: number | null;
  elevation_m: number | null;
  source: string | null;
}

/** Answer of GET /v1/zone (ZoneResult). */
export interface Zone {
  zone_type: "territorial_sea" | "eez" | "land" | "high_seas" | "out_of_coverage";
  name: string | null;
  sovereign: string | null;
}

export class ApiError extends Error {
  constructor(
    readonly status: number,
    message: string,
  ) {
    super(message);
    this.name = "ApiError";
  }
}

type Params = Record<string, number | string | string[]>;

async function get<T>(path: string, params: Params, fetcher = fetch): Promise<T> {
  const query = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    for (const item of Array.isArray(value) ? value : [value]) query.append(key, String(item));
  }
  const response = await fetcher(`${API_URL}${path}?${query.toString()}`);
  if (!response.ok) throw await apiError(response);
  return (await response.json()) as T;
}

/** The API's error message (``{"detail": "..."}``), or the status line. */
async function apiError(response: Response): Promise<ApiError> {
  let message = `${response.status} ${response.statusText}`;
  try {
    const body = (await response.json()) as { detail?: unknown };
    if (typeof body.detail === "string") message = body.detail;
  } catch {
    // keep the status line
  }
  return new ApiError(response.status, message);
}

/** Depth and maritime zone at a point, asked in parallel. */
export async function lookupPoint(lon: number, lat: number, fetcher = fetch) {
  const [depth, zone] = await Promise.allSettled([
    get<Depth>("/v1/depth", { lon, lat }, fetcher),
    get<Zone>("/v1/zone", { lon, lat }, fetcher),
  ]);
  return { depth, zone };
}

/** One line describing a depth answer. */
export function describeDepth(depth: Depth): string {
  switch (depth.status) {
    case "sea":
      return `Depth ${Math.round(depth.depth_m ?? 0)} m`;
    case "land":
      return depth.elevation_m === null ? "Land" : `Land, ${Math.round(depth.elevation_m)} m high`;
    default:
      return "No bathymetry loaded here";
  }
}

/** One line describing a zone answer. */
export function describeZone(zone: Zone): string {
  switch (zone.zone_type) {
    case "territorial_sea":
    case "eez":
      return zone.name ?? zone.zone_type;
    case "land":
      return "Land";
    case "high_seas":
      return "High seas";
    default:
      return "No zone data loaded here";
  }
}

/** Properties of a ground track Feature of GET /v1/tracks. */
export interface TrackProperties {
  satellite: string;
  norad_id: number;
  sensor: string;
  start: string;
  end: string;
}

/** Answer of GET /v1/tracks: one Feature per satellite. */
export type TrackCollection = GeoJSON.FeatureCollection<
  GeoJSON.LineString | GeoJSON.MultiLineString,
  TrackProperties
>;

/** Ground tracks over the UTC day ``day`` (YYYY-MM-DD). */
export function fetchTracks(day: string, satellites: string[], fetcher = fetch) {
  return get<TrackCollection>(
    "/v1/tracks",
    { satellites, start: `${day}T00:00:00Z`, hours: 24 },
    fetcher,
  );
}

/** Today's date in UTC, as YYYY-MM-DD. */
export function utcToday(now = new Date()): string {
  return now.toISOString().slice(0, 10);
}

/** One pass of POST /v1/passes. */
export interface Pass {
  satellite: string;
  norad_id: number;
  sensor: string;
  start: string;
  end: string;
  max_elevation_deg: number;
  orbit_direction: "ascending" | "descending";
  footprint: GeoJSON.Polygon | GeoJSON.MultiPolygon | null;
  overlaps_window_edge: boolean;
}

/** Passes over ``zone`` during ``days`` days from the start of the UTC day ``day``. */
export async function fetchPasses(
  zone: GeoJSON.Polygon,
  day: string,
  satellites: string[],
  days = 3,
  fetcher = fetch,
): Promise<Pass[]> {
  const response = await fetcher(`${API_URL}/v1/passes`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      zone,
      satellites,
      start: `${day}T00:00:00Z`,
      horizon_days: days,
      include_footprint: true,
    }),
  });
  if (!response.ok) throw await apiError(response);
  return (await response.json()) as Pass[];
}

/** One image of POST /v1/images (catalogue metadata). */
export interface Image {
  id: string;
  collection: string;
  satellite: string | null;
  acquired: string;
  orbit_direction: "ascending" | "descending" | null;
  relative_orbit: number | null;
  cloud_cover: number | null;
  footprint: GeoJSON.Polygon | GeoJSON.MultiPolygon | null;
  url: string | null;
}

/** Days of catalogue images listed, ending with the chosen day. */
export const IMAGE_DAYS = 7;

/** Most images listed; the API returns the newest ones. */
export const IMAGE_LIMIT = 100;

/** "12 images in the 7 days up to 2026-12-14", or that older ones are left out. */
export function describeImages(count: number, day: string): string {
  const period = `the ${IMAGE_DAYS} days up to ${day}`;
  if (count < IMAGE_LIMIT) return `${count} ${count === 1 ? "image" : "images"} in ${period}`;
  return `The newest ${count} images of ${period}. Older ones are not listed: choose an earlier day or fewer satellites`;
}

/** Images acquired over ``zone`` in the ``IMAGE_DAYS`` UTC days ending with ``day``. */
export async function fetchImages(
  zone: GeoJSON.Polygon,
  day: string,
  satellites: string[],
  fetcher = fetch,
): Promise<Image[]> {
  const end = new Date(`${day}T00:00:00Z`);
  end.setUTCDate(end.getUTCDate() + 1);
  const start = new Date(end);
  start.setUTCDate(start.getUTCDate() - IMAGE_DAYS);
  const response = await fetcher(`${API_URL}/v1/images`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      zone,
      start: start.toISOString(),
      end: end.toISOString(),
      collections: satellites,
      include_footprint: true,
      limit: IMAGE_LIMIT,
    }),
  });
  if (!response.ok) throw await apiError(response);
  return (await response.json()) as Image[];
}

/** One entry of POST /v1/acquisitions. */
export interface Acquisition {
  pass: Pass;
  status: "image_found" | "no_image" | "not_yet_published";
  image_ids: string[];
}

/** Days checked by the "last month" list. */
export const CHECK_DAYS = 30;

/** Past passes over ``zone`` in the last ``CHECK_DAYS`` days, each with its images. */
export async function fetchAcquisitions(
  zone: GeoJSON.Polygon,
  satellites: string[],
  now = new Date(),
  fetcher = fetch,
): Promise<Acquisition[]> {
  const start = new Date(now.getTime() - CHECK_DAYS * 86_400_000);
  const response = await fetcher(`${API_URL}/v1/acquisitions`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      zone,
      start: start.toISOString(),
      end: now.toISOString(),
      satellites,
    }),
  });
  if (!response.ok) throw await apiError(response);
  return (await response.json()) as Acquisition[];
}
