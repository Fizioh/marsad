# Marsad

<!-- mcp-name: io.github.Fizioh/marsad -->

[![CI](https://github.com/Fizioh/marsad/actions/workflows/ci.yml/badge.svg)](https://github.com/Fizioh/marsad/actions/workflows/ci.yml)
[![License: Apache 2.0](https://img.shields.io/badge/license-Apache%202.0-blue.svg)](LICENSE)

**Which satellite sees which sea area, and when.**

Marsad is an open source [MCP](https://modelcontextprotocol.io) server that answers three
questions about the ocean, using only open data:

1. **When will a satellite next see this sea area?** (Sentinel-1, Sentinel-2, Landsat 8/9, NISAR and VIIRS passes over a zone)
2. **How deep is the water here?** (bathymetry at a point)
3. **Whose waters are these?** (exclusive economic zone, territorial sea, or high seas)

It is built for AI agents and the people who use them: analysts, researchers, journalists and
anyone who needs to reason about maritime areas without a commercial data subscription.
Data is stored in PostgreSQL + PostGIS.

> **Status: pre-alpha, checked against real acquisitions.** Over the 30 days to
> 13 December 2026, every one of the 838 Sentinel-1 and Sentinel-2 images published over the
> demonstration area falls within a predicted pass of its satellite, and 71 of 85 predicted
> passes (84 %) produced at least one image ([report and method](docs/concordance.md)). Against
> the ESA acquisition plans of 14 to 28 December, all 31 planned data takes were predicted, with
> a median difference under 8 s, but the 95th percentile (33 s) misses the 30 s target
> ([report](docs/validation/2026-12-pass-timing.md)). The data loaders run weekly against the live
> services in CI. Not for navigation or legal use.

## MCP tools

| Tool | Input | Output |
| --- | --- | --- |
| `next_passes` | a zone (polygon or loaded maritime zone name), satellites, horizon in days | passes sorted by time: satellite, real start and end (also for passes in progress at the window edges), maximum elevation |
| `available_images` | a zone, a period (at most 31 days, default the last 7), collections, maximum cloud cover | Sentinel-1, Sentinel-2, Landsat 8/9, NISAR and VIIRS images actually acquired over the zone, newest first: id, satellite, time, orbit, cloud cover, catalogue link (Copernicus Data Space, USGS LandsatLook and NASA CMR STAC, metadata only) |
| `depth_at` | longitude, latitude (WGS84) | depth, data source and resolution; handles land and out-of-coverage points |
| `maritime_zone_at` | longitude, latitude (WGS84) | the EEZ or territorial sea containing the point, "land" or "high seas" |

## Try it in one command

The pass and image tools need no database: [uv](https://docs.astral.sh/uv/) can fetch and
start the server in one command, from any directory.

```bash
uvx --from git+https://github.com/Fizioh/marsad marsad-mcp
```

Once the first version is on PyPI, `uvx marsad` (or `pipx run marsad`) will do the same.
To add it to Claude Code, or to any client that reads a JSON configuration:

```bash
claude mcp add marsad -- uvx --from git+https://github.com/Fizioh/marsad marsad-mcp
```

```json
{
  "mcpServers": {
    "marsad": {
      "command": "uvx",
      "args": ["--from", "git+https://github.com/Fizioh/marsad", "marsad-mcp"]
    }
  }
}
```

Then ask, for example, *"Which Sentinel satellite passes over the Strait of Hormuz before
Tuesday, and were images published for its passes last week?"*. `next_passes` and
`available_images` answer from CelesTrak and the Copernicus catalogue; orbital elements
are cached in `~/.cache/marsad` (or `$MARSAD_DATA_DIR`). `depth_at` and `maritime_zone_at`
answer "database is unreachable" until you set up PostGIS as described below.

## Use with an MCP client

After the [development setup](#development-setup) and [loading the data](#loading-the-data),
start the server over stdio with `marsad-mcp`. For a desktop client that reads a JSON
configuration (for example `claude_desktop_config.json`), point it at the command in your
virtual environment:

```json
{
  "mcpServers": {
    "marsad": {
      "command": "/path/to/marsad/.venv/bin/marsad-mcp",
      "env": { "MARSAD_READER_PASSWORD": "the value from your .env" }
    }
  }
}
```

For remote clients, `marsad-mcp --transport streamable-http --host 127.0.0.1 --port 8000`
serves MCP over HTTP at `/mcp` (or use the [Docker image](#run-with-docker)).

### Requiring a token (optional)

Over HTTP the server is open by default, which suits a private network. To require OAuth
access tokens, as the [MCP authorization specification](https://modelcontextprotocol.io/specification/latest/basic/authorization)
describes, point it at any authorization server with an RFC 7662 introspection endpoint:

| Variable | Meaning |
| --- | --- |
| `MARSAD_AUTH_INTROSPECTION_URL` | introspection endpoint; setting it turns the checks on |
| `MARSAD_AUTH_ISSUER` | the authorization server, advertised to clients |
| `MARSAD_AUTH_CLIENT_ID`, `MARSAD_AUTH_CLIENT_SECRET` | this server's client at the authorization server (HTTP Basic) |
| `MARSAD_AUTH_RESOURCE` | public URL of this server, e.g. `https://marsad.example/mcp`; tokens must be issued for it (RFC 8707) |
| `MARSAD_AUTH_SCOPES` | scopes every token needs, space separated (default `mcp`) |

Calls without a valid token get `401` with a `WWW-Authenticate` header pointing to
`/.well-known/oauth-protected-resource/mcp`, from which clients find the authorization
server. Answers are cached for up to a minute. stdio is never checked.

### Read-only access and request limits

The server cannot change the database, by construction:

- It connects as a dedicated account, `marsad_reader` (`MARSAD_READER_USER` and
  `MARSAD_READER_PASSWORD` in `.env`), that may only connect and `SELECT` from the `marsad`
  schema, including tables the loaders create later. The loaders keep using the owner
  account (`POSTGRES_USER`). The account is created by
  [`db/create-reader.sh`](db/create-reader.sh) when the database starts on an empty volume;
  to add it to a database created before, run
  `docker compose exec db bash /docker-entrypoint-initdb.d/30_marsad_reader.sh`.
- Its sessions are read-only (`default_transaction_read_only`), and every query is
  cancelled after `MARSAD_STATEMENT_TIMEOUT_MS` milliseconds (default 5000).

Requests are bounded too: coordinates must be WGS84 (longitude -180 to 180, latitude -90 to
90; zone longitudes may go from -360 to 360 so that a zone can cross the antimeridian, see
[docs/passes.md](docs/passes.md)); `next_passes` accepts zones of up to 100 square degrees,
180 degrees of longitude and 10,000 vertices, zone names
of up to 200 characters, up to 10 satellites and horizons of up to 16 days. Invalid input,
and queries that time out, return a tool error that explains what to change.

## HTTP API

The same lookups are served as a read-only JSON API, for the map and for scripts. It needs
the `api` extra (`pip install -e ".[api]"`), then `marsad-api --host 127.0.0.1 --port 8080`
(or the `api` service of [Docker Compose](#run-with-docker)). The OpenAPI description is at
`/openapi.json`, browsable at `/docs`.

The API has no authentication: keep it on a private network, or behind a proxy that adds
authentication and rate limiting ([ADR-0003](docs/adr/0003-keep-the-open-api-private.md)).

| Endpoint | Answer |
| --- | --- |
| `GET /v1/depth?lon=56.5&lat=25.5` | as `depth_at` |
| `GET /v1/zone?lon=56.5&lat=25.5` | as `maritime_zone_at` |
| `POST /v1/passes` with `{"zone": ..., "satellites": [...], "horizon_days": 3, "start": ...}` | as `next_passes`; `"include_footprint": true` adds the covered part of the zone |
| `POST /v1/images` with `{"zone": ..., "start": ..., "end": ..., "collections": [...]}` | as `available_images` |
| `GET /v1/tracks?satellites=sentinel-1&satellites=sentinel-2&start=...&hours=24` | ground tracks as a GeoJSON FeatureCollection, split at the antimeridian (at most 48 h) |
| `POST /v1/acquisitions` with `{"zone": ..., "start": ..., "end": ..., "satellites": [...]}` | past passes (at most 30 days), each with the catalogue images taken during it and a status: `image_found`, `no_image`, or `not_yet_published` within 48 h |
| `GET /health` | `{"status": "ok"}` without touching the database |

It applies the same limits as the MCP tools. Errors are `{"detail": "..."}` with a status
that says where the problem is: 404 for an unknown zone name, 422 for invalid input, 502
when CelesTrak or the catalogue fails, 503 when the database is unreachable or the data is
not loaded, 504 when a query times out. Browsers may call it only from the origins listed
in `MARSAD_CORS_ORIGINS` (comma separated; none by default; the map's development
server, `http://127.0.0.1:5173` and `http://localhost:5173`, in Docker Compose).

## Map

[`web/`](web/README.md) holds a 2D map of the demonstration area (React, TypeScript,
MapLibre GL JS): GEBCO bathymetry and Marine Regions boundaries from their publishers' web
map services, the Sentinel-1 and Sentinel-2 ground tracks of a chosen day, the list of passes over the
demonstration area with their swaths, and the depth
and maritime zone of any clicked point from the HTTP API.
`cd web && npm ci && npm run dev`, then open `http://127.0.0.1:5173`.

## Run with Docker

`docker compose up -d --wait` starts three services: `db` (PostGIS), `mcp`, the MCP server
built from the [Dockerfile](Dockerfile), and `api`, the [HTTP API](#http-api) from the same
image, once the database is healthy. MCP is then served over streamable HTTP at
`http://127.0.0.1:8000/mcp` and the API at `http://127.0.0.1:8080` (set `MARSAD_MCP_PORT`
and `MARSAD_API_PORT` in `.env` to change the ports; both are published on the loopback
interface only).

```bash
cp .env.example .env               # set POSTGRES_PASSWORD and MARSAD_READER_PASSWORD
docker compose up -d --wait        # builds the image on the first run
docker compose logs mcp            # "Uvicorn running on http://0.0.0.0:8000"
docker compose down                # add -v to delete the database and the cache
```

The image is based on `python:3.13-slim`, runs as an unprivileged user (uid 10001) on a
read-only root file system, and contains no secret: the container receives only the
read-only database account, never `POSTGRES_PASSWORD`. Orbital elements are cached in the
`mcp-cache` volume. Load the data from the host as described in
[loading the data](#loading-the-data); the server sees it at once. Rebuild the image after
changing the code with `docker compose up -d --wait --build`. Behind a proxy that
intercepts TLS, give pip its CA bundle as a build secret:
`docker build --secret id=pip_cert,src=/path/to/ca.pem -t marsad-mcp:local .`

To deploy the demonstration on a server (Caddy with HTTPS, published images, deployment by
hand), see [docs/deploy.md](docs/deploy.md).

To back up and restore the database (`db/backup.sh`, `db/restore.sh`, daily timer), see
[docs/backup.md](docs/backup.md).

## Satellite passes (Python)

The pass prediction behind the MCP tool is also a Python function.

```python
from datetime import UTC, datetime

from marsad.passes import next_passes

zone = {  # GeoJSON polygon, WGS84 longitude/latitude
    "type": "Polygon",
    "coordinates": [[[54, 22], [60, 22], [60, 27], [54, 27], [54, 22]]],
}
for p in next_passes(
    zone, ["sentinel-1", "sentinel-2"], horizon_days=3, start=datetime(2026, 12, 13, tzinfo=UTC)
):
    print(p.satellite, p.start, p.end, p.max_elevation_deg, p.orbit_direction)
```

Orbital elements are downloaded from CelesTrak and cached in `data/cache/` when a `data/`
directory exists (a clone of this repository), otherwise in `~/.cache/marsad` (set
`MARSAD_DATA_DIR` to choose); they are refreshed at most every few hours. A family such as
`sentinel-2` leaves out satellites whose mission has ended, from their planned end date or
as soon as the CelesTrak satellite catalogue (SATCAT) reports them nonoperational or
decayed; the status is cached for 24 hours, and the built-in end dates are used alone when
SATCAT cannot be reached. Satellites named explicitly (`S2A`, `40697`) are always included.

A pass already in progress at the start of the search, or still in progress at its end, is
returned with its real start and end and `overlaps_window_edge=True`; see
[docs/passes.md](docs/passes.md). See [docs/satellites.md](docs/satellites.md) for the
supported satellites,
[docs/swath-model.md](docs/swath-model.md) for the swath assumptions and
[docs/performance.md](docs/performance.md) for run times.

### Measuring pass accuracy

`marsad-validate-passes` runs the [validation protocol](docs/validation-protocol.md): it
compares the predicted passes with the acquisition plans published by ESA (KML files) over
the demonstration area and writes `validation/passes-<start>.csv` (one row per pass or data
take) and `validation/passes-<start>.md` (metrics, thresholds, PASS or FAIL, plan files,
element epochs, commit). It downloads nothing: save the plans and the element sets first and
keep them with the results, so anyone can replay the measurement.

```bash
marsad-validate-passes --start 2026-12-14 --days 14 \
    --tle validation/elements-2026-12-14.txt \
    --plans plans/S1C_*.kml plans/S1D_*.kml plans/S2B_*.kml plans/S2C_*.kml
```

The command exits with 1 when a threshold is not met; the results are published either way.

`marsad-check-concordance --days 30` makes a quicker check that needs no plan file: it pairs
the predicted passes of the last 30 days with the images actually published in the
Copernicus catalogue, both ways, and writes a Markdown report. See
[docs/concordance.md](docs/concordance.md) for the method and the latest results.

### Evaluating agents on Marsad

`marsad-eval` asks an agent 100 questions with verified answers (*"which satellite will
be the first to see the Strait of Hormuz between 13 and 16 December 2026?"*), in a
frozen copy of the server, and scores whether it calls the right tools and answers
right. `marsad-eval run --agent oracle` checks the suite without a model;
`--agent anthropic --model claude-opus-5-5` runs a model of the Anthropic API. Questions,
grading and how to add a provider: [docs/evals.md](docs/evals.md).

## What Marsad does not do (yet)

- No pass prediction for satellites other than Sentinel-1, Sentinel-2, Landsat 8, Landsat 9, NISAR, NOAA-20 and NOAA-21.
- No guarantee that an image was actually acquired during a predicted pass: Marsad predicts
  geometry, not acquisition plans. Past passes can be checked against the published images
  (`POST /v1/acquisitions`, [docs/concordance.md](docs/concordance.md)).
- No global coverage at first: the demonstration area is the coast of Sharjah, the Gulf of
  Oman and the approach to the Strait of Hormuz.
- No legal advice: maritime boundaries come from public datasets and can be disputed.
- No write access: the server connects through a read-only database account.

## Roadmap

Work is split into blocks. Each block ends with a review before the next one starts.

**Block 1: MCP server (target v0.1.0)**
- Done: repository structure, CI, PostGIS in Docker Compose; demonstration area and depth
  control points; GEBCO bathymetry and Marine Regions zones in PostGIS; orbit propagation
  from CelesTrak elements, swath model, passes over a polygon; the MCP tools, with input
  validation and request limits; optional OAuth tokens over HTTP.
- Measured: pass timing against ESA acquisition plans, one threshold missed
  ([report](docs/validation/2026-12-pass-timing.md)).
- Still open: the PyPI release
  ([docs/releasing.md](docs/releasing.md)).

**Block 2: map and image catalogue (merged ahead of v0.1.0, which includes it)**
- Done: read-only HTTP API on top of the same functions; 2D MapLibre map with bathymetry,
  zones, ground tracks, swaths and passes (a 2D map replaced the planned CesiumJS globe);
  images over a zone and period from STAC catalogues; past passes matched with published
  images; Landsat 8 and 9, NISAR and VIIRS next to Sentinel-1 and Sentinel-2.

**Block 3: AI layer.** Started with an evaluation suite of 100 questions
([docs/evals.md](docs/evals.md)); the rest of the scope is still to be decided.

## Data sources

| Source | Used for | Status |
| --- | --- | --- |
| [CelesTrak](https://celestrak.org) GP elements | orbits of Sentinel-1, Sentinel-2, Landsat 8/9, NISAR and NOAA-20/21 | used by `next_passes`, cached locally |
| [CelesTrak](https://celestrak.org) SATCAT | operational status of each satellite | used to filter the `sentinel-1`, `sentinel-2`, `landsat`, `nisar` and `viirs` families |
| [GEBCO](https://www.gebco.net) | global bathymetry grid | loaded by `marsad-load-bathymetry` |
| [Marine Regions](https://www.marineregions.org) | EEZs and territorial seas | loaded by `marsad-load-zones` |
| [ESA acquisition plans](https://sentinels.copernicus.eu/) | reference for the pass validation | read by `marsad-validate-passes` |
| [Copernicus Data Space STAC](https://documentation.dataspace.copernicus.eu/APIs/STAC.html) | Sentinel images actually acquired | searched by `marsad.images.search_images` (metadata only) |
| [USGS LandsatLook STAC](https://landsatlook.usgs.gov/stac-server) | Landsat 8/9 images actually acquired (Collection 2 level 2) | searched by `marsad.images.search_images` (metadata only); no restrictions on use |
| [NASA CMR-STAC (ASF)](https://cmr.earthdata.nasa.gov/stac/ASF) | NISAR L-band frames actually acquired (level 1 RSLC) | searched by `marsad.images.search_images` (metadata only); NASA open data |
| [NASA CMR-STAC (LAADS)](https://cmr.earthdata.nasa.gov/stac/LAADS) | VIIRS day/night band granules of NOAA-20 and NOAA-21 | searched by `marsad.images.search_images` (metadata only); NASA open data |
| [EMODnet Bathymetry](https://emodnet.ec.europa.eu/en/bathymetry) | higher resolution bathymetry | not used: it does not cover the demonstration area |

Downloaded data is never committed to this repository. Each source's licence, required
attribution and usage limits are listed in [DATA_LICENSES.md](DATA_LICENSES.md).

## Development setup

Requirements: Python 3.11 or later (with `venv`), Docker with Docker Compose v2, Git.
On Debian or Ubuntu, that is `sudo apt install git python3-venv libexpat1` (use `python3`
where the commands below say `python`); `libexpat1` is needed by the rasterio wheel and is
missing from minimal images such as `python:3.13-slim`. Measured on a clean container, the
whole setup takes about a minute, plus the image downloads: see
[docs/install-check.md](docs/install-check.md).

```bash
git clone https://github.com/Fizioh/marsad.git
cd marsad

# Python environment
python -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
pre-commit install

# Local database (PostgreSQL 17 + PostGIS 3.5, raster included) and the MCP server
cp .env.example .env        # then set POSTGRES_PASSWORD and MARSAD_READER_PASSWORD
docker compose up -d --wait # the first run downloads PostGIS and builds the server image

# Checks
ruff check .
ruff format --check .
pytest                      # database tests are skipped if PostGIS is not running
```

Pick any two different values for the passwords, for example with `openssl rand -hex 16`.
If port 5432 or 8000 is already used on your machine (by a local PostgreSQL, for example),
set `POSTGRES_PORT` or `MARSAD_MCP_PORT` in `.env`. Stop the stack with
`docker compose down` (add `-v` to delete its data). The data itself is loaded separately,
see [loading the data](#loading-the-data).

### Tests

Three levels of tests run on every push and pull request (see `.github/workflows/ci.yml`),
plus the map's checks (ESLint, TypeScript, Vitest, the production build and a Playwright
end-to-end test, in the `web` job), and CI builds the Docker image and starts the Compose stack before the integration and end
to end tests:

| Level | Where | Needs | Run with |
| --- | --- | --- | --- |
| Unit | `tests/unit/`, `tests/test_*.py` | nothing: HTTP is mocked, orbital elements come from `tests/fixtures/`, SATCAT status from a pre-filled cache | `pytest -m "not integration"` |
| Integration | `tests/integration/` | PostGIS from Docker Compose | `pytest -m integration` |
| End to end | `tests/e2e/` | PostGIS from Docker Compose for the loader tests; nothing for the MCP server over stdio; the `mcp` and `api` Compose services with `MARSAD_MCP_URL` and `MARSAD_API_URL` for the MCP server and the API over HTTP | `pytest -m e2e` |
| Map (unit and component) | `web/src/*.test.ts(x)` | Node.js 20.19+ or 22.13+: map style, API client and React components with a fake map, `fetch` is faked | `cd web && npm test` |
| Map (end to end) | `web/e2e/` | Chromium from Playwright: the built map in a real browser, the API and map services answered by the test | `cd web && npm run test:e2e` |

Integration tests load small synthetic rasters and polygons and call the lookups, directly
and through the MCP tools; they also check that the server's read-only account cannot
write (they create a probe table in `marsad`, as the owner, and drop it afterwards). End-to-end tests run the loader commands with mocked downloads,
then call the lookups, and start `marsad-mcp` as a subprocess and talk to it over stdio
like a desktop client would; with `MARSAD_MCP_URL=http://127.0.0.1:8000/mcp`, they also
call the `mcp` container over HTTP like a remote client, and with
`MARSAD_API_URL=http://127.0.0.1:8080` the `api` container. Both work inside a transaction that
is rolled back, so they never change the data you have loaded. Without a database they are
skipped; set `MARSAD_REQUIRE_DB=1` to make them fail instead, as CI does. No test needs
network access to the data providers: a session-wide fixture makes any real HTTP request
to a host other than the local Compose services fail.

A `package` job also builds the sdist and wheel, checks their metadata with
`twine check --strict`, installs the wheel alone in a clean environment and runs the stdio
end-to-end test against it, so what would be published to PyPI is tested as such.

A separate workflow, **Live data check** (`.github/workflows/live-data.yml`), calls the real
services: it fetches the CelesTrak elements and SATCAT status of every supported satellite,
loads the Marine Regions zones and the GEBCO grid into a fresh PostGIS, checks the depths
against the control points, runs a few lookups and predicts the passes of the next three
days. It runs by hand (Actions tab, "Run workflow"), every Monday, and on pull requests that
change the download code; its results are in the run summary.

### Loading the data

The loaders download open datasets into `data/raw/` (never committed), clip them to the
demonstration area (`DEMO_BBOX` in `src/marsad/config.py`: longitude 54 to 60 E, latitude
22 to 27 N) and load them into the `marsad` schema. Each one is a single command and can be
run again to refresh the data.

```bash
pip install -e ".[load]"     # rasterio, needed by the bathymetry loader (included in [dev])

# GEBCO_2026 grid (15 arc-second) into marsad.bathymetry, as PostGIS raster tiles.
# The default download is the global GeoTIFF archive (several GB). To start faster, export
# the demonstration area from https://download.gebco.net and pass the file instead.
marsad-load-bathymetry
marsad-load-bathymetry --file data/raw/gebco_subset.tif
# Read only the demonstration area from the remote archive (HTTP range requests, falls
# back to the full download if the server refuses), and keep the clipped grid (a few MB)
# to reload it later with --file.
marsad-load-bathymetry --remote --save-clip data/raw/gebco_2026_demo.tif

# Marine Regions EEZ (MarineRegions:eez) and territorial seas (MarineRegions:eez_12nm),
# from the WFS at geo.vliz.be, into marsad.maritime_zones (GIST index on geom).
marsad-load-zones
```

Rasters are read and clipped with rasterio, encoded as PostGIS raster WKB in 256 x 256
tiles and streamed with `COPY`, with the indexes created again after the import, so
neither `raster2pgsql` nor a system GDAL is needed.

**Skip the bathymetry download.** The image `ghcr.io/fizioh/marsad-db:demo` is PostGIS with
the GEBCO bathymetry of the demonstration area already loaded (rebuilt every Monday by the
Live data check workflow). On an empty volume it restores the data in a few seconds. The
maritime zones are not included, since Marine Regions asks that its data is not offered for
download elsewhere; load them with `marsad-load-zones` (a few seconds):

```bash
docker compose down -v   # the data is restored on an empty volume only
docker compose -f docker-compose.yml -f docker-compose.demo.yml up -d --wait
marsad-load-zones
```

Run any loader with `--help` for its options.

Once loaded, the lookups can be called from Python (they return Pydantic models):

```python
from marsad.bathymetry import depth_at

depth_at(56.5, 25.0)
# DepthResult(status='sea', depth_m=..., elevation_m=..., source='GEBCO_2026',
#             resolution_arcsec=15.0, ...)
```

`depth_m` is a depth: metres below mean sea level, **positive down**. `elevation_m` is the
raw grid value, positive up as in GEBCO. Points where the grid is at or above 0 m have
`status='land'` and no depth; points with no loaded data have `status='out_of_coverage'`.
A point on the edge between two pixels takes the pixel to its east or south, and the outer
edges of a grid are inside it, so the answer never depends on rounding.

```python
from marsad.zones import maritime_zone_at

maritime_zone_at(56.5, 25.0)
# ZoneResult(zone_type='eez', name='...', sovereign='...', source='MarineRegions:eez', ...)
```

`zone_type` is `territorial_sea`, `eez`, `land`, `high_seas` or `out_of_coverage` (no EEZ
data loaded there). Zone polygons exclude land, so for a point inside the loaded area but in
no zone the lookup reads the bathymetry grid: `land` if the grid is at or above 0 m there
(`source` names the grid), `high_seas` otherwise. Without a loaded bathymetry grid covering
the point, land cannot be detected and is reported as `high_seas`, so load the bathymetry
too. A point on a boundary counts as inside; `also_in` lists every other zone that contains
the point.

### Checking depths against the control points

`data/demo/control_points.geojson` holds 20 sea points whose depth was measured
independently of GEBCO (see [data/demo/README.md](data/demo/README.md) for their sources
and limits; the latest results on GEBCO_2026 are in [docs/depth-check.md](docs/depth-check.md)).
Once the bathymetry is loaded, compare `depth_at` with them:

```bash
marsad-check-depths                          # Markdown report on stdout
marsad-check-depths --output depth-check.md  # or in a file
```

Run it from the repository root (or pass `--points path/to/points.geojson`). The report is a
Markdown table with, for each point, the reference depth, the depth returned by Marsad, the
difference (Marsad minus reference) in metres and relative to the reference, and the grid
that answered with its resolution; then summary statistics (bias, mean absolute difference,
root mean square difference, largest difference, median relative difference, and how many
points fell on land or outside the loaded grids), the date and the Marsad version. The
command exits with status 2 and a message if the bathymetry is not loaded or the database
cannot be reached. The 1965 stations have position uncertainties of the order of a
kilometre on steep slopes, so read large differences there with care.

## Technical note

The design choices, validation and limits of v0.1.0 are summarised in the
[technical note](docs/technical-note.md) (draft until v0.1.0 is released).
Block 2 (the map, the HTTP API and the link between predicted passes and published
images, with the concordance measured on real data) has its own
[technical note](docs/technical-note-block-2.md).
Releases follow [docs/releasing.md](docs/releasing.md); the notes of the first one are drafted in
[docs/release-notes/v0.1.0.md](docs/release-notes/v0.1.0.md).

## Contributing

Contributions are welcome. Please read [CONTRIBUTING.md](CONTRIBUTING.md) first: it explains
the branch workflow, the commit message convention
([Conventional Commits](https://www.conventionalcommits.org/en/v1.0.0/)) and how to run the
checks locally. [docs/development-process.md](docs/development-process.md) describes how
work is split between the maintainer and coding agents, and which checks run on every pull
request; decisions are recorded in [docs/adr/](docs/adr/) and validation reports in
[docs/validation/](docs/validation/).

## Licence

Code is released under the [Apache License 2.0](LICENSE). Data sources keep their own licences.
