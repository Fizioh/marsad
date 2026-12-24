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

![The Marsad map: a Sentinel-2C swath over the Strait of Hormuz on 23 December 2026, with the list and the timeline of the next passes](https://raw.githubusercontent.com/Fizioh/marsad/main/docs/images/map.webp)

*The [map](web/README.md) that comes with Marsad, on real data: the Sentinel-2C pass of
23 December 2026 at 07:01 UTC. Background: GEBCO_2026 Grid; boundaries: Flanders Marine
Institute, Maritime Boundaries v12, with no legal value.*

## MCP tools

| Tool | Input | Output |
| --- | --- | --- |
| `next_passes` | a zone (polygon or loaded maritime zone name), satellites, horizon in days | passes sorted by time: satellite, real start and end (also for passes in progress at the window edges), maximum elevation |
| `available_images` | a zone, a period (at most 31 days, default the last 7), collections, maximum cloud cover | Sentinel-1, Sentinel-2, Landsat 8/9, NISAR and VIIRS images actually acquired over the zone, newest first: id, satellite, time, orbit, cloud cover, catalogue link (Copernicus Data Space, USGS LandsatLook and NASA CMR STAC, metadata only) |
| `past_passes` | a zone, a past period (at most 30 days, default the last 7), satellites | the passes of the period, each with the ids of the images taken during it and a status: `image_found`, `no_image` or `not_yet_published` |
| `depth_at` | longitude, latitude (WGS84) | depth, data source and resolution; handles land and out-of-coverage points |
| `maritime_zone_at` | longitude, latitude (WGS84) | the EEZ or territorial sea containing the point, "land" or "high seas" |

## Try it in one command

The pass and image tools need no database: [uv](https://docs.astral.sh/uv/) can fetch and
start the server in one command, from any directory.

```bash
uvx marsad
```

`pipx run marsad` does the same, and `uvx --from git+https://github.com/Fizioh/marsad marsad`
runs the development version. To add it to Claude Code, or to any client that reads a JSON
configuration:

```bash
claude mcp add marsad -- uvx marsad
```

```json
{
  "mcpServers": {
    "marsad": {
      "command": "uvx",
      "args": ["marsad"]
    }
  }
}
```

Then ask, for example, *"Which Sentinel satellite passes over the Strait of Hormuz before
Tuesday, and were images published for its passes last week?"*. `next_passes` and
`available_images` answer from CelesTrak and the Copernicus catalogue; orbital elements
are cached in `~/.cache/marsad` (or `$MARSAD_DATA_DIR`). `depth_at` and `maritime_zone_at`
answer "database is unreachable" until you
[load the data](docs/data-loading.md) into PostGIS.

### What an answer looks like

*"Which Sentinel satellites see the Strait of Hormuz between 13 and 16 December 2026?"*
`next_passes`, on the box 55.5 to 57.5 E, 25.5 to 27 N, returns five passes (times in UTC,
real orbital elements of 10 to 13 December):

| Satellite | Sensor | Start | End | Highest elevation | Direction |
| --- | --- | --- | --- | --- | --- |
| Sentinel-2C | optical | 13 Dec 07:01:58 | 07:02:28 | 88° | descending |
| Sentinel-1C | radar | 14 Dec 02:14:15 | 02:14:43 | 57° | descending |
| Sentinel-1D | radar | 15 Dec 02:06:18 | 02:06:46 | 45° | descending |
| Sentinel-2B | optical | 15 Dec 06:52:05 | 06:52:30 | 73° | descending |
| Sentinel-2A | optical | 15 Dec 07:02:00 | 07:02:30 | 88° | descending |

Each one is an opportunity, not a promise of an image: once they are over, `past_passes` says
which ones were really recorded.

## Guides

| To | Read |
| --- | --- |
| run the MCP server with its database, over stdio or HTTP, with or without tokens | [docs/mcp-server.md](docs/mcp-server.md) |
| load depths and maritime zones into PostGIS | [docs/data-loading.md](docs/data-loading.md) |
| start everything with Docker Compose | [docs/docker.md](docs/docker.md) |
| call the read-only JSON API | [docs/http-api.md](docs/http-api.md) |
| open the 2D map of passes, swaths and images | [web/README.md](web/README.md) |
| predict passes from Python | [docs/python.md](docs/python.md) |
| deploy on a server, back up and restore | [docs/deploy.md](docs/deploy.md), [docs/backup.md](docs/backup.md) |

The server reads the database through a read-only account and bounds every request
([details](docs/mcp-server.md#read-only-access-and-request-limits)). The HTTP API has no
authentication: keep it on a private network
([ADR-0003](docs/adr/0003-keep-the-open-api-private.md)).

## How it is checked

| Question | Result | Report |
| --- | --- | --- |
| Do published images fall within predicted passes? | 838 of 838, over 30 days | [concordance](docs/concordance.md) |
| Do predicted passes match the times planned by ESA? | median under 8 s, but the 95th percentile (33 s) misses the 30 s target | [pass timing](docs/validation/2026-12-pass-timing.md) |
| Are the depths right? | 16 of 20 independent soundings within about 12 % | [depth check](docs/depth-check.md) |
| Do AI agents use the tools well? | 100 questions with reference answers; no model scored yet | [evaluation suite](docs/evals.md) |

The commands behind these reports are in [docs/measuring.md](docs/measuring.md); the timing
thresholds were set before the measurement ([protocol](docs/validation-protocol.md)). The
[technical note](docs/technical-note.md) explains the design and its limits; the map and the
HTTP API have [their own](docs/technical-note-block-2.md).

## What Marsad does not do (yet)

- No pass prediction for satellites other than Sentinel-1, Sentinel-2, Landsat 8, Landsat 9, NISAR, NOAA-20 and NOAA-21.
- No guarantee that an image was actually acquired during a predicted pass: Marsad predicts
  geometry, not acquisition plans. Past passes can be checked against the published images
  (`past_passes`, [docs/concordance.md](docs/concordance.md)).
- No global coverage at first: the demonstration area is the coast of Sharjah, the Gulf of
  Oman and the approach to the Strait of Hormuz.
- No legal advice: maritime boundaries come from public datasets and can be disputed.
- No write access: the server connects through a read-only database account.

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

## Roadmap

Work is split into blocks. Each block ends with a review before the next one starts.

**Block 1: MCP server (v0.1.0)**
- Done: repository structure, CI, PostGIS in Docker Compose; demonstration area and depth
  control points; GEBCO bathymetry and Marine Regions zones in PostGIS; orbit propagation
  from CelesTrak elements, swath model, passes over a polygon; the MCP tools, with input
  validation and request limits; optional OAuth tokens over HTTP.
- Measured: pass timing against ESA acquisition plans, one threshold missed
  ([report](docs/validation/2026-12-pass-timing.md)).

**Block 2: map and image catalogue (merged ahead of v0.1.0, which includes it)**
- Done: read-only HTTP API on top of the same functions; 2D MapLibre map with bathymetry,
  zones, ground tracks, swaths and passes (a 2D map replaced the planned CesiumJS globe);
  images over a zone and period from STAC catalogues; past passes matched with published
  images; Landsat 8 and 9, NISAR and VIIRS next to Sentinel-1 and Sentinel-2.

**Block 3: AI layer.** Started with an evaluation suite of 100 questions
([docs/evals.md](docs/evals.md)); the rest of the scope is still to be decided.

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
see [loading the data](docs/data-loading.md).

Unit, integration and end-to-end tests run on every pull request, and a weekly workflow
checks the live data services: see [docs/testing.md](docs/testing.md).

## Contributing

Contributions are welcome. Please read [CONTRIBUTING.md](CONTRIBUTING.md) first: it explains
the branch workflow, the commit message convention
([Conventional Commits](https://www.conventionalcommits.org/en/v1.0.0/)) and how to run the
checks locally. [docs/development-process.md](docs/development-process.md) describes how
work is split between the maintainer and coding agents, and which checks run on every pull
request; decisions are recorded in [docs/adr/](docs/adr/) and validation reports in
[docs/validation/](docs/validation/). Releases follow
[docs/releasing.md](docs/releasing.md).

## Licence

Code is released under the [Apache License 2.0](LICENSE). Data sources keep their own licences.
