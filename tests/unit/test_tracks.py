"""Ground tracks as GeoJSON for the map."""

from datetime import datetime

import pytest

from marsad.passes import ground_tracks

from .conftest import T0


def test_one_feature_per_satellite_with_its_properties(tle_source):
    collection = ground_tracks(["S2B"], T0, 2, tle_source=tle_source)
    (feature,) = collection["features"]
    props = feature["properties"]
    assert props["satellite"] == "SENTINEL-2B"
    assert props["sensor"] == "s2-msi"
    assert props["step_seconds"] == 60
    assert props["start"] == T0.isoformat()
    # 2 h at 60 s steps: 121 points, plus the points added on the antimeridian.
    parts = (
        [feature["geometry"]["coordinates"]]
        if feature["geometry"]["type"] == "LineString"
        else feature["geometry"]["coordinates"]
    )
    assert sum(len(p) for p in parts) >= 121


def test_families_expand_to_their_members(tle_source):
    from .test_next_passes import _all_operational

    collection = ground_tracks(
        "sentinel-2", T0, 1, tle_source=tle_source, status_source=_all_operational
    )
    names = {f["properties"]["satellite"] for f in collection["features"]}
    assert {"SENTINEL-2B", "SENTINEL-2C"} <= names


@pytest.mark.parametrize("hours", [0, -1, 49])
def test_hours_are_bounded(tle_source, hours):
    with pytest.raises(ValueError, match="hours"):
        ground_tracks("S2B", T0, hours, tle_source=tle_source)


def test_start_needs_a_time_zone(tle_source):
    with pytest.raises(ValueError, match="time zone"):
        ground_tracks("S2B", datetime(2026, 12, 1), 1, tle_source=tle_source)
