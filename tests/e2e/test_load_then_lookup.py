"""End to end: run the loader commands with mocked downloads, then call the lookups.

The commands run their real code path (HTTP download, file parsing, loading into PostGIS)
against the Compose database. Only the network is mocked, and the database connection is
the test's rolled back transaction, so nothing a developer has loaded is changed.
"""

import contextlib
import json
import zipfile

import httpx
import numpy as np
import pytest

from marsad.bathymetry import depth_at
from marsad.loaders import bathymetry as bathymetry_loader
from marsad.loaders import zones as zones_loader
from marsad.zones import maritime_zone_at
from zone_samples import EEZ_A, TS_A, collection

pytest.importorskip("rasterio", exc_type=ImportError)

pytestmark = [pytest.mark.integration, pytest.mark.e2e]


@pytest.fixture
def use_test_connection(conn, monkeypatch):
    """Make the commands use the test transaction instead of opening a connection."""

    @contextlib.contextmanager
    def connect():
        yield conn

    monkeypatch.setattr(bathymetry_loader.db, "connect", connect)
    monkeypatch.setattr(zones_loader.db, "connect", connect)
    conn.execute("DROP TABLE IF EXISTS marsad.bathymetry")
    conn.execute("DROP TABLE IF EXISTS marsad.maritime_zones, marsad.maritime_zone_coverage")
    return conn


def test_load_bathymetry_command_then_depth_at(use_test_connection, make_geotiff, tmp_path):
    # A GEBCO-like archive: 15 arc-second pixels, elevations positive up.
    values = np.full((8, 8), -40, dtype="int16")
    values[:, 6:] = 12  # a strip of land on the east side
    tif = make_geotiff(values, west=10, north=12, res=1 / 240)
    archive = tmp_path / "remote.zip"
    with zipfile.ZipFile(archive, "w") as zf:
        zf.write(tif, "gebco_2026_n90.0_s0.0_w0.0_e90.0.tif")
    payload = archive.read_bytes()
    transport = httpx.MockTransport(lambda request: httpx.Response(200, content=payload))

    code = bathymetry_loader.main(
        ["--data-dir", str(tmp_path / "cache"), "--bbox", "10", "11.9", "10.1", "12"],
        transport=transport,
    )
    assert code == 0

    sea = depth_at(10.001, 11.999, conn=use_test_connection)
    assert (sea.status, sea.depth_m, sea.source) == ("sea", 40.0, "GEBCO_2026")
    assert sea.resolution_arcsec == pytest.approx(15.0)
    land = depth_at(10.0302, 11.999, conn=use_test_connection)
    assert (land.status, land.elevation_m) == ("land", 12.0)
    assert depth_at(10.05, 11.95, conn=use_test_connection).status == "out_of_coverage"


def test_load_zones_command_then_maritime_zone_at(use_test_connection, tmp_path):
    def handler(request: httpx.Request) -> httpx.Response:
        layer = request.url.params["typeName"]
        body = collection(EEZ_A) if layer == "MarineRegions:eez" else collection(TS_A)
        return httpx.Response(200, content=json.dumps(body))

    code = zones_loader.main(
        ["--data-dir", str(tmp_path), "--bbox", "9", "9", "14", "13"],
        transport=httpx.MockTransport(handler),
    )
    assert code == 0

    conn = use_test_connection
    assert maritime_zone_at(10.2, 11, conn=conn).zone_type == "territorial_sea"
    eez = maritime_zone_at(11, 11, conn=conn)
    assert (eez.zone_type, eez.sovereign, eez.source) == ("eez", "Atlantis", "MarineRegions:eez")
    assert maritime_zone_at(13, 11, conn=conn).zone_type == "high_seas"
    assert maritime_zone_at(20, 20, conn=conn).zone_type == "out_of_coverage"
