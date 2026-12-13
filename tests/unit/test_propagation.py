from datetime import datetime, timedelta

import numpy as np
import pytest

from marsad.orbits.geodesy import haversine_km
from marsad.orbits.propagation import (
    ground_track,
    ground_track_geojson,
    split_antimeridian,
    to_satellite,
)

from .conftest import T0


@pytest.fixture(scope="module")
def s1c(fixture_tles):
    return to_satellite(fixture_tles[62261])


@pytest.fixture(scope="module")
def s2b(fixture_tles):
    return to_satellite(fixture_tles[42063])


def test_altitudes_match_the_missions(s1c, s2b):
    # Mean altitudes: Sentinel-1 about 693 km, Sentinel-2 about 786 km.
    s1 = ground_track(s1c, T0, T0 + timedelta(hours=2))
    s2 = ground_track(s2b, T0, T0 + timedelta(hours=2))
    assert 680 < s1.altitude_km.mean() < 715
    assert 775 < s2.altitude_km.mean() < 810


def test_ground_track_samples_and_latitude_range(s1c):
    track = ground_track(s1c, T0, T0 + timedelta(hours=24), timedelta(seconds=30))
    assert len(track.lon) == 24 * 120 + 1
    # Inclination 98.18 degrees: latitude stays within about 81.8 degrees.
    assert 81.0 < np.abs(track.lat).max() < 82.5
    assert np.all((track.lon >= -180) & (track.lon <= 180))


def test_ground_track_step_must_be_positive(s1c):
    with pytest.raises(ValueError):
        ground_track(s1c, T0, T0 + timedelta(hours=1), timedelta(0))


def test_naive_datetime_is_refused(s1c):
    with pytest.raises(ValueError, match="timezone-aware"):
        ground_track(s1c, datetime(2026, 12, 13), datetime(2026, 12, 14))


def test_ground_track_geojson_is_split_at_antimeridian(s2b):
    feature = ground_track_geojson(s2b, T0)
    geometry = feature["geometry"]
    assert feature["type"] == "Feature"
    assert geometry["type"] == "MultiLineString"
    # About 14.3 orbits a day: one antimeridian crossing per orbit.
    assert 14 <= len(geometry["coordinates"]) <= 16
    for part in geometry["coordinates"]:
        lons = np.array([p[0] for p in part])
        assert np.all(np.abs(np.diff(lons)) < 180)
        assert np.all((lons >= -180) & (lons <= 180))
    joins = [
        (a[-1], b[0])
        for a, b in zip(geometry["coordinates"], geometry["coordinates"][1:], strict=False)
    ]
    for end, start in joins:
        assert abs(end[0]) == 180 and end[0] == -start[0]
        assert end[1] == pytest.approx(start[1])


def test_split_antimeridian_interpolates_latitude():
    parts = split_antimeridian(np.array([170.0, -170.0]), np.array([0.0, 10.0]))
    assert parts == [[[170.0, 0.0], [180.0, 5.0]], [[-180.0, 5.0], [-170.0, 10.0]]]


def test_split_antimeridian_keeps_single_line():
    assert len(split_antimeridian(np.array([10.0, 20.0, 30.0]), np.zeros(3))) == 1


def test_ground_speed_is_about_seven_km_per_second(s1c):
    track = ground_track(s1c, T0, T0 + timedelta(seconds=60), timedelta(seconds=60))
    d = haversine_km(track.lon[0], track.lat[0], track.lon[1], track.lat[1])
    assert 6.4 < d / 60 < 7.2
