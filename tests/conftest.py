"""Fixtures shared by unit and integration tests."""

from __future__ import annotations

import os
from collections.abc import Iterator
from datetime import UTC, datetime

import pytest


@pytest.fixture(autouse=True)
def offline_celestrak(tmp_path_factory, monkeypatch) -> None:
    """Keep every test away from CelesTrak SATCAT.

    Points ``MARSAD_DATA_DIR`` at a temporary directory with a fresh, all-operational
    SATCAT cache, so the default status source answers from the cache, and makes any
    SATCAT download that does not use a test client fail loudly.
    """
    from marsad.orbits import satcat
    from tle_samples import fill_satcat_cache

    root = tmp_path_factory.mktemp("data")
    fill_satcat_cache(root, datetime.now(UTC))
    monkeypatch.setenv("MARSAD_DATA_DIR", str(root))

    def no_network():
        raise AssertionError("tests must not download from CelesTrak SATCAT")

    monkeypatch.setattr(satcat, "_new_client", no_network)


@pytest.fixture(scope="session")
def db_conn() -> Iterator[object]:
    """A connection to the Compose PostGIS database, in autocommit mode.

    Skipped when the database cannot be reached, unless MARSAD_REQUIRE_DB=1 is set (as in
    CI), in which case the test fails.
    """
    psycopg = pytest.importorskip("psycopg")
    from marsad import db

    try:
        connection = db.connect(autocommit=True, connect_timeout=3)
    except psycopg.OperationalError as exc:
        if os.getenv("MARSAD_REQUIRE_DB") == "1":
            pytest.fail(f"PostGIS is not reachable: {exc}")
        pytest.skip(f"PostGIS is not reachable: {exc}")
    with connection:
        yield connection


@pytest.fixture
def conn(db_conn) -> Iterator[object]:
    """``db_conn`` inside a transaction that is always rolled back.

    Tests can create tables, delete rows and load synthetic data without touching what a
    developer has loaded in the local database.
    """
    with db_conn.transaction(force_rollback=True):
        yield db_conn


@pytest.fixture
def make_geotiff(tmp_path):
    """Return a function that writes a small north-up EPSG:4326 GeoTIFF and its path."""
    rasterio = pytest.importorskip("rasterio", exc_type=ImportError)
    from rasterio.transform import from_origin

    def _make(values, *, west, north, res, nodata=-32768, name="grid.tif"):
        import numpy as np

        array = np.asarray(values, dtype="int16")
        path = tmp_path / name
        with rasterio.open(
            path,
            "w",
            driver="GTiff",
            width=array.shape[1],
            height=array.shape[0],
            count=1,
            dtype="int16",
            crs="EPSG:4326",
            transform=from_origin(west, north, res, res),
            nodata=nodata,
        ) as dst:
            dst.write(array, 1)
        return path

    return _make


@pytest.fixture(scope="session")
def fixture_tles():
    """Real Sentinel element sets from tests/fixtures, keyed by NORAD id."""
    from tle_samples import load_fixture_tles

    return load_fixture_tles()


@pytest.fixture(scope="session")
def tle_source(fixture_tles):
    """Offline replacement for the CelesTrak download, for next_passes(tle_source=...)."""

    def source(norad_id: int):
        return fixture_tles[norad_id]

    return source
