# Marsad

[![CI](https://github.com/Fizioh/marsad/actions/workflows/ci.yml/badge.svg)](https://github.com/Fizioh/marsad/actions/workflows/ci.yml)
[![License: Apache 2.0](https://img.shields.io/badge/license-Apache%202.0-blue.svg)](LICENSE)

**Which satellite sees which sea area, and when.**

Marsad is an open source [MCP](https://modelcontextprotocol.io) server that answers three
questions about the ocean, using only open data:

1. **When will a satellite next see this sea area?** (Sentinel-1 and Sentinel-2 passes over a zone)
2. **How deep is the water here?** (bathymetry at a point)
3. **Whose waters are these?** (exclusive economic zone, territorial sea, or high seas)

It is built for AI agents and the people who use them: analysts, researchers, journalists and
anyone who needs to reason about maritime areas without a commercial data subscription.
Data is stored in PostgreSQL + PostGIS.

> **Status: pre-alpha.** Nothing works end to end yet. The repository is being set up in the
> open; follow the roadmap below to see what is coming.

## Planned MCP tools

| Tool | Input | Output |
| --- | --- | --- |
| `next_passes` | a zone (polygon or loaded maritime zone name), satellites, horizon in days | passes sorted by time: satellite, start, end, maximum elevation |
| `depth_at` | longitude, latitude (WGS84) | depth, data source and resolution; handles land and out-of-coverage points |
| `maritime_zone_at` | longitude, latitude (WGS84) | the EEZ or territorial sea containing the point, or "high seas" |

## Satellite passes (Python)

The pass prediction already works as a Python function; the MCP tool will wrap it.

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

Orbital elements are downloaded from CelesTrak and cached in `data/cache/` (set
`MARSAD_DATA_DIR` to move it); they are refreshed at most every few hours. See
[docs/satellites.md](docs/satellites.md) for the supported satellites,
[docs/swath-model.md](docs/swath-model.md) for the swath assumptions and
[docs/performance.md](docs/performance.md) for run times.

## What Marsad does not do (yet)

- No pass prediction for satellites other than Sentinel-1 and Sentinel-2.
- No guarantee that an image was actually acquired during a predicted pass: Marsad predicts
  geometry, not acquisition plans. Linking passes to published images is planned (block 2).
- No global coverage at first: the demonstration area is the coast of Sharjah, the Gulf of
  Oman and the approach to the Strait of Hormuz.
- No legal advice: maritime boundaries come from public datasets and can be disputed.
- No write access: the server is read-only.

## Roadmap

Work is split into blocks. Each block ends with a review before the next one starts.

**Block 1: MCP server (target v0.1.0)**
- Repository structure, CI, PostGIS in Docker Compose
- Demonstration area and depth control points
- GEBCO bathymetry and Marine Regions zones loaded into PostGIS
- Orbit propagation from CelesTrak elements, swath model, passes over a polygon
- The three MCP tools, with input validation and request limits
- Published validation: measured gap between computed passes and an independent reference
- Public demo and installation in under 15 minutes from this README

**Block 2: map and image catalogue (target v0.2.0)**
- Read-only HTTP API on top of the same functions
- 3D globe (CesiumJS) with bathymetry, orbits, swaths and passes
- Sentinel images available over a zone and period, via a STAC catalogue
- Matching predicted passes with published images

**Block 3: AI layer.** Scope to be decided at the end of block 2.

## Data sources (planned)

| Source | Used for |
| --- | --- |
| [CelesTrak](https://celestrak.org) | orbital elements of Sentinel-1 and Sentinel-2 |
| [GEBCO](https://www.gebco.net) | global bathymetry grid |
| [EMODnet Bathymetry](https://emodnet.ec.europa.eu/en/bathymetry) | higher resolution bathymetry where available |
| [Marine Regions](https://www.marineregions.org) | EEZs and territorial seas |

Downloaded data is never committed to this repository. Each source's licence, required
attribution and usage limits are listed in [DATA_LICENSES.md](DATA_LICENSES.md).

## Development setup

Requirements: Python 3.11 or later, Docker with Docker Compose, Git.

```bash
git clone https://github.com/Fizioh/marsad.git
cd marsad

# Python environment
python -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
pre-commit install

# Local database (PostgreSQL 17 + PostGIS 3.5, raster included)
cp .env.example .env        # then set POSTGRES_PASSWORD
docker compose up -d --wait

# Checks
ruff check .
ruff format --check .
pytest                      # database tests are skipped if PostGIS is not running
```

Unit tests (`tests/unit/`) run offline: orbital elements come from
`tests/fixtures/` and HTTP calls to CelesTrak are mocked.

Stop the database with `docker compose down` (add `-v` to delete its data).

## Contributing

Contributions are welcome. Please read [CONTRIBUTING.md](CONTRIBUTING.md) first: it explains
the branch workflow, the commit message convention
([Conventional Commits](https://www.conventionalcommits.org/en/v1.0.0/)) and how to run the
checks locally.

## Licence

Code is released under the [Apache License 2.0](LICENSE). Data sources keep their own licences.
