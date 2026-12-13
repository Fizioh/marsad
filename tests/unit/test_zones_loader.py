"""Marine Regions loader: WFS request, parsing and the CLI (HTTP is mocked)."""

import json

import httpx
import pytest

from marsad.config import BBox
from marsad.loaders import zones as loader
from marsad.loaders._http import make_client
from zone_samples import EEZ_A, EEZ_JOINT, collection, feature, square

BBOX = BBox(10, 10, 13, 12)


def test_wfs_params_use_lon_lat_bbox_and_geojson() -> None:
    params = loader.wfs_params("MarineRegions:eez", BBox(54.0, 22.0, 60.0, 27.0))
    assert params["typeName"] == "MarineRegions:eez"
    assert params["version"] == "1.0.0"
    assert params["outputFormat"] == "application/json"
    assert params["bbox"] == "54.0,22.0,60.0,27.0"
    assert params["srsName"] == "EPSG:4326"


def test_layers_cover_both_zone_types() -> None:
    assert loader.LAYERS == {
        "eez": "MarineRegions:eez",
        "territorial_sea": "MarineRegions:eez_12nm",
    }


def test_parse_zone_reads_uppercase_attributes() -> None:
    zone = loader.parse_zone(EEZ_A, "eez")
    assert zone is not None
    assert zone.name == "Atlantis Exclusive Economic Zone"
    assert zone.sovereign == "Atlantis"
    assert zone.mrgid == 1001
    assert zone.pol_type == "200NM"
    assert zone.geometry["type"] == "Polygon"


def test_parse_zone_joins_several_sovereigns() -> None:
    zone = loader.parse_zone(EEZ_JOINT, "eez")
    assert zone.sovereign == "Atlantis / Lemuria"
    assert zone.territory == "Atlantis / Lemuria"
    assert zone.mrgid == 1002


def test_parse_zone_handles_missing_data() -> None:
    assert loader.parse_zone(feature(None, geoname="x"), "eez") is None
    zone = loader.parse_zone(feature(square(0, 0, 1, 1)), "territorial_sea")
    assert (zone.name, zone.sovereign, zone.mrgid) == ("unnamed zone", None, None)


def test_parse_feature_collection_rejects_service_exception() -> None:
    xml = '<?xml version="1.0" ?><ServiceExceptionReport>Unknown type</ServiceExceptionReport>'
    with pytest.raises(loader.WFSError, match="did not return JSON"):
        loader.parse_feature_collection(xml)
    with pytest.raises(loader.WFSError, match="FeatureCollection"):
        loader.parse_feature_collection('{"type": "Feature"}')
    assert loader.parse_feature_collection('{"type": "FeatureCollection"}') == []


def test_fetch_layer_requests_the_wfs_and_caches(tmp_path) -> None:
    seen = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request.url)
        return httpx.Response(200, json=collection(EEZ_A, EEZ_JOINT))

    cache = tmp_path / "eez.json"
    with make_client(httpx.MockTransport(handler)) as client:
        features = loader.fetch_layer(client, "MarineRegions:eez", BBOX, cache)
        again = loader.fetch_layer(client, "MarineRegions:eez", BBOX, cache)
    assert len(features) == 2 and again == features
    assert len(seen) == 1
    url = seen[0]
    assert url.host == "geo.vliz.be"
    assert url.params["request"] == "GetFeature"
    assert url.params["bbox"] == "10,10,13,12"


def test_fetch_layer_drops_error_pages_from_the_cache(tmp_path) -> None:
    transport = httpx.MockTransport(
        lambda request: httpx.Response(200, text="<ServiceExceptionReport/>")
    )
    cache = tmp_path / "eez.json"
    with make_client(transport) as client, pytest.raises(loader.WFSError):
        loader.fetch_layer(client, "MarineRegions:eez", BBOX, cache)
    assert not cache.exists()


def test_fetch_layer_raises_on_http_error(tmp_path) -> None:
    transport = httpx.MockTransport(lambda request: httpx.Response(503))
    with make_client(transport) as client, pytest.raises(httpx.HTTPStatusError):
        loader.fetch_layer(client, "MarineRegions:eez", BBOX, tmp_path / "x.json")


def test_main_fetches_each_layer_and_loads_it(monkeypatch, tmp_path) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        layer = request.url.params["typeName"]
        body = collection(EEZ_A) if layer == "MarineRegions:eez" else collection()
        return httpx.Response(200, content=json.dumps(body))

    calls = []

    class FakeConn:
        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

    def fake_load(conn, items, source, zone_type, bbox):
        calls.append((source, zone_type, [z.name for z in items], tuple(bbox)))
        return len(items)

    monkeypatch.setattr(loader.db, "connect", lambda: FakeConn())
    monkeypatch.setattr(loader, "load_zones", fake_load)
    code = loader.main(
        ["--data-dir", str(tmp_path), "--bbox", "10", "10", "13", "12"],
        transport=httpx.MockTransport(handler),
    )
    assert code == 0
    assert calls == [
        ("MarineRegions:eez", "eez", ["Atlantis Exclusive Economic Zone"], (10, 10, 13, 12)),
        ("MarineRegions:eez_12nm", "territorial_sea", [], (10, 10, 13, 12)),
    ]
    assert sorted(p.name for p in (tmp_path / "marineregions").iterdir()) == [
        "eez_10_10_13_12.json",
        "eez_12nm_10_10_13_12.json",
    ]
