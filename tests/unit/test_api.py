"""The HTTP API, called in-process through FastAPI's test client."""

import pytest

pytest.importorskip("fastapi", exc_type=ImportError)

from fastapi.testclient import TestClient  # noqa: E402

from marsad import api as api_module  # noqa: E402
from marsad.api import create_app  # noqa: E402
from marsad.images import CatalogueError, Image  # noqa: E402
from marsad.models import DataNotLoadedError  # noqa: E402

from .conftest import DEMO_ZONE, T0  # noqa: E402


@pytest.fixture(scope="module")
def client(tle_source):
    return TestClient(create_app(tle_source=tle_source))


def test_health_needs_no_database(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_openapi_lists_the_endpoints(client):
    paths = client.get("/openapi.json").json()["paths"]
    assert set(paths) == {
        "/health",
        "/v1/depth",
        "/v1/zone",
        "/v1/passes",
        "/v1/images",
        "/v1/tracks",
        "/v1/acquisitions",
    }
    assert set(paths["/v1/passes"]) == {"post"}


def test_passes_are_sorted_and_structured(client):
    response = client.post(
        "/v1/passes",
        json={"zone": DEMO_ZONE, "satellites": ["sentinel-2"], "start": T0.isoformat()},
    )
    assert response.status_code == 200
    passes = response.json()
    assert passes
    assert [p["start"] for p in passes] == sorted(p["start"] for p in passes)
    assert {p["sensor"] for p in passes} == {"s2-msi"}


@pytest.mark.parametrize(
    ("body", "status", "message"),
    [
        ({"zone": DEMO_ZONE, "satellites": ["sentinel-3a"]}, 422, "sentinel-3a"),
        (
            {"zone": {"type": "Polygon", "coordinates": [[[0, 0], [20, 0], [20, 20], [0, 0]]]}},
            422,
            "square degrees",
        ),
        ({"zone": DEMO_ZONE, "horizon_days": 99}, 422, "horizon_days"),
    ],
)
def test_bad_pass_queries_are_client_errors(client, body, status, message):
    response = client.post("/v1/passes", json=body)
    assert response.status_code == status
    assert message in str(response.json()["detail"])


@pytest.mark.parametrize("path", ["/v1/depth", "/v1/zone"])
def test_point_lookups_check_coordinates(client, path):
    response = client.get(path, params={"lon": 200, "lat": 25})
    assert response.status_code == 422


@pytest.mark.parametrize("path", ["/v1/depth", "/v1/zone"])
def test_unreachable_database_is_a_503(client, path, monkeypatch):
    monkeypatch.setenv("POSTGRES_HOST", "127.0.0.1")
    monkeypatch.setenv("POSTGRES_PORT", "9")  # discard port: nothing listens there
    response = client.get(path, params={"lon": 56.5, "lat": 25.5})
    assert response.status_code == 503
    assert "unreachable" in response.json()["detail"]


def test_missing_data_is_a_503(client, monkeypatch):
    def not_loaded(lon, lat):
        raise DataNotLoadedError("no bathymetry is loaded; run marsad-load-bathymetry")

    monkeypatch.setattr(api_module, "depth_at", not_loaded)
    response = client.get("/v1/depth", params={"lon": 56.5, "lat": 25.5})
    assert response.status_code == 503
    assert "marsad-load-bathymetry" in response.json()["detail"]


def test_depth_returns_the_lookup(client, monkeypatch):
    from marsad.bathymetry import DepthResult

    seen = []

    def fake(lon, lat):
        seen.append((lon, lat))
        return DepthResult.model_validate(
            {
                "longitude": lon,
                "latitude": lat,
                "status": "sea",
                "depth_m": 88.0,
                "source": "GEBCO_2026",
            }
        )

    monkeypatch.setattr(api_module, "depth_at", fake)
    response = client.get("/v1/depth", params={"lon": 56.5, "lat": 25.5})
    assert response.status_code == 200, response.text
    assert response.json()["depth_m"] == 88.0
    assert seen == [(56.5, 25.5)]


def _image(n, lon):
    return Image(
        id=f"IMG_{n}",
        collection="sentinel-2-l2a",
        satellite="SENTINEL-2B",
        acquired=f"2026-12-0{n}T06:52:00Z",
        footprint={
            "type": "Polygon",
            "coordinates": [[[lon, 23], [lon + 1, 23], [lon + 1, 24], [lon, 24], [lon, 23]]],
        },
        url=f"https://stac.test/items/IMG_{n}",
    )


def test_images_are_filtered_to_the_zone(tle_source):
    def search(bbox, start, end, collections, *, limit, max_cloud_cover):
        return [_image(1, 55), _image(3, 56), _image(2, 80)]

    client = TestClient(create_app(tle_source=tle_source, image_source=search))
    response = client.post(
        "/v1/images",
        json={"zone": DEMO_ZONE, "start": "2026-12-01T00:00:00Z", "end": "2026-12-08T00:00:00Z"},
    )
    assert response.status_code == 200
    assert [i["id"] for i in response.json()] == ["IMG_3", "IMG_1"]


def test_catalogue_failure_is_a_502(tle_source):
    def search(*args, **kwargs):
        raise CatalogueError("STAC search failed: 503")

    client = TestClient(create_app(tle_source=tle_source, image_source=search))
    response = client.post("/v1/images", json={"zone": DEMO_ZONE})
    assert response.status_code == 502


def test_cors_is_off_unless_configured(tle_source):
    closed = TestClient(create_app(tle_source=tle_source, cors_origins=[]))
    opened = TestClient(create_app(tle_source=tle_source, cors_origins=["http://localhost:5173"]))
    headers = {"Origin": "http://localhost:5173"}
    assert "access-control-allow-origin" not in closed.get("/health", headers=headers).headers
    allowed = opened.get("/health", headers=headers).headers
    assert allowed["access-control-allow-origin"] == "http://localhost:5173"


def test_tracks_are_geojson_per_satellite(client):
    response = client.get(
        "/v1/tracks",
        params={"satellites": ["SENTINEL-2B", "S1C"], "start": T0.isoformat(), "hours": 24},
    )
    assert response.status_code == 200, response.text
    collection = response.json()
    assert collection["type"] == "FeatureCollection"
    names = [f["properties"]["satellite"] for f in collection["features"]]
    assert sorted(names) == ["SENTINEL-1C", "SENTINEL-2B"]
    for feature in collection["features"]:
        geometry = feature["geometry"]
        # 24 h of a sun-synchronous orbit crosses the antimeridian many times.
        assert geometry["type"] == "MultiLineString"
        for part in geometry["coordinates"]:
            assert all(-180 <= lon <= 180 and -90 <= lat <= 90 for lon, lat in part)


def test_tracks_refuse_long_periods(client):
    response = client.get("/v1/tracks", params={"satellites": "S2B", "hours": 72})
    assert response.status_code == 422


def test_passes_can_include_footprints(client):
    response = client.post(
        "/v1/passes",
        json={
            "zone": DEMO_ZONE,
            "satellites": ["sentinel-2"],
            "start": T0.isoformat(),
            "include_footprint": True,
        },
    )
    assert response.status_code == 200
    passes = response.json()
    assert passes and all(p["footprint"]["type"] in {"Polygon", "MultiPolygon"} for p in passes)


def test_acquisitions_pair_past_passes_with_images(tle_source):
    from datetime import timedelta

    seen = []

    def search(bbox, start, end, collections, *, limit, max_cloud_cover):
        seen.append(collections)
        return []

    client = TestClient(create_app(tle_source=tle_source, image_source=search))
    start = T0 - timedelta(days=40)
    response = client.post(
        "/v1/acquisitions",
        json={
            "zone": DEMO_ZONE,
            "start": start.isoformat(),
            "end": (start + timedelta(days=10)).isoformat(),
            "satellites": ["S2B"],
        },
    )
    assert response.status_code == 200, response.text
    results = response.json()
    assert results
    assert {r["status"] for r in results} == {"no_image"}
    assert results[0]["pass"]["satellite"] == "SENTINEL-2B"
    assert seen == [["sentinel-2"]]


def test_landsat_images_and_tracks(tle_source):
    seen = []

    def search(bbox, start, end, collections, *, limit, max_cloud_cover):
        seen.append(list(collections))
        return []

    client = TestClient(create_app(tle_source=tle_source, image_source=search))
    response = client.post(
        "/v1/images",
        json={
            "zone": DEMO_ZONE,
            "collections": ["sentinel-1", "sentinel-2", "landsat", "nisar", "viirs"],
        },
    )
    assert response.status_code == 200, response.text
    assert seen == [["sentinel-1", "sentinel-2", "landsat", "nisar", "viirs"]]
    tracks = client.get(
        "/v1/tracks", params={"satellites": "landsat", "start": T0.isoformat(), "hours": 2}
    )
    assert tracks.status_code == 200, tracks.text
    features = tracks.json()["features"]
    assert {f["properties"]["satellite"] for f in features} == {"LANDSAT-8", "LANDSAT-9"}
    assert {f["properties"]["sensor"] for f in features} == {"landsat-oli"}


def test_acquisitions_refuse_future_periods(client):
    response = client.post(
        "/v1/acquisitions",
        json={
            "zone": DEMO_ZONE,
            "start": "2100-01-01T00:00:00Z",
            "end": "2100-01-02T00:00:00Z",
        },
    )
    assert response.status_code == 422
    assert "past" in response.json()["detail"]
