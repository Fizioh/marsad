import { describe, expect, it } from "vitest";

import { DEMO_BBOX } from "./config";
import {
  SENSOR_COLORS,
  bboxPolygon,
  collectionSensor,
  footprintFeatures,
  mapStyle,
  sensorClass,
  wmsTileUrl,
} from "./style";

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
      "swaths",
      "image-footprints",
      "selected-swath",
      "selected-swath-outline",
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
  it("keeps passes with a footprint and tags them with the sensor and its number of passes", () => {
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
      { sensor: "viirs", footprint: square },
      { sensor: "viirs", footprint: square },
    ]);
    expect(collection.features).toHaveLength(3);
    expect(collection.features[0]?.properties).toEqual({ sensor: "s1-iw", passes: 1 });
    // Frequent passes are drawn lighter, so that together they do not hide the map.
    expect(collection.features[1]?.properties).toEqual({ sensor: "viirs", passes: 2 });
  });
});

describe("sensor colours", () => {
  it("gives Landsat its own class and sensor", () => {
    expect(sensorClass("landsat-oli")).toBe("landsat");
    expect(sensorClass("landsat-c2l2-sr")).toBe("landsat");
    expect(sensorClass("s1-iw")).toBe("s1");
    expect(sensorClass("sentinel-1-grd")).toBe("s1");
    expect(sensorClass("s2-msi")).toBe("s2");
    expect(collectionSensor("landsat-c2l2-sr")).toBe("landsat-oli");
    expect(collectionSensor("sentinel-1-grd")).toBe("s1-iw");
    expect(collectionSensor("sentinel-2-l2a")).toBe("s2-msi");
    expect(sensorClass("nisar-lsar")).toBe("nisar");
    expect(sensorClass("NISAR_L1_RSLC_PROVISIONAL_V1_1")).toBe("nisar");
    expect(collectionSensor("NISAR_L1_RSLC_PROVISIONAL_V1_1")).toBe("nisar-lsar");
    expect(sensorClass("viirs")).toBe("viirs");
    expect(sensorClass("VJ202DNB_2.1")).toBe("viirs");
    expect(collectionSensor("VJ102DNB_2.1")).toBe("viirs");
  });

  it("colours Landsat tracks in the Landsat colour", () => {
    const style = mapStyle();
    const tracks = style.layers.find((layer) => layer.id === "ground-tracks");
    expect(JSON.stringify(tracks)).toContain(`"landsat-oli","${SENSOR_COLORS.landsat}"`);
  });
});
