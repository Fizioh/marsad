"""MCP tools that read the database, against the synthetic data of conftest.py."""

import asyncio
import contextlib

import pytest
from mcp import Client

from marsad import bathymetry, db
from marsad.server import create_server

from .conftest import insert_raster

pytestmark = pytest.mark.integration


@pytest.fixture
def use_test_connection(monkeypatch):
    """Make the lookups reuse the test connection, so they see its uncommitted data."""

    def install(conn):
        monkeypatch.setattr(db, "connect", lambda **_: contextlib.nullcontext(conn))

    return install


def call(tool, arguments, **server_options):
    async def run():
        async with Client(create_server(**server_options)) as client:
            return await client.call_tool(tool, arguments)

    return asyncio.run(run())


def test_depth_at_tool_returns_the_depth(synthetic_bathymetry, use_test_connection):
    use_test_connection(synthetic_bathymetry)
    result = call("depth_at", {"longitude": 101.5, "latitude": -10.5})
    assert not result.is_error
    assert result.structured_content["status"] == "sea"
    assert result.structured_content["depth_m"] == 200.0


def test_maritime_zone_at_tool_prefers_the_territorial_sea(synthetic_zones, use_test_connection):
    use_test_connection(synthetic_zones)
    result = call("maritime_zone_at", {"longitude": 10.25, "latitude": 11})
    assert not result.is_error
    assert result.structured_content["zone_type"] == "territorial_sea"
    assert result.structured_content["also_in"][0]["zone_type"] == "eez"


def test_maritime_zone_at_tool_reports_high_seas(synthetic_zones, use_test_connection):
    use_test_connection(synthetic_zones)
    result = call("maritime_zone_at", {"longitude": 13.5, "latitude": 11})
    assert result.structured_content["zone_type"] == "high_seas"


def test_maritime_zone_at_tool_reports_land(synthetic_zones, use_test_connection):
    bathymetry.ensure_schema(synthetic_zones)
    synthetic_zones.execute("DELETE FROM marsad.bathymetry")
    insert_raster(synthetic_zones, "SYNTH_LAND", [[12]], west=13, north=12, res=1.0)
    use_test_connection(synthetic_zones)
    result = call("maritime_zone_at", {"longitude": 13.5, "latitude": 11.5})
    assert not result.is_error
    assert result.structured_content["zone_type"] == "land"
    assert result.structured_content["source"] == "SYNTH_LAND"


def test_next_passes_tool_accepts_a_zone_name(synthetic_zones, use_test_connection, tle_source):
    use_test_connection(synthetic_zones)
    result = call(
        "next_passes",
        {
            "zone": "Atlantis Exclusive Economic Zone",
            "satellites": ["sentinel-1"],
            "horizon_days": 6,
            "start": "2026-12-13T00:00:00Z",
        },
        tle_source=tle_source,
    )
    assert not result.is_error, result.content[0].text
    assert result.structured_content["result"]


def test_next_passes_tool_reports_an_unknown_zone_name(synthetic_zones, use_test_connection):
    use_test_connection(synthetic_zones)
    result = call("next_passes", {"zone": "Atlantis Economic"})
    assert result.is_error
    assert "did you mean: Atlantis Exclusive Economic Zone" in result.content[0].text


def test_lookup_tools_explain_missing_data(conn, use_test_connection):
    conn.execute("DROP TABLE IF EXISTS marsad.bathymetry")
    use_test_connection(conn)
    result = call("depth_at", {"longitude": 56, "latitude": 25})
    assert result.is_error
    assert "run marsad-load-bathymetry" in result.content[0].text
