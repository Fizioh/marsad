import { describe, expect, it } from "vitest";

import { DEMO_BBOX } from "./config";
import { bboxPolygon, footprintFeatures, mapStyle, wmsTileUrl } from "./style";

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
<<<<<<< HEAD
      "swaths",
      "selected-swath",
      "selected-swath-outline",
=======
>>>>>>> origin/main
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

describe("footprintFeatures", () => {
  it("keeps passes with a footprint and tags them with the sensor", () => {
    const square: GeoJSON.Polygon = {
      type: "Polygon",
      coordinates: [
        [
          [55, 23],
          [56, 23],
          [56, 24],
          [55, 23],
        ],
      ],
    };
    const collection = footprintFeatures([
      { sensor: "s1-iw", footprint: square },
      { sensor: "s2-msi", footprint: null },
    ]);
    expect(collection.features).toHaveLength(1);
    expect(collection.features[0]?.properties).toEqual({ sensor: "s1-iw" });
  });
});
