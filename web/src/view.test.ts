import { describe, expect, it } from "vitest";

import { defaultView, mcpCall, parseView, viewLink, viewSearch } from "./view";

const FALLBACK = defaultView(new Date("2026-12-14T09:30:00Z"));

describe("view links", () => {
  it("defaults to today, every family and the passes", () => {
    expect(FALLBACK).toEqual({
      day: "2026-12-14",
      satellites: ["sentinel-1", "sentinel-2", "landsat", "nisar", "viirs"],
      list: "passes",
    });
  });

  it("reads back the view it wrote", () => {
    const view = { day: "2026-12-20", satellites: ["sentinel-2"], list: "images" as const };
    expect(parseView(viewSearch(view), FALLBACK)).toEqual(view);
  });

  it("writes a stable, readable query string", () => {
    expect(
      viewSearch({ day: "2026-12-20", satellites: ["sentinel-2", "sentinel-1"], list: "checks" }),
    ).toBe("?day=2026-12-20&sat=sentinel-1,sentinel-2&list=checks");
  });

  it("keeps the default for what it does not understand", () => {
    expect(parseView("?day=2026-02-30&sat=modis&list=globe", FALLBACK)).toEqual(FALLBACK);
    expect(parseView("?day=tomorrow", FALLBACK).day).toBe("2026-12-14");
  });

  it("reads Landsat, and old links without it", () => {
    expect(parseView("?sat=landsat,sentinel-1", FALLBACK).satellites).toEqual([
      "sentinel-1",
      "landsat",
    ]);
    expect(parseView("?sat=sentinel-1,sentinel-2", FALLBACK).satellites).toEqual([
      "sentinel-1",
      "sentinel-2",
    ]);
  });

  it("keeps an explicit choice of no satellite", () => {
    expect(parseView("?sat=", FALLBACK).satellites).toEqual([]);
  });

  it("builds the full link on the current page", () => {
    expect(
      viewLink(FALLBACK, { origin: "https://example.org", pathname: "/marsad/" }),
    ).toBe(
      "https://example.org/marsad/?day=2026-12-14&sat=sentinel-1,sentinel-2,landsat,nisar,viirs&list=passes",
    );
  });
});

describe("MCP call of a view", () => {
  it("asks next_passes for the passes list", () => {
    const call = mcpCall({ day: "2026-12-14", satellites: ["sentinel-1"], list: "passes" });
    expect(call?.tool).toBe("next_passes");
    expect(call?.arguments).toMatchObject({
      satellites: ["sentinel-1"],
      start: "2026-12-14T00:00:00Z",
      horizon_days: 3,
      zone: { type: "Polygon" },
    });
  });

  it("asks available_images for the 7 days up to the chosen day", () => {
    const call = mcpCall({ day: "2026-12-14", satellites: ["sentinel-2"], list: "images" });
    expect(call).toMatchObject({
      tool: "available_images",
      arguments: {
        start: "2026-12-08T00:00:00Z",
        end: "2026-12-15T00:00:00Z",
        collections: ["sentinel-2"],
      },
    });
  });

  it("asks past_passes for the 30 days up to the last full hour", () => {
    const now = new Date("2026-12-24T17:41:12.345Z");
    expect(mcpCall({ ...FALLBACK, satellites: ["sentinel-1"], list: "checks" }, now)).toMatchObject({
      tool: "past_passes",
      arguments: {
        satellites: ["sentinel-1"],
        start: "2026-11-24T17:00:00Z",
        end: "2026-12-24T17:00:00Z",
      },
    });
  });

  it("has no call without a satellite", () => {
    expect(mcpCall({ ...FALLBACK, satellites: [] })).toBeNull();
  });
});
