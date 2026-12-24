"""Past passes paired with the catalogue images taken during them."""

from datetime import UTC, datetime, timedelta

import pytest

from marsad.acquisitions import check_passes, family, match
from marsad.images import Image
from marsad.passes import InvalidZoneError, Pass

from .conftest import DEMO_ZONE, T0
from .test_next_passes import _all_operational

NOW = datetime(2026, 12, 13, 12, tzinfo=UTC)


def _pass(start: datetime, satellite="SENTINEL-2B") -> Pass:
    return Pass(
        satellite=satellite,
        norad_id=42063,
        sensor="s2-msi",
        start=start,
        end=start + timedelta(seconds=90),
        max_elevation_deg=80,
        orbit_direction="descending",
    )


def _image(acquired: datetime, satellite="SENTINEL-2B", n=1) -> Image:
    return Image(id=f"IMG_{n}", collection="sentinel-2-l2a", satellite=satellite, acquired=acquired)


def test_a_pass_with_an_image_of_the_same_satellite_is_found():
    t = datetime(2026, 12, 10, 6, 52, tzinfo=UTC)
    (result,) = match([_pass(t)], [_image(t + timedelta(seconds=30))], NOW)
    assert result.status == "image_found"
    assert result.image_ids == ["IMG_1"]


@pytest.mark.parametrize(
    "image",
    [
        _image(datetime(2026, 12, 10, 7, 30, tzinfo=UTC)),  # another time
        _image(datetime(2026, 12, 10, 6, 52, 30, tzinfo=UTC), satellite="SENTINEL-2C"),
    ],
)
def test_other_images_do_not_count(image):
    (result,) = match([_pass(datetime(2026, 12, 10, 6, 52, tzinfo=UTC))], [image], NOW)
    assert result.status == "no_image"
    assert result.image_ids == []


def test_sentinel_2_tiles_carry_the_datatake_start():
    t = datetime(2026, 12, 10, 6, 52, tzinfo=UTC)
    (result,) = match([_pass(t)], [_image(t - timedelta(minutes=25))], NOW)
    assert result.status == "image_found"


def test_recent_passes_may_not_be_published_yet():
    (result,) = match([_pass(NOW - timedelta(hours=5))], [], NOW)
    assert result.status == "not_yet_published"


def test_serialised_with_the_pass_key():
    (result,) = match([_pass(NOW - timedelta(days=5))], [], NOW)
    assert set(result.model_dump(by_alias=True)) == {"pass", "status", "image_ids"}


def test_check_passes_pairs_predicted_passes_with_images(tle_source):
    start, end = T0, T0 + timedelta(days=3)
    calls = []

    def search(bbox, begin, stop, collections, *, limit, max_cloud_cover):
        calls.append((begin, stop, list(collections), limit))
        return []

    results = check_passes(
        DEMO_ZONE,
        start,
        end,
        ["sentinel-2"],
        now=end + timedelta(days=10),
        tle_source=tle_source,
        status_source=_all_operational,
        image_source=search,
    )
    assert results
    assert {r.status for r in results} == {"no_image"}
    assert all(start < r.passage.end and r.passage.start < end for r in results)
    ((begin, stop, collections, limit),) = calls
    assert begin < start and stop > end
    assert collections == ["sentinel-2"]
    assert limit == 1000


def test_long_periods_are_split_into_pass_searches(tle_source):
    results = check_passes(
        DEMO_ZONE,
        T0,
        T0 + timedelta(days=20),
        ["S2B"],
        now=T0 + timedelta(days=40),
        tle_source=tle_source,
        image_source=lambda *a, **k: [],
    )
    starts = [r.passage.start for r in results]
    assert starts == sorted(starts)
    assert len(starts) == len(set(starts)), "a pass on the chunk boundary is listed once"
    assert starts[-1] > T0 + timedelta(days=16)


@pytest.mark.parametrize(
    ("start", "end", "message"),
    [
        (T0, T0, "after start"),
        (T0, T0 + timedelta(days=31), "longer than 30 days"),
        (NOW - timedelta(days=1), NOW + timedelta(days=1), "in the past"),
    ],
)
def test_bad_periods_are_refused(tle_source, start, end, message):
    now = NOW if "past" in message else T0 + timedelta(days=60)
    with pytest.raises(InvalidZoneError, match=message):
        check_passes(DEMO_ZONE, start, end, now=now, tle_source=tle_source)


@pytest.mark.parametrize(
    ("sensor", "expected"),
    [
        ("s1-iw", "sentinel-1"),
        ("s2-msi", "sentinel-2"),
        ("landsat-oli", "landsat"),
        ("nisar-lsar", "nisar"),
        ("viirs", "viirs"),
    ],
)
def test_family_of_a_sensor(sensor, expected):
    assert family(sensor) == expected


def test_a_landsat_pass_is_paired_with_its_scene():
    start = datetime(2026, 12, 12, 6, 52, 12, tzinfo=UTC)
    landsat = _pass(start, "LANDSAT-9").model_copy(
        update={"norad_id": 49260, "sensor": "landsat-oli"}
    )
    scene = Image(
        id="LC09_L2SR_161043_20261212_20261213_02_T1_SR",
        collection="landsat-c2l2-sr",
        satellite="LANDSAT-9",
        acquired=datetime(2026, 12, 12, 6, 52, 58, tzinfo=UTC),
    )
    other = _image(start, "LANDSAT-8", n=2)
    (result,) = match([landsat], [scene, other], NOW)
    assert result.status == "image_found"
    assert result.image_ids == [scene.id]


def test_check_passes_searches_the_landsat_catalogue(tle_source):
    seen = []

    def image_source(bbox, start, end, collections, **kwargs):
        seen.append(list(collections))
        return []

    results = check_passes(
        DEMO_ZONE,
        T0 - timedelta(days=3),
        T0,
        ["landsat"],
        now=NOW,
        tle_source=tle_source,
        status_source=_all_operational,
        image_source=image_source,
    )
    assert results
    assert {r.passage.sensor for r in results} == {"landsat-oli"}
    assert seen == [["landsat"]]


def test_nisar_frames_are_published_weeks_later():
    start = NOW - timedelta(days=20)
    nisar = _pass(start, "NISAR").model_copy(update={"norad_id": 65053, "sensor": "nisar-lsar"})
    sentinel = _pass(start)
    results = match([nisar, sentinel], [], NOW)
    assert [r.status for r in results] == ["not_yet_published", "no_image"]


def test_each_family_is_searched_on_its_own(tle_source):
    seen = []

    def image_source(bbox, start, end, collections, **kwargs):
        seen.append(list(collections))
        return []

    check_passes(
        DEMO_ZONE,
        T0 - timedelta(days=2),
        T0,
        ["sentinel-1", "viirs"],
        now=NOW,
        tle_source=tle_source,
        status_source=_all_operational,
        image_source=image_source,
    )
    assert seen == [["sentinel-1"], ["viirs"]]


def test_every_image_is_found_beyond_the_limit_of_one_search(tle_source, monkeypatch):
    monkeypatch.setattr("marsad.acquisitions.MAX_PAGES", 1)
    monkeypatch.setattr("marsad.acquisitions.PAGE_SIZE", 3)
    start, end = T0, T0 + timedelta(days=5)
    arguments = {
        "now": end + timedelta(days=10),
        "tle_source": tle_source,
        "status_source": _all_operational,
    }
    passes = check_passes(
        DEMO_ZONE, start, end, ["sentinel-2"], image_source=lambda *a, **k: [], **arguments
    )
    # Two tiles for each pass, with the same time, as in a real catalogue.
    catalogue = [
        _image(p.passage.start, p.passage.satellite, f"{i}_{tile}")
        for i, p in enumerate(passes)
        for tile in "AB"
    ]
    assert len(catalogue) > 6
    searches = []

    def image_source(bbox, begin, stop, collections, *, limit, max_cloud_cover):
        searches.append(stop)
        found = [i for i in catalogue if begin <= i.acquired <= stop]
        return sorted(found, key=lambda i: i.acquired)[-limit:]

    results = check_passes(
        DEMO_ZONE, start, end, ["sentinel-2"], image_source=image_source, **arguments
    )
    assert {r.status for r in results} == {"image_found"}
    assert all(len(r.image_ids) == 2 for r in results)
    assert len(searches) > 2
