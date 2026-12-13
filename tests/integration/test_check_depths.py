"""marsad-check-depths against synthetic grids in PostGIS (rolled back after each test)."""

import contextlib
import json
from datetime import UTC, datetime

import pytest

from marsad import check_depths

pytestmark = pytest.mark.integration


@pytest.fixture
def use_test_connection(synthetic_bathymetry, monkeypatch):
    """Make the command use the test transaction instead of opening a connection."""

    @contextlib.contextmanager
    def connect(**kwargs):
        yield synthetic_bathymetry

    monkeypatch.setattr(check_depths.db, "connect", connect)
    return synthetic_bathymetry


def test_report_from_synthetic_grids(use_test_connection, tmp_path, capsys):
    # See tests/integration/conftest.py: SYNTH_FINE (0.5 degree) over the north-west
    # coarse pixel, SYNTH_COARSE (1 degree) elsewhere.
    points = [
        ("fine", 100.25, -10.75, 100),  # SYNTH_FINE value -120: 120 m
        ("coarse", 101.5, -10.5, 250),  # SYNTH_COARSE value -200: 200 m
        ("land", 103.5, -10.5, 30),  # SYNTH_COARSE value 5: land
        ("outside", 120.0, 0.0, 70),
    ]
    path = tmp_path / "points.geojson"
    path.write_text(
        json.dumps(
            {
                "type": "FeatureCollection",
                "features": [
                    {
                        "type": "Feature",
                        "properties": {"name": n, "depth_m": d},
                        "geometry": {"type": "Point", "coordinates": [lon, lat]},
                    }
                    for n, lon, lat, d in points
                ],
            }
        )
    )

    now = datetime(2026, 12, 13, tzinfo=UTC)
    assert check_depths.main(["--points", str(path)], now=now) == 0

    out = capsys.readouterr().out
    assert (
        '| fine | 100.2500 | -10.7500 | 100.0 | 120.0 | +20.0 | +20.0 % | SYNTH_FINE, 1800" |'
        in out
    )
    assert (
        '| coarse | 101.5000 | -10.5000 | 250.0 | 200.0 | -50.0 | -20.0 % | SYNTH_COARSE, 3600" |'
        in out
    )
    assert "| land | 103.5000 | -10.5000 | 30.0 | land (+5.0 m elevation) | – | – |" in out
    assert "| outside | 120.0000 | 0.0000 | 70.0 | out of coverage | – | – | – |" in out
    assert "- Compared (sea in the grid): 2" in out
    assert "- Mean difference (bias): -15.0 m" in out
    assert "- Median absolute relative difference: 20.0 %" in out


def test_missing_table_is_reported(conn, monkeypatch, tmp_path, capsys):
    @contextlib.contextmanager
    def connect(**kwargs):
        yield conn

    monkeypatch.setattr(check_depths.db, "connect", connect)
    conn.execute("DROP TABLE IF EXISTS marsad.bathymetry")
    path = tmp_path / "points.geojson"
    path.write_text(
        json.dumps(
            {
                "type": "FeatureCollection",
                "features": [
                    {
                        "type": "Feature",
                        "properties": {"name": "a", "depth_m": 10},
                        "geometry": {"type": "Point", "coordinates": [1, 2]},
                    }
                ],
            }
        )
    )
    assert check_depths.main(["--points", str(path)]) == 2
    assert "marsad-load-bathymetry" in capsys.readouterr().err
