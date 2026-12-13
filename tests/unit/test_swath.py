from datetime import timedelta

import numpy as np
import pytest

from marsad.orbits.geodesy import destination, haversine_km, initial_bearing_deg
from marsad.orbits.propagation import ground_track, to_satellite
from marsad.orbits.swath import (
    SWATH_MODELS,
    get_swath_model,
    ground_range_from_incidence_km,
    headings_deg,
    nominal_width_check,
    swath_edges,
    swath_polygon,
)

from .conftest import T0


def test_incidence_zero_is_nadir():
    assert ground_range_from_incidence_km(0.0, 700.0) == pytest.approx(0.0)


def test_sentinel1_iw_is_right_looking_and_offset():
    model = SWATH_MODELS["s1-iw"]
    near, far = model.edges_km(693.0)
    assert 330 < near[0] < 355
    assert 600 < far[0] < 630
    # Envelope of the incidence range: a little wider than the 250 km nominal swath.
    assert 250 <= nominal_width_check(model, 693.0) <= 285


def test_sentinel2_msi_is_centred():
    model = SWATH_MODELS["s2-msi"]
    assert nominal_width_check(model, 786.0) == pytest.approx(290.0)
    left, right = model.edges_km(786.0)
    assert left[0] == -right[0]


def test_unknown_model():
    with pytest.raises(ValueError, match="unknown swath model"):
        get_swath_model("landsat")


def test_destination_round_trip():
    lon, lat = destination(57.0, 24.0, 90.0, 100.0)
    assert haversine_km(57.0, 24.0, lon, lat) == pytest.approx(100.0, rel=1e-9)
    assert initial_bearing_deg(57.0, 24.0, lon, lat) == pytest.approx(90.0, abs=1e-6)


def test_edges_are_on_the_right_of_the_track(fixture_tles):
    sat = to_satellite(fixture_tles[62261])
    track = ground_track(sat, T0, T0 + timedelta(minutes=5), timedelta(seconds=10))
    heading = headings_deg(track)
    left, right = swath_edges(track, SWATH_MODELS["s1-iw"])
    for i in range(len(heading)):
        for edge in (left[i], right[i]):
            brg = initial_bearing_deg(track.lon[i], track.lat[i], edge[0], edge[1])
            # Perpendicular to the direction of flight, on its right.
            assert (brg - heading[i]) % 360 == pytest.approx(90.0, abs=1.0)


def test_swath_polygon_of_a_pass(fixture_tles):
    sat = to_satellite(fixture_tles[42063])
    polygon = swath_polygon(sat, SWATH_MODELS["s2-msi"], T0, T0 + timedelta(minutes=2))
    assert polygon.is_valid
    # About 290 km wide and 2 minutes x ~6.8 km/s long, in km^2 (approx. at low latitude).
    track = ground_track(sat, T0, T0 + timedelta(minutes=2), timedelta(seconds=10))
    length = np.sum(haversine_km(track.lon[:-1], track.lat[:-1], track.lon[1:], track.lat[1:]))
    km_per_deg = 111.32
    area_km2 = polygon.area * km_per_deg**2 * np.cos(np.radians(np.mean(track.lat)))
    assert area_km2 == pytest.approx(290 * length, rel=0.15)
