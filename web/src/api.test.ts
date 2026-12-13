import { describe, expect, it } from "vitest";

import { ApiError, describeDepth, describeZone, lookupPoint } from "./api";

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
