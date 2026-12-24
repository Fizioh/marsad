import { describe, expect, it } from "vitest";

import {
  ApiError,
  describeDepth,
  describeZone,
  describeImages,
  fetchImages,
  fetchPasses,
  fetchTracks,
  lookupPoint,
  utcToday,
} from "./api";

function fakeFetch(responses: Record<string, Response>) {
  const seen: string[] = [];
  const fetcher = (async (input: RequestInfo | URL) => {
    const url = String(input);
    seen.push(url);
    const path = new URL(url).pathname;
    const response = responses[path];
    if (!response) throw new Error(`unexpected ${url}`);
    return response;
  }) as typeof fetch;
  return { fetcher, seen };
}

const json = (body: unknown, status = 200) =>
  new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });

describe("lookupPoint", () => {
  it("asks for depth and zone at the point", async () => {
    const { fetcher, seen } = fakeFetch({
      "/v1/depth": json({ status: "sea", depth_m: 88.2, elevation_m: null, source: "GEBCO" }),
      "/v1/zone": json({ zone_type: "eez", name: "Omani EEZ", sovereign: "Oman" }),
    });
    const { depth, zone } = await lookupPoint(56.5, 25.5, fetcher);
    expect(seen.every((url) => url.includes("lon=56.5&lat=25.5"))).toBe(true);
    expect(depth.status === "fulfilled" && describeDepth(depth.value)).toBe("Depth 88 m");
    expect(zone.status === "fulfilled" && describeZone(zone.value)).toBe("Omani EEZ");
  });

  it("reports the API's error message", async () => {
    const { fetcher } = fakeFetch({
      "/v1/depth": json({ detail: "no bathymetry is loaded; run marsad-load-bathymetry" }, 503),
      "/v1/zone": json({ zone_type: "high_seas", name: null, sovereign: null }),
    });
    const { depth, zone } = await lookupPoint(56.5, 25.5, fetcher);
    expect(depth.status).toBe("rejected");
    if (depth.status === "rejected") {
      expect(depth.reason).toBeInstanceOf(ApiError);
      expect((depth.reason as ApiError).status).toBe(503);
      expect((depth.reason as Error).message).toContain("marsad-load-bathymetry");
    }
    expect(zone.status === "fulfilled" && describeZone(zone.value)).toBe("High seas");
  });
});

describe("describeDepth", () => {
  it("describes land and missing data", () => {
    expect(describeDepth({ status: "land", depth_m: null, elevation_m: 12.4, source: null })).toBe(
      "Land, 12 m high",
    );
    expect(
      describeDepth({ status: "out_of_coverage", depth_m: null, elevation_m: null, source: null }),
    ).toBe("No bathymetry loaded here");
  });
});

describe("fetchTracks", () => {
  it("asks for 24 h of tracks from the start of the UTC day, one parameter per satellite", async () => {
    const { fetcher, seen } = fakeFetch({
      "/v1/tracks": json({ type: "FeatureCollection", features: [] }),
    });
    await fetchTracks("2026-12-14", ["sentinel-1", "sentinel-2"], fetcher);
    const url = new URL(seen[0] ?? "");
    expect(url.searchParams.getAll("satellites")).toEqual(["sentinel-1", "sentinel-2"]);
    expect(url.searchParams.get("start")).toBe("2026-12-14T00:00:00Z");
    expect(url.searchParams.get("hours")).toBe("24");
  });

  it("formats today in UTC", () => {
    expect(utcToday(new Date("2026-12-13T23:30:00-02:00"))).toBe("2026-12-14");
  });
});

describe("fetchPasses", () => {
  const zone: GeoJSON.Polygon = {
    type: "Polygon",
    coordinates: [
      [
        [54, 22],
        [60, 22],
        [60, 27],
        [54, 22],
      ],
    ],
  };

  it("posts the zone and asks for footprints", async () => {
    let body: Record<string, unknown> = {};
    const fetcher = (async (_input: RequestInfo | URL, init?: RequestInit) => {
      body = JSON.parse(String(init?.body)) as Record<string, unknown>;
      return json([]);
    }) as typeof fetch;
    await fetchPasses(zone, "2026-12-14", ["sentinel-2"], 3, fetcher);
    expect(body).toEqual({
      zone,
      satellites: ["sentinel-2"],
      start: "2026-12-14T00:00:00Z",
      horizon_days: 3,
      include_footprint: true,
    });
  });

  it("reports the API's error message", async () => {
    const fetcher = (async () => json({ detail: "unknown satellite 'x'" }, 422)) as typeof fetch;
    await expect(fetchPasses(zone, "2026-12-14", ["x"], 3, fetcher)).rejects.toThrow(
      "unknown satellite",
    );
  });
});

describe("describeImages", () => {
  it("counts the images", () => {
    expect(describeImages(0, "2026-12-14")).toBe("0 images in the 7 days up to 2026-12-14");
    expect(describeImages(1, "2026-12-14")).toBe("1 image in the 7 days up to 2026-12-14");
  });

  it("says when older images are left out", () => {
    expect(describeImages(100, "2026-12-14")).toMatch(
      /^The newest 100 images of the 7 days up to 2026-12-14\. Older ones are not listed/,
    );
  });
});

describe("fetchImages", () => {
  it("asks for the 7 days up to the end of the chosen day, with footprints", async () => {
    let body: Record<string, unknown> = {};
    const fetcher = (async (_input: RequestInfo | URL, init?: RequestInit) => {
      body = JSON.parse(String(init?.body)) as Record<string, unknown>;
      return json([]);
    }) as typeof fetch;
    const zone: GeoJSON.Polygon = { type: "Polygon", coordinates: [] };
    await fetchImages(zone, "2026-12-14", ["sentinel-1"], fetcher);
    expect(body).toMatchObject({
      start: "2026-12-08T00:00:00.000Z",
      end: "2026-12-15T00:00:00.000Z",
      collections: ["sentinel-1"],
      include_footprint: true,
    });
  });
});
