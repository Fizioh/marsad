/**
 * What the map shows, as a link anyone can open and as the MCP call an agent can make to get
 * the same answer. Kept apart from the components so it is tested without a browser.
 */
import { CHECK_DAYS, IMAGE_DAYS, IMAGE_LIMIT, utcToday } from "./api";
import { DEMO_BBOX } from "./config";
import { bboxPolygon } from "./style";

export const FAMILY_IDS = ["sentinel-1", "sentinel-2", "landsat", "nisar", "viirs"] as const;
export const LISTS = ["passes", "images", "checks"] as const;
export type List = (typeof LISTS)[number];

/** Days of passes listed from the chosen day. */
export const PASS_DAYS = 3;

const HOUR_MS = 3_600_000;

/** The state of the map that a link carries. */
export interface ViewState {
  /** First UTC day shown, YYYY-MM-DD. */
  day: string;
  /** Satellite families shown, in FAMILY_IDS order. */
  satellites: string[];
  /** List shown beside the map. */
  list: List;
}

export function defaultView(now = new Date()): ViewState {
  return { day: utcToday(now), satellites: [...FAMILY_IDS], list: "passes" };
}

const DAY = /^\d{4}-\d{2}-\d{2}$/;

function isDay(value: string): boolean {
  if (!DAY.test(value)) return false;
  const date = new Date(`${value}T00:00:00Z`);
  return !Number.isNaN(date.getTime()) && date.toISOString().startsWith(value);
}

/**
 * The view a query string asks for. Parameters that are missing or not understood keep the
 * default, so an old or hand-edited link still opens.
 */
export function parseView(search: string, fallback: ViewState = defaultView()): ViewState {
  const params = new URLSearchParams(search);
  const day = params.get("day");
  const list = params.get("list");
  const sat = params.get("sat");
  let satellites = fallback.satellites;
  if (sat !== null) {
    const asked = new Set(sat.split(",").map((s) => s.trim()));
    // "sat=" (empty) is a real choice: no satellite.
    satellites = FAMILY_IDS.filter((id) => asked.has(id));
    if (sat !== "" && satellites.length === 0) satellites = fallback.satellites;
  }
  return {
    day: day !== null && isDay(day) ? day : fallback.day,
    satellites,
    list: LISTS.includes(list as List) ? (list as List) : fallback.list,
  };
}

/** The query string of a view, in a fixed order so equal views give equal links. */
export function viewSearch(view: ViewState): string {
  const params = new URLSearchParams();
  params.set("day", view.day);
  params.set("sat", FAMILY_IDS.filter((id) => view.satellites.includes(id)).join(","));
  params.set("list", view.list);
  return `?${params.toString().replace(/%2C/g, ",")}`;
}

/** The full link of a view, on the page at ``location`` (origin and path kept). */
export function viewLink(view: ViewState, location: { origin: string; pathname: string }): string {
  return `${location.origin}${location.pathname}${viewSearch(view)}`;
}

/** A call to one of the Marsad MCP server's tools. */
export interface McpCall {
  tool: "next_passes" | "available_images" | "past_passes";
  arguments: Record<string, unknown>;
}

/**
 * The MCP call that answers what the view shows: the passes listed, the catalogue images, or
 * the past passes with their images. The last one ends at the last full hour, so that the
 * call does not change each time it is shown.
 */
export function mcpCall(view: ViewState, now = new Date()): McpCall | null {
  if (view.satellites.length === 0) return null;
  const zone = bboxPolygon(DEMO_BBOX).geometry;
  if (view.list === "passes") {
    return {
      tool: "next_passes",
      arguments: {
        zone,
        satellites: view.satellites,
        start: `${view.day}T00:00:00Z`,
        horizon_days: PASS_DAYS,
      },
    };
  }
  if (view.list === "images") {
    const end = new Date(`${view.day}T00:00:00Z`);
    end.setUTCDate(end.getUTCDate() + 1);
    const start = new Date(end);
    start.setUTCDate(start.getUTCDate() - IMAGE_DAYS);
    return {
      tool: "available_images",
      arguments: {
        zone,
        start: start.toISOString().replace(".000Z", "Z"),
        end: end.toISOString().replace(".000Z", "Z"),
        collections: view.satellites,
        limit: IMAGE_LIMIT,
      },
    };
  }
  const end = new Date(Math.floor(now.getTime() / HOUR_MS) * HOUR_MS);
  const start = new Date(end.getTime() - CHECK_DAYS * 24 * HOUR_MS);
  return {
    tool: "past_passes",
    arguments: {
      zone,
      satellites: view.satellites,
      start: start.toISOString().replace(".000Z", "Z"),
      end: end.toISOString().replace(".000Z", "Z"),
    },
  };
}
