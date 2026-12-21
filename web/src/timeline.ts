/** Time logic of the timeline: where a pass sits, and which passes are near a moment. */
import type { Pass } from "./api";

export const HOUR = 3_600_000;
/** Passes this close to the timeline's cursor are drawn on the map. */
export const NEAR_HOURS = 2;

/** Start of the UTC day ``day`` (YYYY-MM-DD), in milliseconds. */
export function dayStart(day: string): number {
  return Date.parse(`${day}T00:00:00Z`);
}

/** Position of ``time`` (ms) in the ``days`` days from ``start`` (ms), 0 to 100, clamped. */
export function percent(time: number, start: number, days: number): number {
  const span = days * 24 * HOUR;
  return Math.min(100, Math.max(0, ((time - start) / span) * 100));
}

/** Middle of a pass, in milliseconds. */
export function passMiddle(pass: Pass): number {
  return (Date.parse(pass.start) + Date.parse(pass.end)) / 2;
}

/** Whether a pass is under way within ``hours`` of ``time`` (ms). */
export function isNear(pass: Pass, time: number, hours = NEAR_HOURS): boolean {
  return (
    Date.parse(pass.start) - hours * HOUR <= time && time <= Date.parse(pass.end) + hours * HOUR
  );
}

/** One row of the timeline: a satellite and the indexes of its passes in the list. */
export interface Lane {
  satellite: string;
  sensor: string;
  passes: number[];
}

/** Passes grouped by satellite, radar first, then by name. */
export function lanes(passes: Pass[]): Lane[] {
  const bySatellite = new Map<string, Lane>();
  passes.forEach((pass, index) => {
    const lane = bySatellite.get(pass.satellite) ?? {
      satellite: pass.satellite,
      sensor: pass.sensor,
      passes: [],
    };
    lane.passes.push(index);
    bySatellite.set(pass.satellite, lane);
  });
  return [...bySatellite.values()].sort(
    (a, b) => a.sensor.localeCompare(b.sensor) || a.satellite.localeCompare(b.satellite),
  );
}

/** "Mon 14 Dec 06:00 UTC". */
export function formatMoment(time: number): string {
  const date = new Date(time);
  const day = date.toLocaleDateString("en-GB", {
    weekday: "short",
    day: "numeric",
    month: "short",
    timeZone: "UTC",
  });
  return `${day} ${date.toISOString().slice(11, 16)} UTC`;
}
