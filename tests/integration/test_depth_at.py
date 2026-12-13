"""depth_at against synthetic rasters (see conftest.py for the grids)."""

import pytest

from marsad.bathymetry import DepthResult, depth_at
from marsad.models import DataNotLoadedError

pytestmark = pytest.mark.integration


def test_point_at_sea_returns_a_positive_depth(synthetic_bathymetry) -> None:
    result = depth_at(101.5, -10.5, conn=synthetic_bathymetry)
    assert result == DepthResult(
        longitude=101.5,
        latitude=-10.5,
        status="sea",
        depth_m=200.0,
        elevation_m=-200.0,
        source="SYNTH_COARSE",
        resolution_arcsec=3600.0,
    )


def test_finest_grid_wins(synthetic_bathymetry) -> None:
    result = depth_at(100.25, -10.25, conn=synthetic_bathymetry)
    assert (result.depth_m, result.source, result.resolution_arcsec) == (
        110.0,
        "SYNTH_FINE",
        1800.0,
    )


def test_nodata_in_the_fine_grid_falls_back_to_the_coarse_one(synthetic_bathymetry) -> None:
    result = depth_at(100.75, -10.25, conn=synthetic_bathymetry)
    assert (result.status, result.depth_m, result.source) == ("sea", 100.0, "SYNTH_COARSE")


def test_point_on_land(synthetic_bathymetry) -> None:
    result = depth_at(103.5, -10.5, conn=synthetic_bathymetry)
    assert result.status == "land"
    assert result.depth_m is None
    assert result.elevation_m == 5.0
    assert result.source == "SYNTH_COARSE"


def test_zero_elevation_counts_as_land(synthetic_bathymetry) -> None:
    result = depth_at(101.5, -11.5, conn=synthetic_bathymetry)
    assert (result.status, result.depth_m, result.elevation_m) == ("land", None, 0.0)


def test_nodata_pixel_is_out_of_coverage(synthetic_bathymetry) -> None:
    result = depth_at(102.5, -11.5, conn=synthetic_bathymetry)
    assert result.status == "out_of_coverage"
    assert result.depth_m is None and result.elevation_m is None and result.source is None


def test_point_outside_every_grid_is_out_of_coverage(synthetic_bathymetry) -> None:
    result = depth_at(56.3, 25.3, conn=synthetic_bathymetry)
    assert result == DepthResult(longitude=56.3, latitude=25.3, status="out_of_coverage")


def test_point_on_a_pixel_edge_returns_a_neighbouring_value(synthetic_bathymetry) -> None:
    result = depth_at(101.0, -12.5, conn=synthetic_bathymetry)
    assert result.status == "sea"
    assert result.depth_m in (1.0, 2.0)


def test_missing_table_raises_a_clear_error(conn) -> None:
    conn.execute("DROP TABLE IF EXISTS marsad.bathymetry")
    with pytest.raises(DataNotLoadedError, match="marsad-load-bathymetry"):
        depth_at(56.3, 25.3, conn=conn)
