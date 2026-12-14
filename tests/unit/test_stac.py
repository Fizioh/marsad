"""STAC image search against a mocked catalogue."""

import json
from datetime import UTC, datetime

import httpx
import pytest

from marsad.images import CatalogueError, search_images, stac
from marsad.images.stac import parse_item


@pytest.fixture(autouse=True)
def _no_pacing(monkeypatch):
    monkeypatch.setattr(stac, "MIN_INTERVAL", 0.0)
    monkeypatch.setattr(stac, "_last_request", float("-inf"))


START = datetime(2026, 12, 1, tzinfo=UTC)
END = datetime(2026, 12, 8, tzinfo=UTC)
BBOX = (54.0, 22.0, 60.0, 27.0)


def _item(n: int, *, collection="sentinel-2-l2a", platform="sentinel-2b", cloud=10.0):
    props = {
        "datetime": f"2026-12-0{n}T06:52:{n:02d}.024Z",
        "platform": platform,
        "sat:orbit_state": "descending",
        "sat:relative_orbit": 120 + n,
    }
    if cloud is not None:
        props["eo:cloud_cover"] = cloud
    return {
        "type": "Feature",
        "id": f"S2B_{n}",
        "collection": collection,
        "geometry": {"type": "Polygon", "coordinates": [[[55, 23], [56, 23], [56, 24], [55, 23]]]},
        "properties": props,
        "links": [{"rel": "self", "href": f"https://stac.test/items/S2B_{n}"}],
    }


def _client(pages, seen):
    def handler(request: httpx.Request) -> httpx.Response:
        seen.append((request.method, str(request.url), request.content))
        return httpx.Response(200, json=pages[len(seen) - 1])

    return httpx.Client(transport=httpx.MockTransport(handler))


def test_search_sends_the_query_and_follows_next_links():
    pages = [
        {
            "features": [_item(3), _item(1)],
            "links": [
                {
                    "rel": "next",
                    "href": "https://stac.test/search",
                    "method": "POST",
                    "body": {"token": "abc"},
                    "merge": True,
                }
            ],
        },
        {
            "features": [_item(2, collection="sentinel-1-grd", platform="sentinel-1c", cloud=None)],
            "links": [],
        },
    ]
    seen = []
    images = search_images(BBOX, START, END, root="https://stac.test", client=_client(pages, seen))
    assert [i.id for i in images] == ["S2B_1", "S2B_2", "S2B_3"]
    first = json.loads(seen[0][2])
    assert seen[0][:2] == ("POST", "https://stac.test/search")
    assert first["collections"] == ["sentinel-1-grd", "sentinel-2-l2a"]
    assert first["bbox"] == list(BBOX)
    assert first["datetime"] == "2026-12-01T00:00:00Z/2026-12-08T00:00:00Z"
    second = json.loads(seen[1][2])
    assert second["token"] == "abc" and second["bbox"] == list(BBOX)
    radar = images[1]
    assert radar.satellite == "SENTINEL-1C" and radar.cloud_cover is None


def test_search_stops_at_the_limit():
    page = {
        "features": [_item(1), _item(2)],
        "links": [{"rel": "next", "href": "https://stac.test/next"}],
    }
    seen = []
    images = search_images(
        BBOX, START, END, limit=2, root="https://stac.test", client=_client([page, page], seen)
    )
    assert len(images) == 2 and len(seen) == 1


def test_cloud_filter_keeps_radar():
    page = {
        "features": [
            _item(1, cloud=80.0),
            _item(2, cloud=5.0),
            _item(3, collection="sentinel-1-grd", cloud=None),
        ],
        "links": [],
    }
    images = search_images(
        BBOX, START, END, max_cloud_cover=20, root="https://stac.test", client=_client([page], [])
    )
    assert [i.id for i in images] == ["S2B_2", "S2B_3"]


def test_parse_item_reads_the_metadata():
    image = parse_item(_item(4))
    assert image.satellite == "SENTINEL-2B"
    assert image.orbit_direction == "descending"
    assert image.relative_orbit == 124
    assert image.cloud_cover == 10.0
    assert image.acquired == datetime(2026, 12, 4, 6, 52, 4, 24000, tzinfo=UTC)
    assert image.url == "https://stac.test/items/S2B_4"


def test_catalogue_errors_are_reported():
    client = httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(503)))
    with pytest.raises(CatalogueError, match="STAC search failed"):
        search_images(BBOX, START, END, root="https://stac.test", client=client)


@pytest.mark.parametrize(
    ("kwargs", "message"),
    [
        ({"bbox": (60, 22, 54, 27)}, "bbox"),
        ({"end": START}, "after"),
        ({"collections": ["sentinel-3"]}, "unknown collection"),
        ({"limit": 0}, "limit"),
    ],
)
def test_invalid_queries_are_rejected(kwargs, message):
    args = {"bbox": BBOX, "start": START, "end": END} | kwargs
    with pytest.raises(ValueError, match=message):
        search_images(
            **args,
            client=httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(500))),
        )


def test_rate_limit_is_reported_without_retrying():
    seen = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(429)

    client = httpx.Client(transport=httpx.MockTransport(handler))
    with pytest.raises(CatalogueError, match="too many requests"):
        search_images(BBOX, START, END, root="https://stac.test", client=client)
    assert len(seen) == 1


def test_requests_are_spaced(monkeypatch):
    clock = {"now": 100.0}
    sleeps = []

    def sleep(seconds):
        sleeps.append(seconds)
        clock["now"] += seconds

    monkeypatch.setattr(stac, "MIN_INTERVAL", 0.5)
    monkeypatch.setattr(stac.time, "monotonic", lambda: clock["now"])
    monkeypatch.setattr(stac.time, "sleep", sleep)
    pages = [
        {"features": [_item(1)], "links": [{"rel": "next", "href": "https://stac.test/p2"}]},
        {"features": [_item(2)], "links": []},
    ]
    search_images(BBOX, START, END, root="https://stac.test", client=_client(pages, []))
    assert sleeps == [0.5]


def _landsat_item(row="043", platform="LANDSAT_9"):
    """A Landsat Collection 2 level 2 item, as served by USGS LandsatLook (trimmed)."""
    scene = f"LC09_L2SR_161{row}_20261212_20261213_02_T1_SR"
    return {
        "type": "Feature",
        "id": scene,
        "collection": "landsat-c2l2-sr",
        "geometry": {
            "type": "Polygon",
            "coordinates": [[[56, 24], [58, 24], [58, 26], [56, 26], [56, 24]]],
        },
        "properties": {
            "datetime": "2026-12-12T06:52:58.369661Z",
            "eo:cloud_cover": 3.21,
            "platform": platform,
            "instruments": ["OLI", "TIRS"],
            "view:off_nadir": 0,
            "landsat:wrs_type": "2",
            "landsat:wrs_path": "161",
            "landsat:wrs_row": row,
            "landsat:collection_category": "T1",
        },
        "links": [
            {
                "rel": "self",
                "href": "https://landsatlook.usgs.gov/stac-server/collections/"
                f"landsat-c2l2-sr/items/{scene}",
            }
        ],
    }


def test_parse_landsat_item():
    image = parse_item(_landsat_item())
    assert image.satellite == "LANDSAT-9"
    assert image.collection == "landsat-c2l2-sr"
    assert image.orbit_direction == "descending"
    assert image.relative_orbit == 161
    assert image.cloud_cover == pytest.approx(3.21)
    assert image.acquired == datetime(2026, 12, 12, 6, 52, 58, 369661, tzinfo=UTC)
    assert image.url.startswith("https://landsatlook.usgs.gov/")


@pytest.mark.parametrize(
    ("row", "direction"),
    [("001", "descending"), ("122", "descending"), ("123", "ascending"), ("200", "ascending")],
)
def test_landsat_orbit_direction_from_the_wrs_row(row, direction):
    assert parse_item(_landsat_item(row=row)).orbit_direction == direction


def test_landsat_is_searched_in_the_usgs_catalogue():
    seen = []
    pages = [{"features": [_landsat_item()], "links": []}]
    images = search_images(
        BBOX,
        START,
        END,
        ["landsat"],
        root="https://cdse.test",
        usgs_root="https://usgs.test",
        client=_client(pages, seen),
    )
    assert [i.satellite for i in images] == ["LANDSAT-9"]
    ((method, url, content),) = seen
    assert (method, url) == ("POST", "https://usgs.test/search")
    assert json.loads(content)["collections"] == ["landsat-c2l2-sr"]


def test_sentinel_and_landsat_are_searched_in_their_own_catalogues():
    seen = []
    pages = [{"features": [_item(1)], "links": []}, {"features": [_landsat_item()], "links": []}]
    images = search_images(
        BBOX,
        START,
        datetime(2026, 12, 14, tzinfo=UTC),
        ["sentinel-2", "landsat"],
        root="https://cdse.test",
        usgs_root="https://usgs.test",
        client=_client(pages, seen),
    )
    assert [url for _, url, _ in seen] == ["https://cdse.test/search", "https://usgs.test/search"]
    assert [json.loads(c)["collections"] for _, _, c in seen] == [
        ["sentinel-2-l2a"],
        ["landsat-c2l2-sr"],
    ]
    assert [i.satellite for i in images] == ["SENTINEL-2B", "LANDSAT-9"]


def test_catalogue_errors_name_the_catalogue():
    client = httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(429)))
    with pytest.raises(CatalogueError, match="USGS LandsatLook"):
        search_images(BBOX, START, END, ["landsat"], usgs_root="https://usgs.test", client=client)
