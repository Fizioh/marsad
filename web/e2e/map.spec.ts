import { readFile } from "node:fs/promises";

import { expect, test } from "@playwright/test";

// 1x1 transparent PNG, served for every map tile.
const PNG = Buffer.from(
  "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNkYPhfDwAChwGA60e6kgAAAABJRU5ErkJggg==",
  "base64",
);

const footprint = {
  type: "Polygon",
  coordinates: [
    [
      [55, 23],
      [57, 23],
      [57, 25],
      [55, 25],
      [55, 23],
    ],
  ],
};

const passes = [
  {
    satellite: "SENTINEL-1C",
    norad_id: 62261,
    sensor: "s1-iw",
    start: "2026-12-14T01:58:00Z",
    end: "2026-12-14T01:59:00Z",
    max_elevation_deg: 63,
    orbit_direction: "ascending",
    footprint,
    overlaps_window_edge: false,
  },
  {
    satellite: "SENTINEL-2B",
    norad_id: 42063,
    sensor: "s2-msi",
    start: "2026-12-14T06:52:00Z",
    end: "2026-12-14T06:53:00Z",
    max_elevation_deg: 80,
    orbit_direction: "descending",
    footprint,
    overlaps_window_edge: false,
  },
  {
    satellite: "LANDSAT-9",
    norad_id: 49260,
    sensor: "landsat-oli",
    start: "2026-12-14T06:40:00Z",
    end: "2026-12-14T06:41:00Z",
    max_elevation_deg: 87,
    orbit_direction: "descending",
    footprint,
    overlaps_window_edge: false,
  },
];

const tracks = {
  type: "FeatureCollection",
  features: [
    {
      type: "Feature",
      geometry: { type: "LineString", coordinates: [[50, 10], [60, 40]] },
      properties: { satellite: "SENTINEL-2B", norad_id: 42063, sensor: "s2-msi" },
    },
  ],
};

test.beforeEach(async ({ page }) => {
  await page.route(/wms\.gebco\.net|geo\.vliz\.be/, (route) =>
    route.fulfill({ contentType: "image/png", body: PNG }),
  );
  await page.route(/\/v1\/tracks/, (route) => route.fulfill({ json: tracks }));
  await page.route(/\/v1\/passes/, (route) => route.fulfill({ json: passes }));
  await page.route(/\/v1\/images/, (route) =>
    route.fulfill({
      json: [
        {
          id: "S1C_IW_GRDH_20261212",
          collection: "sentinel-1-grd",
          satellite: "SENTINEL-1C",
          acquired: "2026-12-12T01:58:00Z",
          orbit_direction: "ascending",
          relative_orbit: 57,
          cloud_cover: null,
          footprint,
          url: "https://stac.test/items/S1C_IW_GRDH_20261212",
        },
      ],
    }),
  );
  await page.route(/\/v1\/depth/, (route) =>
    route.fulfill({ json: { status: "sea", depth_m: 88, elevation_m: null, source: "GEBCO" } }),
  );
  await page.route(/\/v1\/zone/, (route) =>
    route.fulfill({ json: { zone_type: "eez", name: "Omani EEZ", sovereign: "Oman" } }),
  );
});

test("the map loads with its passes, and a pass can be chosen", async ({ page }) => {
  const errors: string[] = [];
  page.on("pageerror", (error) => errors.push(error.message));

  await page.goto("/");
  await expect(page.getByRole("heading", { name: "Marsad" })).toBeVisible();
  await expect(page.locator(".maplibregl-canvas")).toBeVisible();
  await expect(page.getByText("3 passes in 3 days from")).toBeVisible();
  await expect(page.getByText(/GEBCO Compilation Group/)).toBeVisible();

  const list = page.getByRole("list", { name: "Passes over the demonstration area" });
  await expect(list.getByRole("button", { name: /LANDSAT-9/ })).toHaveClass(/landsat/);
  await expect(page.getByLabel(/Landsat 8 and 9/)).toBeChecked();
  const pass = list.getByRole("button", { name: /SENTINEL-2B/ });
  await pass.click();
  await expect(pass).toHaveAttribute("aria-pressed", "true");

  const timeline = page.getByRole("region", { name: "Timeline" });
  await timeline.getByRole("button", { name: /SENTINEL-2B/ }).click();
  await expect(timeline.getByText(/pass(es)? within 2 h/)).toBeVisible();
  await timeline.getByRole("button", { name: "Show all" }).click();
  await expect(timeline.getByText("All passes")).toBeVisible();

  await page.getByLabel("Catalogue images").check();
  await page.getByRole("button", { name: /SENTINEL-1C/ }).click();
  await expect(page.getByRole("link", { name: "catalogue item" })).toBeVisible();

  await page.locator(".maplibregl-canvas").click({ position: { x: 600, y: 400 } });
  await expect(page.getByText("Depth 88 m")).toBeVisible();
  await expect(page.getByText("Omani EEZ")).toBeVisible();

  expect(errors).toEqual([]);
});

test("the listed passes can be saved as a calendar file", async ({ page }) => {
  await page.goto("/");
  const saved = page.waitForEvent("download");
  await page.getByRole("button", { name: "Add these passes to a calendar" }).click();
  const file = await saved;
  expect(file.suggestedFilename()).toMatch(/^marsad-passes-\d{4}-\d{2}-\d{2}\.ics$/);
  const text = await readFile(await file.path(), "utf8");
  expect(text).toContain("SUMMARY:SENTINEL-2B over the Gulf of Oman");
});

test("on a phone, the map, its timeline and its panel do not overlap", async ({ page }) => {
  await page.setViewportSize({ width: 412, height: 839 });
  await page.goto("/?day=2026-12-14");
  const list = page.getByRole("list", { name: "Passes over the demonstration area" });
  await list.getByRole("button", { name: /SENTINEL-2B/ }).click();

  const boxOf = async (selector: string) => (await page.locator(selector).boundingBox())!;
  const [map, timeline, panel] = [await boxOf(".map"), await boxOf(".timeline"), await boxOf(".panel")];
  expect(map.height).toBeGreaterThan(290);
  expect(map.y + map.height).toBeLessThanOrEqual(timeline.y + 1);
  expect(timeline.y + timeline.height).toBeLessThanOrEqual(panel.y + 1);
  expect(panel.height).toBeGreaterThan(290);

  // The answer to a tap on the sea shows, even from the bottom of the list.
  await page.mouse.click(map.x + map.width / 2, map.y + map.height / 2);
  await expect(page.getByText("Depth 88 m")).toBeInViewport();
});

test("on a wide screen, the panel, the timeline and the scale do not cover each other", async ({
  page,
}) => {
  await page.setViewportSize({ width: 1360, height: 820 });
  await page.goto("/?day=2026-12-14");
  await expect(page.getByRole("button", { name: /SENTINEL-1C/ }).first()).toBeVisible();
  const box = async (selector: string) => {
    const found = await page.locator(selector).boundingBox();
    if (!found) throw new Error(`${selector} is not on the page`);
    return found;
  };
  // As tall as a long list of passes makes it.
  await page.locator(".panel").evaluate((panel) => (panel.style.height = "2000px"));
  const panel = await box(".panel");
  expect(panel.x + panel.width).toBeLessThanOrEqual((await box(".timeline")).x);
  expect(panel.y + panel.height).toBeLessThanOrEqual((await box(".maplibregl-ctrl-scale")).y);
});
