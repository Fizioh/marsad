"""Loading a synthetic grid into marsad.bathymetry (rolled back after each test)."""

import numpy as np
import pytest

from marsad.loaders.bathymetry import Grid, load_grid

pytestmark = pytest.mark.integration


def test_load_grid_writes_tiles_with_georeferencing(conn) -> None:
    values = -np.arange(1, 13, dtype="int16").reshape(3, 4)  # -1 .. -12
    values[2, 3] = -32768  # one nodata pixel
    grid = Grid(values, west=100.0, north=-10.0, res_x=0.5, res_y=0.5, nodata=-32768)

    assert load_grid(conn, grid, "TEST", tile_size=2) == 4

    rows = conn.execute(
        """
        SELECT ST_Width(rast), ST_Height(rast), ST_UpperLeftX(rast), ST_UpperLeftY(rast),
               ST_ScaleX(rast), ST_ScaleY(rast), ST_SRID(rast), ST_BandPixelType(rast, 1),
               ST_BandNoDataValue(rast, 1)
        FROM marsad.bathymetry WHERE source = 'TEST' ORDER BY 4 DESC, 3
        """
    ).fetchall()
    assert rows[0] == (2, 2, 100.0, -10.0, 0.5, -0.5, 4326, "16BSI", -32768.0)
    assert rows[3][:4] == (2, 1, 101.0, -11.0)

    def value_at(lon, lat):
        return conn.execute(
            "SELECT ST_Value(rast, 1, ST_SetSRID(ST_MakePoint(%s, %s), 4326)) "
            "FROM marsad.bathymetry WHERE source = 'TEST' "
            "AND ST_Intersects(rast, ST_SetSRID(ST_MakePoint(%s, %s), 4326))",
            (lon, lat, lon, lat),
        ).fetchone()[0]

    assert value_at(100.25, -10.25) == -1
    assert value_at(101.75, -10.75) == -8
    assert value_at(101.25, -11.25) == -11
    assert value_at(101.75, -11.25) is None  # nodata


def test_load_grid_replaces_previous_tiles_and_skips_empty_ones(conn) -> None:
    nodata = np.full((2, 4), -32768, dtype="int16")
    nodata[0, 0] = -5
    grid = Grid(nodata, west=0.0, north=0.0, res_x=1.0, res_y=1.0, nodata=-32768)
    load_grid(conn, grid, "TEST", tile_size=2)
    assert load_grid(conn, grid, "TEST", tile_size=2) == 1  # right tile is all nodata
    count = conn.execute("SELECT count(*) FROM marsad.bathymetry WHERE source = 'TEST'")
    assert count.fetchone()[0] == 1


def test_load_grid_recreates_the_indexes(conn) -> None:
    grid = Grid(
        values=np.full((2, 2), -5.0, dtype="float32"),
        west=54.0,
        north=27.0,
        res_x=0.5,
        res_y=0.5,
        nodata=-32768.0,
    )
    load_grid(conn, grid, "TEST", tile_size=2)
    names = {
        row[0]
        for row in conn.execute(
            "SELECT indexname FROM pg_indexes WHERE schemaname = 'marsad' "
            "AND tablename = 'bathymetry'"
        )
    }
    assert {"bathymetry_rast_gist", "bathymetry_source_idx"} <= names
