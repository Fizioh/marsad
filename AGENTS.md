# AGENTS.md

Instructions for coding agents (and humans in a hurry) working on Marsad. The
[README](README.md) and [CONTRIBUTING.md](CONTRIBUTING.md) remain the reference; this file
lists what you need to make a correct change without reading them in full.

## What Marsad is

An open source MCP server that answers three questions about the ocean from open data:
when a Sentinel-1, Sentinel-2, Landsat 8/9, NISAR or VIIRS satellite next sees a sea area, how deep the water is at a
point, and which maritime zone a point is in. The same lookups are served as a read-only
HTTP API and drawn on a web map. Data lives in PostgreSQL + PostGIS.

## Layout

| Path | What it holds |
| --- | --- |
| `src/marsad/server.py` | the MCP server (`marsad-mcp`): tools `next_passes`, `available_images`, `past_passes`, `depth_at`, `maritime_zone_at`; stdio or streamable HTTP |
| `src/marsad/api.py` | the HTTP API (`marsad-api`, FastAPI, `api` extra): `/v1/*` and `/health` |
| `src/marsad/passes/` | pass prediction over a polygon, ground tracks, zone checks and limits |
| `src/marsad/orbits/` | CelesTrak elements and SATCAT status, propagation (Skyfield), swath model |
| `src/marsad/images/` | STAC search: Copernicus Data Space (Sentinel), USGS LandsatLook (Landsat) and NASA CMR (NISAR, VIIRS), metadata only |
| `src/marsad/bathymetry.py`, `zones.py`, `queries.py` | PostGIS lookups, returning Pydantic models from `models.py` |
| `src/marsad/db.py`, `config.py` | database connections (owner vs read-only account), settings, `DEMO_BBOX` |
| `src/marsad/loaders/` | `marsad-load-bathymetry` (GEBCO) and `marsad-load-zones` (Marine Regions) |
| `src/marsad/validation/`, `evals/` | pass validation against ESA plans and the catalogue; the agent evaluation suite |
| `db/` | database init SQL, read-only account, backup and restore scripts |
| `web/` | the map: React, TypeScript, MapLibre GL JS, Vite, Vitest, Playwright |
| `tests/` | `unit/`, `integration/`, `e2e/`, shared fixtures in `conftest.py` and `fixtures/` |
| `docs/` | method notes (passes, swath, validation, deploy, backup, evals) |

## Setup

Python 3.11 or later, Docker with Compose v2, Node.js 20.19+ or 22.13+ for `web/`.

```bash
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
pre-commit install
cp .env.example .env          # set POSTGRES_PASSWORD and MARSAD_READER_PASSWORD (two different values)
docker compose up -d --wait   # PostGIS, mcp and api services
```

## Checks to run before you push

```bash
ruff check .
ruff format --check .
mypy                                         # types of src/marsad
pytest -m "not integration"                  # unit tests, no database, no network
pytest -m integration                        # needs docker compose up
MARSAD_MCP_URL=http://127.0.0.1:8000/mcp MARSAD_API_URL=http://127.0.0.1:8080 \
  pytest -m e2e                              # loaders, MCP over stdio and HTTP, API over HTTP
```

Database tests are skipped when PostGIS is not running; set `MARSAD_REQUIRE_DB=1` to make
them fail instead, as CI does. If you change `web/`:

```bash
cd web
npm ci
npm run lint && npm run typecheck && npm test && npm run build
npm run test:e2e                             # Playwright, Chromium
```

CI (`.github/workflows/ci.yml`) runs all of this on Python 3.11 to 3.13, plus a package
job (built wheel tested in a clean environment) and a production stack job (Caddy, map,
API and MCP behind it). A pull request is mergeable only when CI is green.

## Rules for changes

- **Tests with every behaviour change.** Put them at the lowest level that can catch the
  bug: unit first, integration when SQL or PostGIS is involved, e2e for commands and
  transports.
- **No network in tests.** A session fixture in `tests/conftest.py` fails any HTTP request
  to a host other than the local Compose services. Use `httpx.MockTransport`, the TLE
  samples in `tests/fixtures/` and `tests/tle_samples.py`, and the zone samples in
  `tests/zone_samples.py`. Real services are only called by the **Live data check**
  workflow (`live-data.yml`).
- **Read-only server.** The MCP server and the API connect as `marsad_reader`, which can
  only `SELECT`. Never give them the owner account or write from a lookup. Loaders use the
  owner account.
- **Keep the limits.** Inputs are bounded (zone area and vertices, satellites, horizon,
  periods). The MCP tools and the API share the same limits and error messages; change
  both together and update the README tables.
- **MCP and API stay in step.** A new lookup gets a tool, an endpoint, tests for both and
  a line in the README.
- **Style:** ruff (line length 100, rules `E F W I B UP SIM`), type hints checked by mypy,
  docstrings that explain why. Code, comments, docs and commit messages are in English.
- Update `CHANGELOG.md` (Keep a Changelog, under `[Unreleased]`) when users would notice
  the change.

## Data rules

- Never commit downloaded data. Loaders write to `data/raw/` and `data/cache/`, which are
  ignored. pre-commit rejects files over 500 KB.
- **Do not redistribute Marine Regions data** in any form (files, images, database
  dumps): the publisher asks that it is not offered for download elsewhere. Only the GEBCO
  clip may ship, in `ghcr.io/fizioh/marsad-db:demo`.
- Every new data source needs its licence, attribution and usage limits in
  [DATA_LICENSES.md](DATA_LICENSES.md) before it is used.
- Respect CelesTrak's download frequency rules: go through the existing cache in
  `marsad.orbits` rather than downloading elements yourself.
- Nothing here is fit for navigation or legal use; do not write docs that suggest it.

## Secrets

Never commit credentials. Local settings go in `.env` (ignored); document any new
variable in `.env.example`. The Docker image must not contain secrets and only receives the
read-only account.

## Branches, commits and pull requests

- Branch from `main`, named after the change: `feat/next-passes`, `fix/depth-on-land`,
  `docs/readme-install`, `chore/...`, `ci/...`.
- Commits follow [Conventional Commits 1.0.0](https://www.conventionalcommits.org/en/v1.0.0/),
  checked by pre-commit: `<type>(<scope>): <summary>`, English, imperative, lower case,
  no final period, 72 characters at most. Types: `feat fix docs test refactor perf build
  ci chore`. Scopes: `passes orbits bathymetry zones mcp db api web data`.
- One logical change per commit; reference issues in the footer (`Refs #12`, `Closes #12`).
- Pull requests use the template in `.github/pull_request_template.md` and are merged
  with squash, so the **PR title** must also be a Conventional Commit (checked by the
  `PR title` workflow).
- Problems found along the way that are out of scope become GitHub issues rather than
  silent fixes.
