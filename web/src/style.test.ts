import { describe, expect, it } from "vitest";

import { DEMO_BBOX } from "./config";
import { bboxPolygon, mapStyle, wmsTileUrl } from "./style";

describe("wmsTileUrl", () => {
  it("asks for 256 px Web Mercator tiles and keeps the bbox placeholder", () => {
    const url = wmsTileUrl("https://example.test/wms", ["a", "b"], true);
    expect(url).toContain("https://example.test/wms?");
    expect(url).toContain("layers=a%2Cb");
    expect(url).toContain("srs=EPSG%3A3857");
    expect(url).toContain("transparent=true");
    expect(url.endsWith("&bbox={bbox-epsg-3857}")).toBe(true);
  });
});

describe("mapStyle", () => {
  const style = mapStyle();

  it("draws the bathymetry under the zones, the tracks and the demonstration area", () => {
    expect(style.layers.map((layer) => layer.id)).toEqual([
      "background",
      "bathymetry",
      "maritime-zones",
      "ground-tracks",
      "demo-area",
    ]);
  });

  it("credits GEBCO and Marine Regions", () => {
    const gebco = style.sources.gebco;
    const zones = style.sources.zones;
    expect(gebco?.type === "raster" && gebco.attribution).toContain("GEBCO");
    expect(zones?.type === "raster" && zones.attribution).toContain("Marine");
  });

  it("outlines the demonstration area", () => {
    const ring = bboxPolygon(DEMO_BBOX).geometry.coordinates[0];
    expect(ring?.[0]).toEqual([54, 22]);
    expect(ring?.[2]).toEqual([60, 27]);
    expect(ring?.[4]).toEqual(ring?.[0]);
  });
});
