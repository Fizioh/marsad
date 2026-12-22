# Installation check

The README promises an installation in under 15 minutes. This page records a run of the
[development setup](../README.md#development-setup) on a clean machine, following only the
README, and what was changed in the README as a result. Run it again before each release.

## 2026-12-22, commit a75bfb2 (v0.1.0 preparation)

Shorter run, on the cloud sandbox itself (Linux x86_64, Python 3.13.18, Docker 29.10.1), not
in a fresh container, from a new clone.

| README step | Time | Result |
| --- | --- | --- |
| `docker compose up -d --wait db` (includes the PostGIS image if not cached) | 11.5 s | ok |
| `python -m venv .venv` | 2.2 s | ok |
| `pip install -e ".[dev]"` (no cache) | 10.8 s | ok |
| `pytest` with `MARSAD_REQUIRE_DB=1`, in three parallel parts | about 62 s | 482 passed, 6 skipped (HTTP end-to-end tests, which need the `mcp` and `api` services) |

The built wheel, installed alone in a clean environment, starts every command except
`marsad-api`, which needs the `api` extra. `marsad-eval` and the default input files of
`marsad-check-depths` and `marsad-validate-passes` need a clone of the repository.

Not checked in this run: the `mcp` and `api` images (built and tested by CI), loading the data
(done every Monday by the Live data check), macOS and Windows.

## 2026-12-13, commit 8eb91aa

### Environment

| | |
| --- | --- |
| Machine | Linux x86_64 (kernel 6.18), 4 CPUs, 15 GB RAM, cloud sandbox |
| Docker | Engine 29.9.3, Compose v5.7.1 |
| Clean machine | fresh containers from `python:3.13` (Debian, Python 3.13.18, git 2.47.3) and `python:3.13-slim` (no git); no pip cache |
| Docker for Compose | the host's Docker daemon, from a fresh clone in a bind-mounted folder |
| Network | through an egress proxy that intercepts TLS: `PIP_CERT` and `GIT_SSL_CAINFO` pointed at its CA (not needed on a normal machine) |

Only `POSTGRES_PORT` and `MARSAD_MCP_PORT` were changed in `.env` (to 5436 and 8036),
because other databases were running on the same host.

### Measured times (`python:3.13`)

| README step | Time | Result |
| --- | --- | --- |
| `git clone`, then checkout of the branch under test | 0.4 s | ok |
| `python -m venv .venv` | 3.1 s | ok |
| `pip install -e ".[dev]"` (no cache, wheels only) | 17.2 s | ok |
| `pre-commit install` | 0.2 s | ok |
| `cp .env.example .env`, set the two passwords | - | ok |
| `docker compose up -d --wait` (`db` and `mcp` healthy, image already pulled and built) | 11.6 s | ok |
| Building the `mcp` image from scratch (`docker build --no-cache`) | 26.4 s | ok, 379 MB on disk |
| `ruff check .`, `ruff format --check .` | < 0.1 s | ok |
| `pytest` with `MARSAD_REQUIRE_DB=1` | 15.7 s | 207 passed, 2 skipped (HTTP end-to-end tests, which need `MARSAD_MCP_URL`) |
| **Total, commands only** | **about 50 s, plus 26 s for the image build** | |

Image downloads come on top: `python:3.13-slim` (45 MB compressed) for the server image
and `postgis/postgis:17-3.5` for the database, typically one to three minutes on a home
connection. The whole setup stays well under the 15-minute goal.

### Findings and fixes

1. **`python:3.13-slim` has no git.** `git clone` and `pre-commit install` fail there. Git
   is a listed requirement; the README now gives the Debian/Ubuntu packages to install.
2. **The rasterio wheel needs `libexpat.so.1`**, which `python:3.13-slim` (Debian trixie)
   lacks. `pip install` succeeds, but `pytest` stops with two collection errors
   (`ImportError: libexpat.so.1`) in the bathymetry loader tests, and
   `marsad-load-bathymetry` cannot start. With that one library added, all 207 tests pass
   on the slim image. The README now lists `libexpat1`.
3. **`python` and `venv` on Debian/Ubuntu.** The system Python is `python3` and needs
   `python3-venv`. The README now says so.
4. **Port clashes.** A local PostgreSQL on 5432 makes `docker compose up` fail. The README
   now points at `POSTGRES_PORT` and `MARSAD_MCP_PORT`.
5. **Passwords.** The README now says to pick two different values, with a command to
   generate them. The database init script refuses to create the read-only account
   when `MARSAD_READER_PASSWORD` is empty.

### Not checked

- **Loading the data** (`marsad-load-bathymetry`, `marsad-load-zones`): the sandbox cannot
  reach GEBCO or Marine Regions, so these steps were skipped. The loaders are covered by
  end-to-end tests with mocked downloads.
- macOS and Windows (Docker Desktop).
