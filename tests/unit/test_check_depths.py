"""marsad-check-depths with depth_at mocked: parsing, differences, statistics, report."""

import contextlib
import json
from datetime import UTC, datetime
from pathlib import Path

import psycopg
import pytest

from marsad import __version__, check_depths
from marsad.bathymetry import DepthResult
from marsad.check_depths import ControlPoint, compare, read_control_points, summarise
from marsad.models import DataNotLoadedError

REPO_POINTS = Path(__file__).resolve().parents[2] / "data" / "demo" / "control_points.geojson"
NOW = datetime(2026, 12, 13, 9, 30, tzinfo=UTC)


def sea(lon, lat, depth, source="GEBCO_2026", res=15.0):
    return DepthResult(
        longitude=lon,
        latitude=lat,
        status="sea",
        depth_m=depth,
        elevation_m=-depth,
        source=source,
        resolution_arcsec=res,
    )


def write_points(path, points):
    features = [
        {
            "type": "Feature",
            "properties": {"name": name, "depth_m": depth},
            "geometry": {"type": "Point", "coordinates": [lon, lat]},
        }
        for name, lon, lat, depth in points
    ]
    path.write_text(json.dumps({"type": "FeatureCollection", "features": features}))
    return path


def test_reads_the_repository_control_points():
    points = read_control_points(REPO_POINTS)
    assert len(points) == 20
    assert points[0] == ControlPoint("GIK01054", 58.103, 24.75, 1525.0)


@pytest.mark.parametrize(
    "feature",
    [
        {"properties": {"depth_m": 10}, "geometry": {"type": "Polygon", "coordinates": []}},
        {"properties": {"name": "x"}, "geometry": {"type": "Point", "coordinates": [1, 2]}},
    ],
)
def test_rejects_invalid_features(tmp_path, feature):
    path = tmp_path / "bad.geojson"
    path.write_text(json.dumps({"type": "FeatureCollection", "features": [feature]}))
    with pytest.raises(ValueError):
        read_control_points(path)


def test_differences_and_summary():
    points = [
        ControlPoint("deeper", 1, 1, 100),
        ControlPoint("shallower", 2, 2, 200),
        ControlPoint("land", 3, 3, 50),
        ControlPoint("outside", 4, 4, 70),
    ]
    answers = {
        1: sea(1, 1, 110),
        2: sea(2, 2, 180),
        3: DepthResult(
            longitude=3,
            latitude=3,
            status="land",
            elevation_m=4,
            source="GEBCO_2026",
            resolution_arcsec=15,
        ),
        4: DepthResult(longitude=4, latitude=4, status="out_of_coverage"),
    }
    rows = compare(points, lambda lon, lat: answers[lon])

    assert [r.difference_m for r in rows] == [10, -20, None, None]
    assert [r.relative_difference for r in rows] == [0.1, -0.1, None, None]
    s = summarise(rows)
    assert (s.points, s.compared, s.land, s.out_of_coverage) == (4, 2, 1, 1)
    assert s.mean_difference_m == -5
    assert s.mean_abs_difference_m == 15
    assert s.rmse_m == pytest.approx((250) ** 0.5)
    assert s.max_abs_difference_m == 20
    assert s.median_abs_relative_difference == pytest.approx(0.1)


def test_summary_without_any_sea_point():
    rows = compare(
        [ControlPoint("x", 1, 1, 10)],
        lambda lon, lat: DepthResult(longitude=lon, latitude=lat, status="out_of_coverage"),
    )
    s = summarise(rows)
    assert s.compared == 0
    assert s.mean_difference_m is None and s.rmse_m is None


@pytest.fixture
def fake_db(monkeypatch):
    """No database: db.connect yields a dummy and depth_at answers from a dict."""
    answers = {}

    @contextlib.contextmanager
    def connect(**kwargs):
        assert kwargs.get("read_only") is True
        yield object()

    def fake_depth_at(lon, lat, *, conn):
        return answers[(lon, lat)]

    monkeypatch.setattr(check_depths.db, "connect", connect)
    monkeypatch.setattr(check_depths, "depth_at", fake_depth_at)
    return answers


def test_main_writes_a_markdown_report_to_stdout(fake_db, tmp_path, capsys):
    points = write_points(
        tmp_path / "points.geojson",
        [("A|1", 56.5, 25.25, 100), ("B", 57.0, 25.5, 400)],
    )
    fake_db[(56.5, 25.25)] = sea(56.5, 25.25, 112.5)
    fake_db[(57.0, 25.5)] = DepthResult(longitude=57.0, latitude=25.5, status="out_of_coverage")

    assert check_depths.main(["--points", str(points)], now=NOW) == 0

    out = capsys.readouterr().out
    assert out.startswith("# Depth check against control points\n")
    assert f"Generated on 2026-12-13 09:30 UTC with Marsad {__version__}" in out
    assert (
        '| A\\|1 | 56.5000 | 25.2500 | 100.0 | 112.5 | +12.5 | +12.5 % | GEBCO_2026, 15" |' in out
    )
    assert "| B | 57.0000 | 25.5000 | 400.0 | out of coverage | – | – | – |" in out
    assert "- Compared (sea in the grid): 1" in out
    assert "- Out of coverage: 1" in out
    assert "- Root mean square difference: 12.5 m" in out


def test_main_writes_the_report_to_a_file(fake_db, tmp_path, capsys):
    points = write_points(tmp_path / "points.geojson", [("A", 1.0, 2.0, 10)])
    fake_db[(1.0, 2.0)] = sea(1.0, 2.0, 9)
    output = tmp_path / "report.md"

    assert check_depths.main(["--points", str(points), "--output", str(output)], now=NOW) == 0

    assert capsys.readouterr().out == ""
    assert "| A | 1.0000 | 2.0000 | 10.0 | 9.0 | -1.0 | -10.0 % |" in output.read_text()


def test_main_explains_missing_bathymetry(monkeypatch, tmp_path, capsys):
    points = write_points(tmp_path / "points.geojson", [("A", 1.0, 2.0, 10)])

    @contextlib.contextmanager
    def connect(**kwargs):
        yield object()

    def not_loaded(lon, lat, *, conn):
        raise DataNotLoadedError("marsad.bathymetry does not exist: run marsad-load-bathymetry")

    monkeypatch.setattr(check_depths.db, "connect", connect)
    monkeypatch.setattr(check_depths, "depth_at", not_loaded)

    assert check_depths.main(["--points", str(points)]) == 2
    assert "run marsad-load-bathymetry" in capsys.readouterr().err


def test_main_explains_a_connection_failure(monkeypatch, tmp_path, capsys):
    points = write_points(tmp_path / "points.geojson", [("A", 1.0, 2.0, 10)])

    def refuse(**kwargs):
        raise psycopg.OperationalError("connection refused")

    monkeypatch.setattr(check_depths.db, "connect", refuse)
    assert check_depths.main(["--points", str(points)]) == 2
    assert "cannot connect to the database: connection refused" in capsys.readouterr().err


def test_main_explains_a_missing_points_file(tmp_path, capsys):
    assert check_depths.main(["--points", str(tmp_path / "missing.geojson")]) == 2
    assert "cannot read the control points" in capsys.readouterr().err
