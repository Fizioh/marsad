"""Pass validation against acquisition plans (docs/validation-protocol.md), offline.

The plans are synthetic: data takes are built from the fixture element sets with the
same swath models as the pass search, written as KML like the ESA plans, then read back.
"""

from __future__ import annotations

import csv
from datetime import UTC, datetime, timedelta
from pathlib import Path

import numpy as np
import pytest
from shapely.geometry import Polygon, box

from marsad.orbits.propagation import subpoints, to_satellite
from marsad.orbits.swath import get_swath_model, swath_polygon_from_track
from marsad.passes.compute import find_passes
from marsad.validation import compare
from marsad.validation.plans import DataTake, plan_period, read_plan, read_plans, satellite_name
from marsad.validation.run import main, measure
from marsad.validation.timing import interval_over_zone, is_ascending
from tle_samples import FIXTURES, T0, load_fixture_tles

ZONE = box(54, 22, 60, 27)
REPO = Path(__file__).resolve().parents[2]
S1C, S2B = 62261, 42063
ALL = frozenset({"ascending", "descending"})


def _take(norad_id, key, pass_, before_s, after_s, satellite="SENTINEL-1C", step=2.0):
    sat = to_satellite(load_fixture_tles()[norad_id])
    start = pass_.start - timedelta(seconds=before_s)
    duration = (pass_.end - pass_.start).total_seconds() + before_s + after_s
    track = subpoints(sat, start, np.arange(0.0, duration + 0.01, step))
    footprint = swath_polygon_from_track(track, get_swath_model(key))
    stop = start + timedelta(seconds=float(track.offsets_s[-1]))
    return DataTake(satellite, "1", "IW", start, stop, footprint, "plan.kml")


def _passes(norad_id, key, days=3):
    sat = to_satellite(load_fixture_tles()[norad_id])
    return find_passes(
        sat, get_swath_model(key), ZONE, T0, T0 + timedelta(days=days), orbit_directions=ALL
    )


@pytest.mark.parametrize(("norad_id", "key"), [(S1C, "s1-iw"), (S2B, "s2-msi")])
@pytest.mark.parametrize(("before_s", "after_s"), [(300, 300), (900, 200), (60, 1200)])
def test_time_over_zone_agrees_with_the_pass_search(norad_id, key, before_s, after_s):
    passes = _passes(norad_id, key)
    assert {p.orbit_direction for p in passes} == {"ascending", "descending"}
    for p in passes:
        take = _take(norad_id, key, p, before_s, after_s)
        assert is_ascending(take) == (p.orbit_direction == "ascending")
        start, end = interval_over_zone(take, ZONE)
        assert abs((start - p.start).total_seconds()) < 5.0
        assert abs((end - p.end).total_seconds()) < 5.0


def test_take_away_from_the_zone_has_no_interval():
    p = _passes(S1C, "s1-iw")[0]
    take = _take(S1C, "s1-iw", p, 300, 300)
    assert interval_over_zone(take, box(-60, -30, -50, -20)) is None


def _kml(takes, *, satellite_field=True, timespan=False) -> str:
    marks = []
    for t in takes:
        ring = " ".join(f"{x:.6f},{y:.6f},0" for x, y in t.footprint.exterior.coords)
        data = [("DatatakeId", t.datatake_id), ("Mode", t.mode)]
        if satellite_field:
            data.append(("SatelliteId", t.satellite.replace("SENTINEL-", "S")))
        when = ""
        if timespan:
            when = (
                f"<TimeSpan><begin>{t.start.isoformat()}</begin>"
                f"<end>{t.stop.isoformat()}</end></TimeSpan>"
            )
        else:
            data += [
                ("ObservationTimeStart", t.start.strftime("%Y-%m-%dT%H:%M:%S.%f")),
                ("ObservationTimeStop", t.stop.strftime("%Y-%m-%dT%H:%M:%S.%f")),
            ]
        extended = "".join(f'<Data name="{k}"><value>{v}</value></Data>' for k, v in data)
        marks.append(
            f"<Placemark><name>{t.datatake_id}</name>{when}"
            f"<ExtendedData>{extended}</ExtendedData>"
            "<Polygon><outerBoundaryIs><LinearRing>"
            f"<coordinates>{ring}</coordinates>"
            "</LinearRing></outerBoundaryIs></Polygon></Placemark>"
        )
    return (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<kml xmlns="http://www.opengis.net/kml/2.2"><Document><Folder>'
        + "".join(marks)
        + "</Folder></Document></kml>"
    )


@pytest.mark.parametrize("timespan", [False, True])
def test_read_plan_reads_times_satellite_mode_and_footprint(tmp_path, timespan):
    p = _passes(S1C, "s1-iw")[0]
    take = _take(S1C, "s1-iw", p, 300, 300)
    path = tmp_path / "S1C_MP_ACQ__KML_20261214T120000_20261226T150000.kml"
    path.write_text(_kml([take], satellite_field=False, timespan=timespan))
    (read,) = read_plan(path)
    assert read.satellite == "SENTINEL-1C"
    assert read.mode == "IW"
    assert read.datatake_id == "1"
    assert abs((read.start - take.start).total_seconds()) < 1e-3
    assert read.start.tzinfo is not None
    assert isinstance(read.footprint, Polygon)
    assert read.footprint.symmetric_difference(take.footprint).area < 1e-4 * take.footprint.area


def _bare_ring_kml(ring):
    coordinates = " ".join(f"{lon},{lat},0" for lon, lat in ring)
    return (
        '<kml xmlns="http://www.opengis.net/kml/2.2"><Placemark><ExtendedData>'
        '<Data name="SatelliteId"><value>S1C</value></Data>'
        '<Data name="Mode"><value>IW</value></Data></ExtendedData>'
        "<TimeSpan><begin>2026-12-14T02:00:00</begin><end>2026-12-14T02:05:00</end></TimeSpan>"
        f"<LinearRing><coordinates>{coordinates}</coordinates></LinearRing></Placemark></kml>"
    )


def test_read_plan_reads_the_bare_rings_of_sentinel_1_plans(tmp_path):
    ring = [(54, 22), (57, 22), (56, 27), (53, 27), (54, 22)]
    path = tmp_path / "S1C.kml"
    path.write_text(_bare_ring_kml(ring))
    (take,) = read_plan(path)
    assert take.satellite == "SENTINEL-1C"
    assert take.footprint.equals(Polygon(ring))


def test_footprint_across_the_antimeridian_stays_there(tmp_path):
    path = tmp_path / "S1C.kml"
    path.write_text(_bare_ring_kml([(179, 22), (-178, 22), (-179, 27), (178, 27), (179, 22)]))
    (take,) = read_plan(path)
    assert take.footprint.area == pytest.approx(15)
    assert interval_over_zone(take, ZONE) is None
    assert interval_over_zone(take, box(-180, 23, -179, 25)) is not None
    assert interval_over_zone(take, box(179, 23, 180, 25)) is not None


def test_overlapping_plans_are_read_one_at_a_time(tmp_path):
    passes = _passes(S2B, "s2-msi", days=12)
    takes = [_take(S2B, "s2-msi", p, 100, 100, satellite="SENTINEL-2B") for p in passes]
    first = tmp_path / "S2B_MP_ACQ__KML_20261203T120000_20261218T000000.kml"
    second = tmp_path / "S2B_MP_ACQ__KML_20261216T120000_20270104T150000.kml"
    first.write_text(_kml([t for t in takes if t.start < datetime(2026, 12, 18, tzinfo=UTC)]))
    second.write_text(_kml([t for t in takes if t.start > datetime(2026, 12, 16, 12, tzinfo=UTC)]))
    read = read_plans([second, first])
    assert sorted(t.start for t in read) == sorted(t.start for t in takes)
    boundary = datetime(2026, 12, 18, tzinfo=UTC)
    assert all((t.source == first.name) == (t.start < boundary) for t in read)


def test_plan_period():
    assert plan_period("s1c_mp_user_20261211t173841_20270102t200600.kml") == (
        datetime(2026, 12, 11, 17, 38, 41, tzinfo=UTC),
        datetime(2027, 1, 2, 20, 6, tzinfo=UTC),
    )
    assert plan_period("plan.kml") is None


def test_satellite_names():
    assert satellite_name("S1C") == "SENTINEL-1C"
    assert satellite_name("Sentinel-2b") == "SENTINEL-2B"
    assert satellite_name("S2C_MP_ACQ_KML_20261214") == "SENTINEL-2C"
    assert satellite_name("Landsat-9") is None


def _iv(sat, start_s, end_s, label=""):
    return compare.Interval(
        sat, T0 + timedelta(seconds=start_s), T0 + timedelta(seconds=end_s), label
    )


def test_match_pairs_closest_starts_and_keeps_the_rest():
    predicted = [_iv("A", 0, 60), _iv("A", 1000, 1060), _iv("B", 0, 60)]
    reference = [_iv("A", 5, 70), _iv("A", 30, 50), _iv("A", 5000, 5060)]
    rows = compare.match(predicted, reference)
    matched = [r for r in rows if r.matched]
    assert len(matched) == 1
    assert matched[0].reference.start == T0 + timedelta(seconds=5)
    assert matched[0].delta_start_s == -5.0
    assert matched[0].delta_end_s == -10.0
    assert sum(r.reference is None for r in rows) == 2  # unplanned: A at 1000, B
    assert sum(r.predicted is None for r in rows) == 2  # missed: A at 30 and 5000


def test_match_allows_a_gap_up_to_120_s_only():
    assert compare.match([_iv("A", 0, 10)], [_iv("A", 130, 140)])[0].matched
    assert not compare.match([_iv("A", 0, 10)], [_iv("A", 131, 140)])[0].matched


def test_verdict_applies_the_thresholds():
    ok = compare.stats([compare.Row("A", _iv("A", 2, 62), _iv("A", 0, 60))], "all")
    assert compare.verdict(ok, [ok]).passed
    late = compare.stats([compare.Row("A", _iv("A", 40, 100), _iv("A", 0, 60))], "all")
    reasons = compare.verdict(late, [late]).reasons
    assert any("median" in r for r in reasons)
    assert any("95th" in r for r in reasons)
    missed = compare.stats(
        [
            compare.Row("A", _iv("A", 0, 60), _iv("A", 0, 60)),
            compare.Row("A", None, _iv("A", 9, 9)),
        ],
        "A",
    )
    assert any("recall" in r for r in compare.verdict(missed, [missed]).reasons)


def test_command_writes_csv_and_report(tmp_path):
    start = datetime(2026, 12, 13, tzinfo=UTC)
    takes = []
    for norad_id, key, name in [(S1C, "s1-iw", "SENTINEL-1C"), (S2B, "s2-msi", "SENTINEL-2B")]:
        for i, p in enumerate(_passes(norad_id, key, days=3)):
            if key == "s2-msi" and p.orbit_direction == "ascending":
                continue  # Sentinel-2 does not image at night
            take = _take(norad_id, key, p, 200, 400, satellite=name)
            takes.append(
                DataTake(
                    name,
                    f"{name}-{i}",
                    "NOBS" if key == "s2-msi" else "IW",
                    take.start,
                    take.stop,
                    take.footprint,
                    "",
                )
            )
    plan = tmp_path / "plan.kml"
    plan.write_text(_kml(takes))
    out = tmp_path / "validation"
    args = [
        "--start",
        "2026-12-13",
        "--days",
        "3",
        "--plans",
        str(plan),
        "--tle",
        str(FIXTURES / "satellite_tle.txt"),
        "--zone",
        str(REPO / "data/demo/demo_area.geojson"),
        "--satellites",
        "SENTINEL-1C",
        "SENTINEL-2B",
        "--out",
        str(out),
    ]
    assert main(args) == 0
    rows = list(csv.DictReader((out / "passes-2026-12-13.csv").open()))
    assert rows and all(r["match"] == "matched" for r in rows)
    assert all(abs(float(r["delta_start_s"])) < 5 for r in rows)
    report = (out / "passes-2026-12-13.md").read_text()
    assert "**Result: PASS**" in report
    assert "plan.kml" in report and "SENTINEL-1C: epoch" in report

    result = measure(
        start=start,
        days=3,
        plan_files=[plan],
        elements_file=FIXTURES / "satellite_tle.txt",
        zone_file=REPO / "data/demo/demo_area.geojson",
        satellites=["SENTINEL-1C", "SENTINEL-1D"],
    )
    assert not result.verdict.passed  # no Sentinel-1D data take in the plan
    assert any("SENTINEL-1D" in r for r in result.verdict.reasons)
