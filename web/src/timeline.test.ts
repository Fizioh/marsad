import { describe, expect, it } from "vitest";

import type { Pass } from "./api";
import { HOUR, dayStart, formatMoment, isNear, lanes, passMiddle, percent } from "./timeline";

function pass(satellite: string, sensor: string, start: string, end: string): Pass {
  return { satellite, sensor, start, end } as Pass;
}

const S2 = pass("SENTINEL-2C", "s2-msi", "2026-12-14T06:52:00Z", "2026-12-14T06:54:00Z");
const S1 = pass("SENTINEL-1D", "s1-iw", "2026-12-14T14:31:00Z", "2026-12-14T14:33:00Z");
const S1_LATER = pass("SENTINEL-1D", "s1-iw", "2026-12-16T02:08:00Z", "2026-12-16T02:10:00Z");

describe("timeline", () => {
  const start = dayStart("2026-12-14");

  it("places a moment on the period, clamped", () => {
    expect(percent(start, start, 3)).toBe(0);
    expect(percent(start + 36 * HOUR, start, 3)).toBe(50);
    expect(percent(start - HOUR, start, 3)).toBe(0);
    expect(percent(start + 100 * HOUR, start, 3)).toBe(100);
  });

  it("finds the middle of a pass", () => {
    expect(new Date(passMiddle(S2)).toISOString()).toBe("2026-12-14T06:53:00.000Z");
  });

  it("keeps passes under way within two hours of the cursor", () => {
    expect(isNear(S2, Date.parse("2026-12-14T05:00:00Z"))).toBe(true);
    expect(isNear(S2, Date.parse("2026-12-14T08:54:00Z"))).toBe(true);
    expect(isNear(S2, Date.parse("2026-12-14T09:00:00Z"))).toBe(false);
    expect(isNear(S2, Date.parse("2026-12-14T09:00:00Z"), 3)).toBe(true);
  });

  it("groups passes by satellite, radar first", () => {
    expect(lanes([S2, S1, S1_LATER])).toEqual([
      { satellite: "SENTINEL-1D", sensor: "s1-iw", passes: [1, 2] },
      { satellite: "SENTINEL-2C", sensor: "s2-msi", passes: [0] },
    ]);
  });

  it("writes a moment in UTC", () => {
    expect(formatMoment(start + 6 * HOUR)).toBe("Mon 14 Dec 06:00 UTC");
  });
});
