from datetime import timedelta

import numpy as np
import pytest
import shapely
from shapely.geometry import box, shape

from marsad.orbits.geodesy import wrap_lon
from marsad.orbits.propagation import subpoints, to_satellite
from marsad.orbits.swath import SWATH_MODELS, swath_edges
from marsad.passes.compute import find_passes, footprint_line

from .conftest import DEMO_ZONE, T0

BOTH = frozenset({"ascending", "descending"})


@pytest.fixture(scope="module")
def s1c(fixture_tles):
    return to_satellite(fixture_tles[62261])


def brute_force(sat, model, zone, seconds: int):
    """Independent reference: test the footprint every second."""
    offsets = np.arange(0.0, float(seconds), 1.0)
    pairs = np.column_stack([offsets, offsets + 1.0]).ravel()
    left, right = swath_edges(subpoints(sat, T0, pairs), model)
    # swath_edges unwraps longitudes over the whole interval: wrap them around the zone.
    center = zone.centroid.x
    # Keep each segment in one piece: wrap its left end, then put its right end
    # next to it.
    width = right[:, 0] - left[:, 0]
    left[:, 0] = wrap_lon(left[:, 0], center)
    right[:, 0] = left[:, 0] + width
    lines = shapely.linestrings(np.stack([left[::2], right[::2]], axis=1))
    hits = shapely.intersects(lines, zone).astype(int)
    edges = np.flatnonzero(np.diff(hits))
    return [
        (T0 + timedelta(seconds=float(offsets[i + 1])), T0 + timedelta(seconds=float(offsets[j])))
        for i, j in zip(edges[::2], edges[1::2], strict=True)
    ]


@pytest.mark.parametrize("model_key", ["s1-iw", "s2-msi"])
def test_pass_boundaries_match_brute_force(s1c, model_key):
    zone = shape(DEMO_ZONE)
    model = SWATH_MODELS[model_key]
    reference = brute_force(s1c, model, zone, 86400)
    passes = find_passes(s1c, model, zone, T0, T0 + timedelta(days=1), orbit_directions=BOTH)
    assert len(passes) == len(reference) > 0
    for p, (start, end) in zip(passes, reference, strict=True):
        assert abs((p.start - start).total_seconds()) <= 1.0
        assert abs((p.end - end).total_seconds()) <= 1.0


def test_footprint_touches_zone_only_inside_the_pass(s1c):
    zone = shape(DEMO_ZONE)
    model = SWATH_MODELS["s1-iw"]
    (first, *_) = find_passes(s1c, model, zone, T0, T0 + timedelta(days=1), orbit_directions=BOTH)
    mid = first.start + (first.end - first.start) / 2
    assert footprint_line(s1c, model, mid, 57.0).intersects(zone)
    assert not footprint_line(s1c, model, first.start - timedelta(seconds=2), 57.0).intersects(zone)
    assert not footprint_line(s1c, model, first.end + timedelta(seconds=2), 57.0).intersects(zone)


def test_max_elevation_is_high_for_a_nadir_overflight(fixture_tles):
    # Sentinel-2 flies over the demo area: from the centroid the satellite gets
    # high in the sky on at least one pass.
    sat = to_satellite(fixture_tles[42063])
    passes = find_passes(sat, SWATH_MODELS["s2-msi"], shape(DEMO_ZONE), T0, T0 + timedelta(days=10))
    assert max(p.max_elevation_deg for p in passes) > 70


def test_empty_interval(s1c):
    assert find_passes(s1c, SWATH_MODELS["s1-iw"], shape(DEMO_ZONE), T0, T0) == []


@pytest.mark.parametrize(
    "zone", [box(172.0, -25.0, 179.9, -15.0), box(-179.9, -25.0, -172.0, -15.0)]
)
def test_zone_next_to_the_antimeridian(s1c, zone):
    # Swath segments near the zone cross +/-180: they must not jump across the map.
    model = SWATH_MODELS["s1-iw"]
    reference = brute_force(s1c, model, zone, 3 * 86400)
    passes = find_passes(s1c, model, zone, T0, T0 + timedelta(days=3), orbit_directions=BOTH)
    assert len(passes) == len(reference) > 0
    for p, (start, end) in zip(passes, reference, strict=True):
        assert abs((p.start - start).total_seconds()) <= 1.0
        assert abs((p.end - end).total_seconds()) <= 1.0
