# Marsad map

A 2D map of the demonstration area (Strait of Hormuz and Gulf of Oman), built with React,
TypeScript, Vite and [MapLibre GL JS](https://maplibre.org/). It shows:

- the GEBCO bathymetry, from the [GEBCO web map service](https://www.gebco.net/data-products/gebco-web-services);
- the maritime boundaries (EEZ and 12 nautical mile limits), from the
  [Marine Regions web map service](https://www.marineregions.org/webservices.php);
- the demonstration area, dashed;
- the Sentinel-1 and Sentinel-2 ground tracks over 24 h of a chosen UTC day, from the API;
- the passes over the demonstration area in the 3 days from that day, listed beside the
  map with their swaths; choosing a pass highlights its swath and zooms to it. Satellite
  check boxes filter both tracks and passes;
- the Sentinel images actually published in the Copernicus Data Space catalogue over the
  demonstration area in the 7 days up to that day, as outlines on the map and as a list;
  choosing an image highlights its footprint and shows its id and catalogue link;
- the passes of the last 30 days, each marked "image found", "no image" or "not published
  yet" after a check against the catalogue (asked only when that list is opened, as it
  takes about 20 seconds);
- on click, the depth and maritime zone at the point, asked to the Marsad
  [HTTP API](../docs/http-api.md).
- a timeline of those passes, one lane per satellite: moving its cursor, or playing it,
  draws on the map only the swaths within 2 hours of that moment; choosing a mark selects
  the pass. "Show all" brings every swath back;
- a shareable view: the day, satellites and list shown are kept in the address
  (`?day=2026-12-14&sat=sentinel-1,sentinel-2&list=passes`), so a link reopens the same
  map. "Share this view" gives that link and the MCP call (`next_passes` or
  `available_images` or `past_passes`) that gets the same answer from the Marsad MCP server.

Both layers are drawn from the publishers' own services, so Marsad serves no copy of
their data (see [DATA_LICENSES.md](../DATA_LICENSES.md)).

## Run it

Needs Node.js 20.19+ or 22.13+, and the HTTP API for the click lookups (`docker compose up -d
--wait` at the repository root starts it on port 8080, with this map's origin allowed).

```bash
cd web
npm ci
cp .env.example .env.local   # optional: VITE_MARSAD_API_URL, default http://127.0.0.1:8080
npm run dev                  # http://127.0.0.1:5173
```

## Checks

```bash
npm run lint        # ESLint (typescript-eslint, React hooks rules)
npm run typecheck   # TypeScript, strict
npm test            # Vitest: map style, API client and components (fake map), no network
npm run test:e2e    # Playwright: the built map in Chromium, API answered by the test
npm run build       # production build in dist/
```

The map style lives in `src/style.ts` and the API client in `src/api.ts`, so both are
tested without a browser. Component tests replace MapLibre with a fake map (jsdom has no
WebGL). The end-to-end test installs Chromium once with `npx playwright install chromium`;
to use a Chromium already on the machine, set `PLAYWRIGHT_CHROMIUM_PATH`.
