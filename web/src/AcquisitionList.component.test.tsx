// @vitest-environment jsdom
import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";

import AcquisitionList from "./AcquisitionList";
import type { Acquisition, Pass } from "./api";

afterEach(cleanup);

const pass = (start: string): Pass => ({
  satellite: "SENTINEL-1D",
  norad_id: 1,
  sensor: "s1-iw",
  start,
  end: start.replace(":00Z", ":50Z"),
  max_elevation_deg: 60,
  orbit_direction: "ascending",
  footprint: null,
  overlaps_window_edge: false,
});

const entries: Acquisition[] = [
  { pass: pass("2026-12-01T14:06:00Z"), status: "image_found", image_ids: ["A", "B"] },
  { pass: pass("2026-12-05T01:50:00Z"), status: "no_image", image_ids: [] },
  { pass: pass("2026-12-13T02:22:00Z"), status: "not_yet_published", image_ids: [] },
];

describe("AcquisitionList", () => {
  it("marks each past pass, newest first, and counts the passes with an image", () => {
    render(<AcquisitionList acquisitions={entries} />);
    expect(screen.getByText("1 of 2 past passes produced an image.")).toBeInTheDocument();
    const items = screen.getAllByRole("listitem");
    expect(items.map((item) => item.textContent)).toEqual([
      expect.stringContaining("not published yet"),
      expect.stringContaining("no image"),
      expect.stringContaining("image found 2 catalogue items"),
    ]);
  });
});
