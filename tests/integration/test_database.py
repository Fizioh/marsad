"""Checks that the local PostGIS database started by Docker Compose is usable.

These tests need a running database (`docker compose up -d`). They are skipped
when it cannot be reached, so `pytest` still works without Docker, unless
MARSAD_REQUIRE_DB=1 is set (as in CI), in which case they fail.
"""

import os
from collections.abc import Iterator
from pathlib import Path

import pytest

psycopg = pytest.importorskip("psycopg")

pytestmark = pytest.mark.integration


def _env_file() -> dict[str, str]:
    """Read KEY=VALUE pairs from the .env file at the repository root, if any."""
    path = Path(__file__).resolve().parents[2] / ".env"
    if not path.is_file():
        return {}
    pairs = {}
    for line in path.read_text().splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            key, value = line.split("=", 1)
            pairs[key.strip()] = value.strip()
    return pairs


def _setting(name: str, default: str = "") -> str:
    return os.getenv(name) or _env_file().get(name) or default


def _dsn() -> str:
    return (
        f"host={_setting('POSTGRES_HOST', 'localhost')} "
        f"port={_setting('POSTGRES_PORT', '5432')} "
        f"dbname={_setting('POSTGRES_DB', 'marsad')} "
        f"user={_setting('POSTGRES_USER', 'marsad')} "
        f"password={_setting('POSTGRES_PASSWORD')}"
    )


@pytest.fixture(scope="module")
def conn() -> Iterator["psycopg.Connection"]:
    try:
        connection = psycopg.connect(_dsn(), connect_timeout=3)
    except psycopg.OperationalError as exc:
        if os.getenv("MARSAD_REQUIRE_DB") == "1":
            pytest.fail(f"PostGIS is not reachable: {exc}")
        pytest.skip(f"PostGIS is not reachable: {exc}")
    with connection:
        yield connection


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
