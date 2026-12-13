"""Checks that the local PostGIS database started by Docker Compose is usable.

These tests need a running database (`docker compose up -d`). They are skipped
when it cannot be reached, so `pytest` still works without Docker, unless
MARSAD_REQUIRE_DB=1 is set (as in CI), in which case they fail. The `conn`
fixture comes from tests/conftest.py.
"""

import pytest

psycopg = pytest.importorskip("psycopg")

pytestmark = pytest.mark.integration


@pytest.mark.parametrize("extension", ["postgis", "postgis_raster"])
def test_extension_is_installed(conn: "psycopg.Connection", extension: str) -> None:
    row = conn.execute(
        "SELECT extversion FROM pg_extension WHERE extname = %s", (extension,)
    ).fetchone()
    assert row is not None, f"extension {extension} is missing"


def test_marsad_schema_exists(conn: "psycopg.Connection") -> None:
    row = conn.execute(
        "SELECT 1 FROM information_schema.schemata WHERE schema_name = 'marsad'"
    ).fetchone()
    assert row is not None


def test_raster_functions_work(conn: "psycopg.Connection") -> None:
    # A 1x1 raster with one band holding -42, read back at its only pixel.
    query = """
        SELECT ST_Value(
            ST_AddBand(ST_MakeEmptyRaster(1, 1, 0, 0, 1), '32BF'::text, -42::double precision),
            1, 1
        )
    """
    value = conn.execute(query).fetchone()[0]
    assert value == -42
