"""depth_at against synthetic rasters (see conftest.py for the grids)."""

import pytest

from marsad import bathymetry
from marsad.bathymetry import DepthResult, depth_at
from marsad.models import DataNotLoadedError

from .conftest import insert_raster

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


@pytest.mark.parametrize(
    ("lon", "lat", "elevation"),
    [
        (104.0, -10.5, 5.0),
        (104.0, -12.5, -4.0),
        (101.5, -13.0, -2.0),
        (104.0, -13.0, -4.0),
        (100.0, -12.5, -1.0),
        (102.5, -10.0, -300.0),
    ],
    ids=[
        "east edge",
        "east edge, last row",
        "south edge",
        "south-east corner",
        "west edge",
        "north edge",
    ],
)
def test_outer_edges_of_a_grid_are_inside(synthetic_bathymetry, lon, lat, elevation) -> None:
    result = depth_at(lon, lat, conn=synthetic_bathymetry)
    assert (result.elevation_m, result.source) == (elevation, "SYNTH_COARSE")


@pytest.mark.parametrize(
    ("lon", "lat"),
    [(104.0001, -10.5), (101.5, -13.0001), (99.9999, -11.5), (101.5, -9.9999)],
    ids=["east", "south", "west", "north"],
)
def test_point_just_outside_a_grid_is_out_of_coverage(synthetic_bathymetry, lon, lat) -> None:
    assert depth_at(lon, lat, conn=synthetic_bathymetry).status == "out_of_coverage"


def test_point_on_a_vertical_pixel_edge_takes_the_pixel_to_the_east(synthetic_bathymetry):
    assert depth_at(101.0, -12.5, conn=synthetic_bathymetry).elevation_m == -2.0
    assert depth_at(103.0, -12.5, conn=synthetic_bathymetry).elevation_m == -4.0


def test_point_on_a_horizontal_pixel_edge_takes_the_pixel_to_the_south(synthetic_bathymetry):
    assert depth_at(100.5, -12.0, conn=synthetic_bathymetry).elevation_m == -1.0
    assert depth_at(101.5, -11.0, conn=synthetic_bathymetry).elevation_m == 0.0


def test_pixel_corner_takes_the_pixel_to_the_south_east(synthetic_bathymetry):
    assert depth_at(101.0, -12.0, conn=synthetic_bathymetry).elevation_m == -2.0


def test_outer_edge_of_a_finer_grid_wins_over_a_coarser_grid(synthetic_bathymetry):
    result = depth_at(101.0, -10.75, conn=synthetic_bathymetry)
    assert (result.elevation_m, result.source) == (-130.0, "SYNTH_FINE")


def test_edges_that_are_not_exact_in_binary_follow_the_same_rule(conn) -> None:
    """GEBCO pixels are 1/240 degree: their edges are not exact binary fractions."""
    bathymetry.ensure_schema(conn)
    conn.execute("DELETE FROM marsad.bathymetry")
    res = 1 / 240
    width = 40
    values = [[-(col + 1) for col in range(width)], [-(col + 101) for col in range(width)]]
    insert_raster(conn, "SYNTH_15S", values, west=54.1, north=25.3, res=res)
    for col in range(width + 1):
        lon = 54.1 + col * res
        expected = -(min(col, width - 1) + 1)
        assert depth_at(lon, 25.3 - res / 2, conn=conn).elevation_m == expected, col
    for row, expected in ((0, -1), (1, -101), (2, -101)):
        assert depth_at(54.1 + res / 2, 25.3 - row * res, conn=conn).elevation_m == expected, row


def test_tile_seams_follow_the_pixel_rule(conn) -> None:
    """A grid cut into tiles answers as if it were one raster."""
    bathymetry.ensure_schema(conn)
    conn.execute("DELETE FROM marsad.bathymetry")
    # One 4 x 2 grid of 1-degree pixels from lon 10, lat 20, cut into four 2 x 1 tiles.
    grid = [[-1, -2, -3, -4], [-5, -6, -7, -8]]
    for row in range(2):
        for col in (0, 2):
            block = [grid[row][col : col + 2]]
            insert_raster(conn, "SYNTH_TILED", block, west=10 + col, north=20 - row, res=1.0)
    assert depth_at(12.0, 19.5, conn=conn).elevation_m == -3.0
    assert depth_at(10.5, 19.0, conn=conn).elevation_m == -5.0
    assert depth_at(12.0, 19.0, conn=conn).elevation_m == -7.0
    assert depth_at(14.0, 18.0, conn=conn).elevation_m == -8.0


def test_missing_table_raises_a_clear_error(conn) -> None:
    conn.execute("DROP TABLE IF EXISTS marsad.bathymetry")
    with pytest.raises(DataNotLoadedError, match="marsad-load-bathymetry"):
        depth_at(56.3, 25.3, conn=conn)
