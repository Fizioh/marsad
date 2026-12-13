"""Call the ``api`` service of Docker Compose over HTTP, like a browser or a script.

Runs only when ``MARSAD_API_URL`` is set, for example after ``docker compose up -d --wait``:

    MARSAD_API_URL=http://127.0.0.1:8080 pytest -m e2e

The database of a fresh Compose stack has no data loaded, so the lookups must answer that
the data is missing (503 with the loader to run): proof that the container reached
PostGIS with the read-only account.
"""

import os

import httpx
import pytest

pytestmark = pytest.mark.e2e

URL = os.getenv("MARSAD_API_URL")


@pytest.fixture
def api():
    if not URL:
        pytest.skip("MARSAD_API_URL is not set (start the stack with docker compose up)")
    with httpx.Client(base_url=URL, timeout=30) as client:
        yield client


def test_api_answers_and_documents_itself(api):
    assert api.get("/health").json()["status"] == "ok"
    paths = api.get("/openapi.json").json()["paths"]
    assert {"/v1/depth", "/v1/zone", "/v1/passes", "/v1/images"} <= set(paths)


@pytest.mark.parametrize("path", ["/v1/depth", "/v1/zone"])
def test_api_reaches_the_database(api, path):
    response = api.get(path, params={"lon": 56.5, "lat": 25.5})
    detail = response.text
    assert "unreachable" not in detail, detail
    if response.status_code != 200:
        assert response.status_code == 503, detail
        assert "run marsad-load-" in detail, detail


def test_api_refuses_out_of_bounds_requests(api):
    assert api.get("/v1/depth", params={"lon": 200, "lat": 0}).status_code == 422
    response = api.post(
        "/v1/passes",
        json={"zone": {"type": "Polygon", "coordinates": [[[0, 0], [20, 0], [20, 20], [0, 0]]]}},
    )
    assert response.status_code == 422
    assert "limit is 100" in response.json()["detail"]
