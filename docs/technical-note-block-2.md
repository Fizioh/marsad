# Passes, images and a map: technical note on Marsad block 2

Block 1 answered *when can a Sentinel satellite image this sea area?* with an MCP tool
([technical note on block 1](technical-note.md)). Block 2 puts that answer on a map,
checks it against the images actually acquired, and opens the same answers to programs
that do not speak MCP.

## What the map shows

The map in [`web/`](../web/README.md) covers the demonstration area (lon 54° to 60° E,
lat 22° to 27° N). It is a 2D map built with MapLibre GL JS rather than the 3D CesiumJS
globe first planned: a lighter front end that runs without an account or an API key. The background layers come straight from their publishers' web map services:
GEBCO shaded relief and Marine Regions boundaries. Marsad does not serve copies of those
datasets.

On top of them:

- **Ground tracks** of Sentinel-1 and Sentinel-2 for a chosen day, split at the
  antimeridian (`GET /v1/tracks`).
- **Passes** over the area for three days from that day, in a list with their swath
  drawn on the map. Selecting a pass highlights it and zooms to it (`POST /v1/passes`
  with footprints). The list can be saved as a calendar file (`.ics`).
- **Catalogue images** of the 7 days up to the chosen day: their footprints, filtered by
  satellite, with the image id and its link in the Copernicus Data Space catalogue
  (`POST /v1/images`).
- **Last 30 days**: past passes marked "image found", "no image" or "not published yet"
  (`POST /v1/acquisitions`).
- A click on the map gives the **depth** and the **maritime zone** of the point
  (`GET /v1/depth`, `GET /v1/zone`).

The map only reads the HTTP API (`marsad-api`, FastAPI). The API and the MCP server
share the same checked queries (`marsad.queries`), so a limit enforced in one, such as
the zone size or the 16-day horizon, is enforced in the other.

## How passes and images are linked

A predicted pass is an opportunity: the sensor's swath crosses the area. An image in the
catalogue is a fact: the satellite recorded and ESA published. `marsad.acquisitions`
pairs the two:

1. predict the passes of each satellite over the period;
2. search the catalogue once over the area (Sentinel-1 GRD, Sentinel-2 L2A);
3. give each pass the images of the **same satellite** taken during it. For Sentinel-1,
   whose items carry the scene times, that means from 2 minutes before the pass to
   2 minutes after it. For Sentinel-2, the window starts 60 minutes before the pass,
   because its tiles carry the start time of the whole datatake (always less than one
   orbit earlier, so no other pass of the same satellite can match);
4. mark the passes of the last 48 hours "not published yet" instead of "no image".

The first live check showed why step 3 needs two rules. With the Sentinel-1 window
alone, every Sentinel-2 pass came out without an image, although the images existed:
their tiles are dated at the start of the datatake. Widening the Sentinel-2 window fixed
it, and the real Sentinel-2B and Sentinel-2C passes went from 0 % to 100 % with an image.

## What was measured

**Concordance between predicted passes and published images**
([concordance.md](concordance.md)), over the 30 days before 13 December 2026 on the
demonstration area: **71 of 85 predicted passes (84 %) produced at least one image, and
none of the 838 catalogue images falls outside a predicted pass.**

| Satellite | Passes checked | With image | Rate |
| --- | ---: | ---: | ---: |
| Sentinel-1C | 24 | 18 | 75 % |
| Sentinel-1D | 25 | 23 | 92 % |
| Sentinel-2A | 12 | 6 | 50 % |
| Sentinel-2B | 12 | 12 | 100 % |
| Sentinel-2C | 12 | 12 | 100 % |

Of the two directions, the second is the stronger test of the orbit and swath models: a
published image that no predicted pass explains would be a missed or mistimed prediction.
There was none, including for Sentinel-1, which is matched to within 2 minutes. The
passes without an image are not prediction errors as such. Sentinel-1 records along its
observation plan, not over every stretch of sea, and Sentinel-2A produced images on only
half of its passes over the period. The Live data check workflow reruns this measurement
every Monday.

What this does not measure is the **timing** of each pass to the second. That is the
subject of the comparison with the ESA acquisition plans
([validation-protocol.md](validation-protocol.md)),
measured over 14 to 28 December 2026: the median difference is under 8 s, but the 95th
percentile misses its threshold ([report](validation/2026-12-pass-timing.md)).

**Tests.** Unit tests mock every HTTP call. Integration and end-to-end tests run on the
Docker Compose stack (PostGIS, MCP server, API). The map has component tests and a
Playwright test of the built map in Chromium. All of them run on every pull request
(README, "Tests").

## The limits

- **One area, two missions.** The map is set on the demonstration area. Only Sentinel-1
  and Sentinel-2 are predicted and searched.
- **Sentinel-2 to the day, not the minute.** The Sentinel-2 match confirms the pass and
  its day. Its 60-minute window cannot confirm the time to the minute.
- **Elements used backwards.** The concordance check uses the orbital elements of the
  day of the check, propagated back over 30 days. Older periods would need older
  elements.
- **Catalogue limits.** The concordance check makes one catalogue search of at most
  1,000 images, and the API returns at most 200 images per request. The Copernicus Data
  Space terms apply to the catalogue ([DATA_LICENSES.md](../DATA_LICENSES.md)), and
  requests are paced.
- **Projection.** Web Mercator stretches swaths at high latitudes. This is acceptable on
  the demonstration area, less so elsewhere.
- **Open HTTP endpoints.** The API has no authentication, and the MCP server over HTTP only
  checks tokens when told to. The stack is meant for private networks
  ([ADR-0003](adr/0003-keep-the-open-api-private.md)).

## Where to go next

Block 3 is about the AI layer. Its first piece is already in the repository: an
evaluation suite of 100 questions with verified answers, which measures how well an agent
uses these tools ([evals.md](evals.md)).
