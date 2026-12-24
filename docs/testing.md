# Tests

What is tested, where, and how to run it.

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
