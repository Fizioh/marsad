from datetime import timedelta

import numpy as np
import pytest
import shapely
from shapely.geometry import box, shape

from marsad.orbits.geodesy import wrap_lon
from marsad.orbits.propagation import subpoints, to_satellite
from marsad.orbits.swath import SWATH_MODELS, swath_edges
from marsad.passes.compute import find_passes, footprint_line
from marsad.passes.zones import to_geometry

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


@pytest.mark.parametrize("model_key", ["s1-iw", "s2-msi"])
def test_zone_straddling_the_antimeridian(s1c, model_key):
    # A Pacific zone from 175 E to 175 W, as normalised by to_geometry (175 to 185).
    zone = to_geometry(
        {
            "type": "MultiPolygon",
            "coordinates": [
                [[[175, -25], [180, -25], [180, -15], [175, -15], [175, -25]]],
                [[[-180, -25], [-175, -25], [-175, -15], [-180, -15], [-180, -25]]],
            ],
        }
    )
    assert zone.equals(box(175.0, -25.0, 185.0, -15.0))
    model = SWATH_MODELS[model_key]
    reference = brute_force(s1c, model, zone, 3 * 86400)
    passes = find_passes(s1c, model, zone, T0, T0 + timedelta(days=3), orbit_directions=BOTH)
    assert len(passes) == len(reference) > 0
    for p, (start, end) in zip(passes, reference, strict=True):
        assert abs((p.start - start).total_seconds()) <= 1.0
        assert abs((p.end - end).total_seconds()) <= 1.0


@pytest.fixture(scope="module")
def reference_pass(s1c):
    """A Sentinel-1C pass over the demo area, found well inside a one-day search."""
    zone = shape(DEMO_ZONE)
    passes = find_passes(
        s1c, SWATH_MODELS["s1-iw"], zone, T0, T0 + timedelta(days=1), orbit_directions=BOTH
    )
    assert passes and not any(p.overlaps_window_edge for p in passes)
    return passes[0]


def same_pass(found, reference) -> bool:
    # The maximum elevation is sampled every few seconds, from instants that depend on
    # the search start, so it varies slightly from one search to another.
    return (
        abs((found.start - reference.start).total_seconds()) <= 1.0
        and abs((found.end - reference.end).total_seconds()) <= 1.0
        and abs(found.max_elevation_deg - reference.max_elevation_deg) <= 0.2
        and found.orbit_direction == reference.orbit_direction
    )


def search(sat, start, end):
    return find_passes(
        sat, SWATH_MODELS["s1-iw"], shape(DEMO_ZONE), start, end, orbit_directions=BOTH
    )


def test_pass_in_progress_at_the_start_keeps_its_real_start(s1c, reference_pass):
    mid = reference_pass.start + (reference_pass.end - reference_pass.start) / 2
    first, *_ = search(s1c, mid, mid + timedelta(hours=6))
    assert same_pass(first, reference_pass)
    assert first.start < mid
    assert first.overlaps_window_edge


def test_pass_in_progress_at_the_end_keeps_its_real_end(s1c, reference_pass):
    mid = reference_pass.start + (reference_pass.end - reference_pass.start) / 2
    *_, last = search(s1c, mid - timedelta(hours=6), mid)
    assert same_pass(last, reference_pass)
    assert last.end > mid
    assert last.overlaps_window_edge


def test_window_inside_a_pass_returns_the_whole_pass(s1c, reference_pass):
    mid = reference_pass.start + (reference_pass.end - reference_pass.start) / 2
    (found,) = search(s1c, mid, mid + timedelta(seconds=1))
    assert same_pass(found, reference_pass)
    assert found.overlaps_window_edge


def test_pass_that_ended_before_the_window_is_left_out(s1c, reference_pass):
    after = reference_pass.end + timedelta(seconds=5)
    found = search(s1c, after, after + timedelta(hours=1))
    assert not any(same_pass(p, reference_pass) for p in found)
    before = reference_pass.start - timedelta(seconds=5)
    found = search(s1c, before - timedelta(hours=1), before)
    assert not any(same_pass(p, reference_pass) for p in found)


def test_passes_inside_the_window_are_not_flagged(s1c, reference_pass):
    found = search(
        s1c, reference_pass.start - timedelta(minutes=5), reference_pass.end + timedelta(minutes=5)
    )
    assert len(found) == 1 and same_pass(found[0], reference_pass)
    assert not found[0].overlaps_window_edge
