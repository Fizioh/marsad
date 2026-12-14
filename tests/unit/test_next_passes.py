from datetime import datetime, timedelta

import pydantic
import pytest
from shapely.geometry import box, mapping, shape

from marsad.orbits.catalog import UnknownSatelliteError
from marsad.passes import InvalidZoneError, Pass, next_passes
from marsad.passes.zones import to_geometry

from .conftest import DEMO_ZONE, T0


def _all_operational(norad_ids):
    from marsad.orbits.satcat import SatcatRecord

    return {n: SatcatRecord(norad_id=n, name="", ops_status_code="+") for n in norad_ids}


@pytest.fixture(scope="module")
def demo_passes(tle_source):
    # Module scoped, so it runs before the function-scoped SATCAT cache fixture: give the
    # status explicitly instead of relying on it.
    return next_passes(
        DEMO_ZONE,
        ["sentinel-1", "sentinel-2"],
        10,
        T0,
        tle_source=tle_source,
        status_source=_all_operational,
    )


def local_mean_solar_hour(when: datetime, lon: float) -> float:
    hours = when.hour + when.minute / 60 + when.second / 3600 + lon / 15
    return hours % 24


def test_demo_area_has_passes_of_every_active_satellite(demo_passes):
    assert all(isinstance(p, Pass) for p in demo_passes)
    seen = {p.satellite for p in demo_passes}
    assert seen == {"SENTINEL-1C", "SENTINEL-1D", "SENTINEL-2A", "SENTINEL-2B", "SENTINEL-2C"}
    # Sentinel-1 constellation: about one pass a day over a 6 x 5 degree area at 24N.
    s1 = [p for p in demo_passes if p.sensor == "s1-iw"]
    assert 12 <= len(s1) <= 25
    for p in demo_passes:
        assert p.start <= p.end
        assert p.end >= T0 and p.start <= T0 + timedelta(days=10)
        within = p.start >= T0 and p.end <= T0 + timedelta(days=10)
        assert p.overlaps_window_edge is not within
        assert 10 < p.duration_s < 180
        assert 0 < p.max_elevation_deg <= 90


def test_passes_are_sorted_by_start(demo_passes):
    starts = [p.start for p in demo_passes]
    assert starts == sorted(starts)


def test_sentinel2_passes_are_descending_late_morning(demo_passes):
    s2 = [p for p in demo_passes if p.sensor == "s2-msi"]
    assert s2
    for p in s2:
        assert p.orbit_direction == "descending"
        # Sun-synchronous orbit with descending node at 10:30 local time.
        assert 9.5 < local_mean_solar_hour(p.start, 57.0) < 11.5


def test_sentinel1_passes_are_dawn_dusk(demo_passes):
    for p in (p for p in demo_passes if p.sensor == "s1-iw"):
        hour = local_mean_solar_hour(p.start, 57.0)
        if p.orbit_direction == "ascending":
            assert 17.0 < hour < 19.5
        else:
            assert 4.5 < hour < 7.0


def test_sentinel1_repeat_cycle(demo_passes):
    # Sentinel-1C and 1D share a 12-day repeat cycle, 180 degrees apart: the same
    # geometry comes back 6 days later with the other satellite.
    first = next(p for p in demo_passes if p.satellite == "SENTINEL-1C")
    twin = [
        p
        for p in demo_passes
        if p.satellite == "SENTINEL-1D"
        and abs(p.start - first.start - timedelta(days=6)) < timedelta(minutes=2)
    ]
    assert len(twin) == 1
    assert twin[0].max_elevation_deg == pytest.approx(first.max_elevation_deg, abs=1.0)


def test_zone_with_no_pass(tle_source):
    # Beyond the reach of both swaths (orbit inclination about 98 degrees).
    polar = box(-10.0, 89.0, 10.0, 89.9)
    assert next_passes(polar, ["sentinel-1", "sentinel-2"], 3, T0, tle_source=tle_source) == []


def test_small_zone_short_horizon_has_no_pass(tle_source):
    tiny = box(57.0, 24.0, 57.01, 24.01)
    assert next_passes(tiny, ["S2B"], 0.5 / 24, T0, tle_source=tle_source) == []


def test_horizon_zero_returns_nothing_and_needs_no_elements():
    def no_source(norad_id):
        raise AssertionError("must not be called")

    assert next_passes(DEMO_ZONE, ["sentinel-2"], 0, T0, tle_source=no_source) == []


def test_unknown_satellite(tle_source):
    with pytest.raises(UnknownSatelliteError, match="Sentinel-3A"):
        next_passes(DEMO_ZONE, ["Sentinel-3A"], 1, T0, tle_source=tle_source)


@pytest.mark.parametrize("horizon", [-1, 17, float("nan")])
def test_invalid_horizon(horizon, tle_source):
    with pytest.raises(pydantic.ValidationError):
        next_passes(DEMO_ZONE, ["S2B"], horizon, T0, tle_source=tle_source)


def test_naive_start_is_refused(tle_source):
    with pytest.raises(pydantic.ValidationError):
        next_passes(DEMO_ZONE, ["S2B"], 1, datetime(2026, 12, 13), tle_source=tle_source)


def test_single_satellite_as_string(tle_source):
    passes = next_passes(DEMO_ZONE, "S2B", 3, T0, tle_source=tle_source)
    assert {p.satellite for p in passes} == {"SENTINEL-2B"}


def test_zone_forms_are_equivalent(tle_source):
    feature = {"type": "Feature", "geometry": DEMO_ZONE, "properties": {}}
    as_dict = next_passes(DEMO_ZONE, ["S1D"], 2, T0, tle_source=tle_source)
    as_feature = next_passes(feature, ["S1D"], 2, T0, tle_source=tle_source)
    as_shapely = next_passes(shape(DEMO_ZONE), ["S1D"], 2, T0, tle_source=tle_source)
    assert as_dict == as_feature == as_shapely


def test_zone_name_needs_a_resolver(tle_source):
    with pytest.raises(NotImplementedError, match="resolver"):
        next_passes("Sharjah territorial sea", ["S2B"], 1, T0, tle_source=tle_source)


def test_zone_name_with_resolver(tle_source):
    passes = next_passes(
        "demo",
        ["S2B"],
        3,
        T0,
        tle_source=tle_source,
        zone_resolver=lambda name: DEMO_ZONE,
    )
    assert passes == next_passes(DEMO_ZONE, ["S2B"], 3, T0, tle_source=tle_source)


@pytest.mark.parametrize(
    "zone",
    [
        {"type": "Point", "coordinates": [57, 24]},
        {"type": "Polygon", "coordinates": [[[0, 0], [1, 1], [1, 0], [0, 1], [0, 0]]]},
        {"type": "Polygon", "coordinates": [[[400, 0], [401, 0], [401, 1], [400, 0]]]},
        {"type": "Polygon", "coordinates": [[[0, 0], [1, 0], [1, 91], [0, 0]]]},
        # Spans 220 degrees of real longitude however its parts are shifted.
        box(-100, 0, -80, 1).union(box(80, 0, 100, 1)),
        {"type": "Polygon"},
        {"type": "Feature", "geometry": None},
        box(-170, 0, 170, 1),
        42,
    ],
)
def test_invalid_zones(zone, tle_source):
    with pytest.raises(InvalidZoneError):
        next_passes(zone, ["S2B"], 1, T0, tle_source=tle_source)


def test_footprint_is_inside_the_zone(tle_source):
    passes = next_passes(DEMO_ZONE, ["S2B"], 3, T0, tle_source=tle_source, include_footprint=True)
    assert passes
    zone = shape(DEMO_ZONE)
    for p in passes:
        footprint = shape(p.footprint)
        assert not footprint.is_empty
        assert footprint.difference(zone.buffer(1e-9)).is_empty


def test_all_orbit_directions_adds_sentinel2_ascending(tle_source):
    default = next_passes(DEMO_ZONE, ["S2B"], 10, T0, tle_source=tle_source)
    every = next_passes(
        DEMO_ZONE, ["S2B"], 10, T0, tle_source=tle_source, all_orbit_directions=True
    )
    assert {p.orbit_direction for p in default} == {"descending"}
    assert "ascending" in {p.orbit_direction for p in every}
    assert len(every) > len(default)


def test_pass_serialises_to_json(demo_passes):
    data = demo_passes[0].model_dump(mode="json")
    assert data["start"].endswith("Z") or data["start"].endswith("+00:00")
    assert set(data) >= {"satellite", "start", "end", "max_elevation_deg"}


def test_pass_in_progress_at_the_start_comes_first_with_its_real_times(demo_passes, tle_source):
    reference = next(p for p in demo_passes if p.satellite == "SENTINEL-1C")
    mid = reference.start + (reference.end - reference.start) / 2
    passes = next_passes(DEMO_ZONE, "S1C", 1, mid, tle_source=tle_source)
    first = passes[0]
    assert first.overlaps_window_edge
    assert abs((first.start - reference.start).total_seconds()) <= 1.0
    assert abs((first.end - reference.end).total_seconds()) <= 1.0
    assert [p.start for p in passes] == sorted(p.start for p in passes)
    assert not any(p.overlaps_window_edge for p in passes[1:-1])


def test_pass_in_progress_at_the_end_comes_last_with_its_real_times(demo_passes, tle_source):
    reference = next(p for p in demo_passes if p.satellite == "SENTINEL-1C")
    mid = reference.start + (reference.end - reference.start) / 2
    passes = next_passes(DEMO_ZONE, "S1C", 1, mid - timedelta(days=1), tle_source=tle_source)
    last = passes[-1]
    assert last.overlaps_window_edge
    assert abs((last.end - reference.end).total_seconds()) <= 1.0
    assert last.model_dump(mode="json")["overlaps_window_edge"] is True


def test_family_follows_the_start_date(tle_source):
    # Sentinel-2A's extended campaign ends on 2026-12-31: a search starting on
    # 2027-01-01 no longer includes it in "sentinel-2", but it can still be named.
    after = datetime(2027, 1, 1, tzinfo=T0.tzinfo)
    family = next_passes(DEMO_ZONE, ["sentinel-2"], 5, after, tle_source=tle_source)
    assert {p.satellite for p in family} == {"SENTINEL-2B", "SENTINEL-2C"}
    named = next_passes(DEMO_ZONE, ["S2A"], 5, after, tle_source=tle_source)
    assert {p.satellite for p in named} == {"SENTINEL-2A"}


def test_family_leaves_out_satellites_satcat_reports_nonoperational(tle_source):
    from marsad.orbits.satcat import SatcatRecord

    def status_source(norad_ids):
        return {62261: SatcatRecord(62261, "SENTINEL-1C", "-", fetched_at=T0)}

    family = next_passes(
        DEMO_ZONE, ["sentinel-1"], 5, T0, tle_source=tle_source, status_source=status_source
    )
    assert {p.satellite for p in family} == {"SENTINEL-1D"}
    named = next_passes(
        DEMO_ZONE, ["S1C"], 5, T0, tle_source=tle_source, status_source=status_source
    )
    assert {p.satellite for p in named} == {"SENTINEL-1C"}


def test_default_status_source_reads_the_satcat_cache(tle_source, tmp_path, monkeypatch):
    # The default source is CelesTrak SATCAT through the local cache; a fresh cache
    # entry is used without any request (downloads are blocked in tests).
    from tle_samples import fill_satcat_cache

    fill_satcat_cache(tmp_path, T0, codes={60989: "D"})
    monkeypatch.setenv("MARSAD_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("MARSAD_SATCAT_MAX_AGE_HOURS", "1000000")  # keep the cache fresh
    family = next_passes(DEMO_ZONE, ["sentinel-2"], 5, T0, tle_source=tle_source)
    assert {p.satellite for p in family} == {"SENTINEL-2A", "SENTINEL-2B"}


def ring(west: float, south: float, east: float, north: float) -> list[list[float]]:
    return [[west, south], [east, south], [east, north], [west, north], [west, south]]


# The same Pacific zone, 175 E to 175 W, written four ways.
PACIFIC_SPLIT = {
    "type": "MultiPolygon",
    "coordinates": [[ring(175, -25, 180, -15)], [ring(-180, -25, -175, -15)]],
}
PACIFIC_0_360 = {"type": "Polygon", "coordinates": [ring(175, -25, 185, -15)]}
PACIFIC_WEST = {"type": "Polygon", "coordinates": [ring(-185, -25, -175, -15)]}
PACIFIC_SPLIT_0_360 = {
    "type": "MultiPolygon",
    "coordinates": [[ring(175, -25, 180, -15)], [ring(180, -25, 185, -15)]],
}


@pytest.mark.parametrize("zone", [PACIFIC_0_360, PACIFIC_WEST, PACIFIC_SPLIT_0_360])
def test_antimeridian_zone_forms_are_equivalent(zone):
    expected = to_geometry(PACIFIC_SPLIT)
    assert expected.equals(box(175, -25, 185, -15))
    assert to_geometry(zone).equals(expected)


def test_antimeridian_zone_normalisation_is_idempotent():
    zone = to_geometry(
        {
            "type": "MultiPolygon",
            "coordinates": [[ring(170, -25, 175, -15)], [ring(-175, -25, -170, -15)]],
        }
    )
    assert zone.bounds == (170, -25, 190, -15)
    assert to_geometry(zone).equals(zone)
    assert to_geometry(mapping(zone)).equals(zone)


def test_zones_in_the_usual_frame_are_unchanged():
    zone = shape(DEMO_ZONE)
    assert to_geometry(zone) is zone
    assert to_geometry(box(-180, 0, -170, 1)).equals(box(-180, 0, -170, 1))
    assert to_geometry(box(200, 0, 201, 1)).equals(box(-160, 0, -159, 1))


def test_single_polygon_across_the_map_is_refused():
    # Taken literally, -170 to 170 spans 340 degrees: the message says how to fix it.
    with pytest.raises(InvalidZoneError, match="split at \\+/-180"):
        to_geometry(box(-170, -25, 170, -15))


def test_split_and_0_360_antimeridian_zones_give_the_same_passes(tle_source):
    split = next_passes(PACIFIC_SPLIT, ["sentinel-1", "S2B"], 3, T0, tle_source=tle_source)
    assert split
    for zone in (PACIFIC_0_360, PACIFIC_WEST):
        assert next_passes(zone, ["sentinel-1", "S2B"], 3, T0, tle_source=tle_source) == split


def test_antimeridian_footprints_are_wrapped_to_rfc7946(tle_source):
    passes = next_passes(
        PACIFIC_SPLIT,
        ["sentinel-1"],
        3,
        T0,
        tle_source=tle_source,
        include_footprint=True,
        all_orbit_directions=True,
    )
    assert passes
    zone = shape(PACIFIC_SPLIT)
    crossing = 0
    for p in passes:
        footprint = shape(p.footprint)
        assert not footprint.is_empty
        west, _, east, _ = footprint.bounds
        assert west >= -180 and east <= 180
        assert footprint.difference(zone.buffer(1e-9)).is_empty
        crossing += footprint.geom_type == "MultiPolygon"
    assert crossing, "at least one swath covers both sides of the antimeridian"


@pytest.fixture(scope="module")
def landsat_passes(tle_source):
    return next_passes(
        DEMO_ZONE, ["landsat"], 16, T0, tle_source=tle_source, status_source=_all_operational
    )


def test_landsat_passes_are_descending_mid_morning(landsat_passes):
    assert {p.satellite for p in landsat_passes} == {"LANDSAT-8", "LANDSAT-9"}
    for p in landsat_passes:
        assert p.sensor == "landsat-oli"
        assert p.orbit_direction == "descending"
        # Sun-synchronous orbit with descending node at about 10:00 local time.
        assert 9.5 < local_mean_solar_hour(p.start, 57.0) < 11.0


def test_landsat_8_and_9_are_eight_days_apart(landsat_passes):
    # Same 16-day WRS-2 cycle, offset by 8 days: each path is seen every 8 days.
    l8 = [p.start for p in landsat_passes if p.satellite == "LANDSAT-8"]
    l9 = [p.start for p in landsat_passes if p.satellite == "LANDSAT-9"]
    assert any(abs(b - a - timedelta(days=8)) < timedelta(minutes=1) for a in l8 for b in l9)
    assert any(abs(b - a - timedelta(days=8)) < timedelta(minutes=1) for a in l9 for b in l8)


def test_landsat_9_pass_matches_a_published_scene(tle_source):
    # Real scenes LC09 path 161, rows 41 to 45, acquired on 2026-12-12 between
    # 06:52:10 and 06:53:46 UTC (USGS LandsatLook catalogue, landsat-c2l2-sr).
    passes = next_passes(
        DEMO_ZONE,
        ["L9"],
        1,
        T0 - timedelta(days=1),
        tle_source=tle_source,
    )
    assert len(passes) == 1
    p = passes[0]
    scene = datetime.fromisoformat("2026-12-12T06:52:58+00:00")
    assert p.start - timedelta(minutes=1) <= scene <= p.end + timedelta(minutes=1)


def test_nisar_pass_matches_published_frames(tle_source):
    # Real NISAR L1 RSLC frames of relative orbit 128, ascending, over the demonstration
    # area on 2026-09-03 from 01:33:35 to 01:35:51 UTC (NASA CMR, ASF). The fixture
    # elements date from December, so about 100 days of drift: allow 3 minutes.
    passes = next_passes(
        DEMO_ZONE,
        ["nisar"],
        1,
        datetime.fromisoformat("2026-09-03T00:00:00+00:00"),
        tle_source=tle_source,
    )
    first = datetime.fromisoformat("2026-09-03T01:33:35+00:00")
    last = datetime.fromisoformat("2026-09-03T01:35:51+00:00")
    slack = timedelta(minutes=3)
    assert any(
        p.orbit_direction == "ascending" and p.start - slack <= first and last <= p.end + slack
        for p in passes
    ), passes


@pytest.mark.parametrize(
    ("satellite", "granule_start"),
    [
        # Real VIIRS day/night band granules over the demonstration area (NASA CMR,
        # LAADS): VJ102DNB (NOAA-20) and VJ202DNB (NOAA-21), 6 minutes each.
        ("NOAA-20", "2026-12-12T09:42:00+00:00"),
        ("NOAA-21", "2026-12-12T08:42:00+00:00"),
        ("NOAA-21", "2026-12-12T21:12:00+00:00"),
    ],
)
def test_viirs_passes_fall_in_published_granules(tle_source, satellite, granule_start):
    begin = datetime.fromisoformat(granule_start)
    end = begin + timedelta(minutes=6)
    passes = next_passes(
        DEMO_ZONE, [satellite], 1, begin - timedelta(hours=1), tle_source=tle_source
    )
    assert any(begin <= p.start and p.end <= end for p in passes), passes


def test_viirs_sees_the_area_by_day_and_by_night(tle_source):
    passes = next_passes(
        DEMO_ZONE, ["viirs"], 1, T0, tle_source=tle_source, status_source=_all_operational
    )
    assert {p.orbit_direction for p in passes} == {"ascending", "descending"}
    assert {p.satellite for p in passes} == {"NOAA-20", "NOAA-21"}
