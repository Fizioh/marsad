# Changelog

All notable changes to this project are documented in this file.

The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and this project
adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added

- Map: the listed passes can be saved as a calendar file (`.ics`).
- MCP tool `past_passes`: the past passes over a sea area, each with the images taken during it,
  as the HTTP API already gave. The map's "Share this view" offers this call for its
  last-30-days list.
- Pass validation protocol 2.0: `marsad-validate-passes` measures apart the edges where the
  recording begins or ends over the area, needs at least 10 uncut starts and ends for a
  verdict, and compares planned and real Sentinel-2 data take starts (`--images`).
- The Python package publishes its types (`py.typed`), checked by mypy.

### Fixed

- `marsad-eval` counts an answer with an unknown satellite name as wrong instead of stopping.
- The map and `available_images` say when only the newest images of a period are listed.
- Past passes over a large zone are checked against every image of the period, beyond the first
  1000, instead of being listed as "no image" when their images were left out.
- `available_images` keeps the newest images when more than 200 match, not the oldest, and
  accepts zones that cross the antimeridian.
- Two requests that arrive together with an empty cache download the elements and status of
  a satellite from CelesTrak once, not twice.
- Map: the timeline no longer covers the edge of the panel, and the panel no longer covers the
  scale.

### Changed

- The README is a short overview with a real example answer; the reference sections moved to
  `docs/` (MCP server, HTTP API, Python, Docker, data loading, measurements, tests).

## [0.1.0] - 2026-12-24

### Added

- VIIRS on NOAA-20 and NOAA-21: pass predictions (`viirs`, 3040 km swath, day and night
  passes, since the day/night band sees ship lights), day/night band granules from NASA
  CMR-STAC (LAADS), and a VIIRS layer on the map. The concordance check now searches each
  family on its own, so that many VIIRS granules cannot crowd out other images. Suomi
  NPP is left out: it is being deorbited.
- NISAR (NASA-ISRO L-band radar): pass predictions (`nisar`, left-looking 242 km swath,
  ascending and descending passes, checked against published frames), frames from NASA
  CMR-STAC (ASF, level 1 RSLC), concordance with a 45-day publication delay, and a NISAR
  layer on the map. NASA data is open without restriction.
- Landsat 8 and 9: pass predictions (`landsat` family, names such as `LANDSAT-9` or
  `L9`, 185 km swath, daytime descending passes only), images from the USGS LandsatLook
  STAC catalogue (`landsat` collection, Collection 2 level 2), pass and image concordance,
  and a Landsat layer on the map. Landsat data has no restrictions on use.
- MCP server: optional OAuth bearer token checks over HTTP by RFC 7662 introspection
  (`MARSAD_AUTH_*`, off by default), with the protected resource metadata (RFC 9728)
  that MCP clients use to find the authorization server.
- Deployment: `docker-compose.prod.yml` (Caddy with HTTPS as the only public entry
  point, serving the map and proxying the API and the MCP server), the map image
  (`web/Dockerfile`), a **Deploy** workflow run by version tags, and a CI job that starts
  the production stack. See `docs/deploy.md`.
- Map: timeline of the passes, one lane per satellite, with a cursor and a play button;
  the map draws only the swaths within 2 hours of the chosen moment.
- Map: shareable view. The day, satellites and list are kept in the address, and "Share
  this view" gives the link and the equivalent MCP call (`next_passes` or
  `available_images`).
- Five depth control points in the Persian Gulf, west of Musandam (R.V. Meteor 1965,
  PANGAEA.509839).
- Five depth control points close to the shore of Sharjah, Ajman and Umm al Quwain (Solovieva
  et al. 2025), for 20 in all.
- `db/backup.sh` and `db/restore.sh`: dated dumps of the `marsad` schema with a
  checksum and retention, restore in one transaction with the read-only grants, a daily
  systemd timer, and the whole procedure replayed on real data by the live data check.
  See `docs/backup.md`.
- Agent evaluation suite: 100 questions with reference answers in `evals/`, a frozen
  environment, `marsad-eval` (oracle and Anthropic API agents, scores per category) and
  a manual **Agent evaluation** workflow. See `docs/evals.md`.
- One command to try the server: `uvx --from git+https://github.com/Fizioh/marsad
  marsad-mcp` (and `uvx marsad` after the first PyPI release). Orbital elements are
  cached in `~/.cache/marsad` when no `data/` directory exists.
- CI `package` job (build, `twine check`, the installed wheel tested over stdio) and a
  `Release` workflow that publishes version tags to PyPI with trusted publishing.
- `marsad-check-concordance` and `docs/concordance.md`: predicted passes checked against
  the images actually published, both ways; first results in the README status.
- Map: "Last 30 days" list of past passes marked "image found", "no image" or "not
  published yet".
- `marsad.acquisitions` and `POST /v1/acquisitions`: past passes paired with the catalogue
  images of the same satellite taken during them, with passes without image flagged.
- Map: footprints of the catalogue images of the 7 days up to the chosen day, filtered by
  satellite, with a list that shows the chosen image's id and catalogue link.
- Map tests: React component tests with a fake map (Testing Library, jsdom) and a
  Playwright end-to-end test of the built map in Chromium, both run by the `web` CI job.
- Map: list of passes over the demonstration area for 3 days from the chosen day, swaths
  drawn on the map, the selected pass highlighted and zoomed to, satellite filter.
- Ground tracks: `marsad.passes.ground_tracks`, `GET /v1/tracks` (GeoJSON, split at the
  antimeridian) and a tracks layer with a day picker on the map. `POST /v1/passes`
  accepts `include_footprint`.
- CI job `web`: lint, type check, unit tests and build of the map.
- Read-only HTTP API (`marsad-api`, FastAPI, `api` extra) with `/v1/depth`, `/v1/zone`,
  `/v1/passes` and `/v1/images`, OpenAPI at `/docs`, and an `api` Docker Compose service.
  The MCP server and the API share the checked queries of `marsad.queries`.
- 2D map in `web/` (React, TypeScript, MapLibre GL JS): GEBCO and Marine Regions web map
  services, the demonstration area, and depth and zone lookups on click through the API.
  The Live data check verifies both map services.
- Copernicus Data Space catalogue terms and quotas in `DATA_LICENSES.md`; catalogue
  requests are sent one at a time, at least 0.2 s apart, and HTTP 429 is reported
  without retrying.
- README describing the goal, planned MCP tools, roadmap and data sources.
- Contributing guide, code of conduct and security policy.
- Python package structure with ruff and pytest.
- Continuous integration for lint, unit tests and database tests.
- Local PostgreSQL + PostGIS (with raster support) through Docker Compose.
- Pre-commit hooks, including a Conventional Commits message check.
- `DEMO_BBOX` constant for the demonstration area and a database connection helper reading
  `POSTGRES_*` settings from the environment or `.env`.
- `marsad-load-bathymetry`: downloads the GEBCO grid, clips it to the demonstration area and
  loads it into `marsad.bathymetry` as PostGIS raster tiles.
- `marsad-load-zones`: downloads Marine Regions EEZ and territorial seas over the
  demonstration area from the Marine Regions WFS and loads them into `marsad.maritime_zones`.
- `depth_at(lon, lat)`: depth in metres (positive down), source and resolution from the
  finest loaded grid, with explicit `land` and `out_of_coverage` results.
- `maritime_zone_at(lon, lat)`: territorial sea or EEZ containing a point (name, sovereign,
  Marine Regions id), "high seas", or `out_of_coverage` outside the loaded area.
- End-to-end tests that run the loaders with mocked downloads against PostGIS, and a
  README section describing the unit, integration and end-to-end test levels.
- Download of Sentinel-1 and Sentinel-2 orbital elements from CelesTrak, with a
  local cache that respects CelesTrak's update interval.
- Orbit propagation with Skyfield and 24-hour ground tracks as GeoJSON, split at
  the antimeridian.
- Simplified swath models for Sentinel-1 IW and Sentinel-2 MSI, and swath polygons.
- Passes of a swath over a zone polygon: start, end, maximum elevation, direction.
- `next_passes(zone, satellites, horizon_days, start)` with Pydantic types.
- Data licences and required attribution for GEBCO, EMODnet Bathymetry, Marine Regions and
  CelesTrak (`DATA_LICENSES.md`).
- Demonstration area polygon and depth control points with cited sources (`data/demo/`).
- MCP server `marsad-mcp` (stdio or streamable HTTP) exposing the read-only tools
  `next_passes`, `depth_at` and `maritime_zone_at`, with input validation and readable
  tool errors.
- `zone_geometry(name)`: polygon of a loaded maritime zone by name, so `next_passes`
  accepts zone names.
- End-to-end test that runs the MCP server over stdio.
- Validation protocol for satellite passes against ESA acquisition plans
  (`docs/validation-protocol.md`), written before any measurement.
- Read-only database account `marsad_reader` for the MCP server (`MARSAD_READER_USER`,
  `MARSAD_READER_PASSWORD`), created by `db/create-reader.sh`: it may only read the
  `marsad` schema, its sessions are read-only, and queries are cancelled after
  `MARSAD_STATEMENT_TIMEOUT_MS` (default 5 s). Integration tests check that writes through
  the server's connection are refused.
- Request limits on `next_passes`: at most 10,000 polygon vertices, 200-character zone
  names and 10 satellites, in addition to the existing area and horizon limits.
- Dockerfile for the MCP server (multi-stage, `python:3.13-slim`, non-root, no secrets)
  and a `mcp` service in Docker Compose serving streamable HTTP on `127.0.0.1:8000/mcp`
  once PostGIS is healthy. CI builds the image, starts the stack and runs an end-to-end
  test over HTTP against it.
- `marsad-check-depths`: compares `depth_at` with the depth control points of
  `data/demo/control_points.geojson` and writes a Markdown report (per-point differences,
  grid source and resolution, summary statistics, date and Marsad version) to stdout or a
  file (OP-26).
- `marsad-validate-passes`: measures predicted passes against ESA acquisition plans
  (KML) following the validation protocol, and writes the results table and report.
- Technical note on block 1 (draft until the validation results are in) and release
  procedure (`docs/technical-note.md`, `docs/releasing.md`).
- Live data check workflow: loaders, CelesTrak elements and SATCAT against the real
  services, by hand, weekly and on pull requests that change the download code.
- `marsad-load-bathymetry --remote` reads only the requested area from the remote GEBCO
  archive with HTTP range requests (falls back to the full download), and `--save-clip`
  keeps the clipped grid to reload it with `--file`.
- Database image `ghcr.io/fizioh/marsad-db:demo` with the GEBCO bathymetry of the
  demonstration area (not the Marine Regions zones, which their publisher asks not to
  redistribute), and `docker-compose.demo.yml` to use it.
- `marsad.images.search_images`: Sentinel-1 and Sentinel-2 images acquired over a bounding
  box and period, from the Copernicus Data Space Ecosystem STAC catalogue (metadata only)
  (OP-51).
- MCP tool `available_images`: Sentinel images acquired over a zone in a period, from the
  Copernicus Data Space STAC catalogue (OP-52).
- Release notes of v0.1.0 (`docs/release-notes/v0.1.0.md`).
- `server.json` and a manual **MCP registry** workflow to list the package in the official MCP
  registry, `uvx marsad` as a second name of `marsad-mcp`, and ready entries for the other
  directories (`docs/distribution.md`).
- First timing validation against the ESA acquisition plans, 14 to 28 December 2026: all 31 data
  takes predicted, 95th percentile of 33 s for a threshold of 30 s
  (`docs/validation/2026-12-pass-timing.md`, `validation/`).

### Changed

- The technical note covers Landsat, NISAR and VIIRS and the second monthly concordance.
- Pushing a version tag publishes the Docker images but no longer updates a server: run the
  **Deploy** workflow by hand for that.
- The bathymetry loader streams tiles with `COPY` (raster WKB) and creates the indexes
  after the import, instead of one `INSERT` per tile.
- Families (`sentinel-1`, `sentinel-2`) also leave out satellites that the CelesTrak
  satellite catalogue (SATCAT) reports nonoperational or decayed, in addition to the
  hard-coded end dates. The status is cached per satellite for 24 hours
  (`MARSAD_SATCAT_MAX_AGE_HOURS`), with one request per satellite and no retry; when
  SATCAT cannot be reached and nothing is cached, the end dates are used alone, with a
  warning. `next_passes` and `create_server` accept a `status_source` (#8).
- The lookups, and so the MCP server, connect as the read-only account instead of
  `POSTGRES_USER`. Set `MARSAD_READER_PASSWORD` in `.env`; for a database created before
  this change, add the account with
  `docker compose exec db bash /docker-entrypoint-initdb.d/30_marsad_reader.sh`.
- Development setup in the README: system packages for Debian/Ubuntu (including
  `libexpat1` for rasterio), port clashes and password generation, after a timed run on a
  clean container recorded in `docs/install-check.md`.
- The database health check connects over TCP, so it no longer reports the database as
  ready while the initialisation scripts are still running.

### Fixed

- `marsad-validate-passes` reads the footprints of the real Sentinel-1 plans (bare rings) and
  footprints that cross the antimeridian, and reads each moment from one plan only when
  successive plans overlap (validation protocol 1.1).
- Map: a point south of the equator or west of Greenwich is written with S and W instead of a
  minus sign before N and E.
- The README's relative links work on the PyPI page: they are made absolute at build time.
- `marsad-eval` run outside a clone of the repository says that it needs one instead of
  failing with a traceback, and the **Agent evaluation** workflow says when the
  `ANTHROPIC_API_KEY` secret is missing.
- The source distribution contains the evaluation suite and the demonstration area that its
  tests read.
- `marsad-load-bathymetry` downloads GEBCO_2026 from its CEDA address; the former
  bodc.ac.uk address answers 404 (#6).
- `depth_at` treats the outer east and south edges of a grid as inside it instead of
  returning `out_of_coverage`, and resolves points on pixel edges with a fixed rule (the
  pixel to the east or south, with a small tolerance for floating point edges) (#11).
- `maritime_zone_at` returns `zone_type="land"` instead of "high seas" for a point in no
  zone where the loaded bathymetry grid is at or above 0 m. Without bathymetry covering the
  point, land is still reported as "high seas" (#5).
- `next_passes` returns a pass already in progress at the start of the search, or still
  in progress at its end, with its real start and end instead of cutting it at the window
  edge, and flags it with the new `Pass.overlaps_window_edge` field (#10).
- The bathymetry loader tests are skipped instead of stopping test collection when rasterio
  is installed but cannot be loaded, and `marsad-load-bathymetry` then prints the import
  error and the system library to install (`libexpat1` on Debian/Ubuntu) instead of a
  generic message (#19).
- Satellite families (`sentinel-1`, `sentinel-2`) expand to the satellites in operation on
  the start date of the search instead of a fixed list: catalogue entries carry an optional
  last day of operations (`Satellite.operations_end`, replacing the `active` flag).
  Sentinel-2A leaves `sentinel-2` after 2026-12-31 and Sentinel-1A has left `sentinel-1`
  since 2026-06-30; both can still be requested by name or NORAD id (#8).
- `next_passes` accepts zones that cross the antimeridian, given as a MultiPolygon split at
  ±180° or as a polygon whose longitudes go past 180° (zone longitudes from -360° to 360°);
  both forms give the same passes, and footprints are returned split at the antimeridian.
  Zones spanning more than 180° of real longitude are still refused (#7).
- The Sentinel-1 IW swath uses the incidence angles at its near and far edges at the minimum
  orbit altitude (30.86° to 46.00°, SentiWiki) instead of the 29.1° to 46.0° envelope over
  the orbit: it is 250 km wide at 693 km, the nominal IW swath, instead of 274 km, and pass
  start and end times are no longer up to about 3 seconds too generous (#9).
- Map on a phone: the map, the timeline and the panel sit one under the other; the panels used
  to cover the area shown. On a wide screen the map is fitted beside them. The passes no longer
  wait for every background tile to load.
- Map: satellites that pass many times (VIIRS sees the whole area about four times a day) no
  longer add up to a veil that hides the sea.
- Map: the outlines of the catalogue images show with their list only, not over the passes.

[Unreleased]: https://github.com/Fizioh/marsad/compare/v0.1.0...HEAD
[0.1.0]: https://github.com/Fizioh/marsad/releases/tag/v0.1.0
