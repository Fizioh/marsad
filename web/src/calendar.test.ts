import { describe, expect, it } from "vitest";

import type { Pass } from "./api";
import { passCalendar } from "./calendar";

const PASS: Pass = {
  satellite: "SENTINEL-2B",
  norad_id: 42063,
  sensor: "s2-msi",
  start: "2026-12-14T06:52:10.123Z",
  end: "2026-12-14T06:53:00Z",
  max_elevation_deg: 71.6,
  orbit_direction: "descending",
  footprint: null,
  overlaps_window_edge: false,
};
const NOW = new Date("2026-12-13T12:00:00Z");

describe("passCalendar", () => {
  it("writes one event per pass, in UTC", () => {
    const later = { ...PASS, start: "2026-12-15T06:30:00Z", end: "2026-12-15T06:31:00Z" };
    const text = passCalendar([PASS, later], "the Gulf of Oman", NOW);
    expect(text.match(/BEGIN:VEVENT/g)).toHaveLength(2);
    expect(text).toContain("DTSTAMP:20261213T120000Z\r\n");
    expect(text).toContain("DTSTART:20261214T065210Z\r\nDTEND:20261214T065300Z\r\n");
    expect(text).toContain("SUMMARY:SENTINEL-2B over the Gulf of Oman\r\n");
    expect(new Set(text.match(/UID:.*/g)).size).toBe(2);
  });

  it("escapes text and folds long lines, as calendar applications require", () => {
    const text = passCalendar([PASS], "Sharjah, Oman; Hormuz", NOW);
    expect(text).toContain("over Sharjah\\, Oman\\; Hormuz");
    const lines = text.split("\r\n");
    expect(lines.every((line) => line.length <= 75 && !line.includes("\n"))).toBe(true);
    const unfolded = text.replace(/\r\n /g, "");
    expect(unfolded).toContain(
      "DESCRIPTION:Predicted pass\\, descending\\, max elevation 72 degrees.\\nThe satellite " +
        "could take an image\\; it may not. Not for navigation.\r\n",
    );
  });

  it("keeps the id of a pass when a newer prediction moves it by seconds", () => {
    const uid = (pass: Pass) => /UID:.*/.exec(passCalendar([pass], "x", NOW))?.[0];
    expect(uid({ ...PASS, start: "2026-12-14T06:52:14Z" })).toBe(uid(PASS));
  });
});
