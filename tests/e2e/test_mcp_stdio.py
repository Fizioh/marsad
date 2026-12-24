"""Start ``marsad-mcp`` as a subprocess and talk to it over stdio, like a desktop client.

The orbital element and SATCAT caches are pre-filled (from tests/fixtures), so no
request reaches CelesTrak, and the database settings point at a closed port.
"""

import asyncio
import dataclasses
import os
import sys
from datetime import UTC, datetime

import pytest
from mcp import Client, StdioServerParameters

from marsad.orbits.celestrak import _write_cache, cache_path
from tle_samples import fill_satcat_cache

pytestmark = pytest.mark.e2e

DEMO_ZONE = {
    "type": "Polygon",
    "coordinates": [[[54.0, 22.0], [60.0, 22.0], [60.0, 27.0], [54.0, 27.0], [54.0, 22.0]]],
}


@pytest.fixture
def server_params(tmp_path, fixture_tles):
    now = datetime.now(UTC)
    for norad_id, tle in fixture_tles.items():
        _write_cache(cache_path(norad_id, tmp_path), dataclasses.replace(tle, fetched_at=now))
    fill_satcat_cache(tmp_path, now)
    env = {
        **os.environ,
        "MARSAD_DATA_DIR": str(tmp_path),
        "POSTGRES_HOST": "127.0.0.1",
        "POSTGRES_PORT": "9",  # discard port: nothing listens there
    }
    return StdioServerParameters(
        command=sys.executable, args=["-m", "marsad.server"], env=env, cwd=str(tmp_path)
    )


def session(params, steps):
    async def run():
        async with Client(params, read_timeout_seconds=60) as client:
            return [await step(client) for step in steps]

    return asyncio.run(run())


def test_stdio_server_lists_tools_and_answers(server_params):
    tools, passes, depth = session(
        server_params,
        [
            lambda c: c.list_tools(),
            lambda c: c.call_tool(
                "next_passes",
                {
                    "zone": DEMO_ZONE,
                    "satellites": ["sentinel-2"],
                    "horizon_days": 2,
                    "start": "2026-12-13T00:00:00Z",
                },
            ),
            lambda c: c.call_tool("depth_at", {"longitude": 56.5, "latitude": 25.5}),
        ],
    )
    assert {t.name for t in tools.tools} == {
        "next_passes",
        "available_images",
        "past_passes",
        "depth_at",
        "maritime_zone_at",
    }
    assert not passes.is_error, passes.content[0].text
    assert passes.structured_content["result"]
    assert depth.is_error
    assert "database is unreachable" in depth.content[0].text


def test_stdio_server_predicts_landsat_passes(server_params):
    (passes,) = session(
        server_params,
        [
            lambda c: c.call_tool(
                "next_passes",
                {
                    "zone": DEMO_ZONE,
                    "satellites": ["landsat"],
                    "horizon_days": 4,
                    "start": "2026-12-13T00:00:00Z",
                },
            ),
        ],
    )
    assert not passes.is_error, passes.content[0].text
    result = passes.structured_content["result"]
    assert {p["satellite"] for p in result} == {"LANDSAT-8", "LANDSAT-9"}
    assert {p["sensor"] for p in result} == {"landsat-oli"}


def test_stdio_server_predicts_nisar_passes(server_params):
    (passes,) = session(
        server_params,
        [
            lambda c: c.call_tool(
                "next_passes",
                {
                    "zone": DEMO_ZONE,
                    "satellites": ["nisar"],
                    "horizon_days": 6,
                    "start": "2026-12-13T00:00:00Z",
                },
            ),
        ],
    )
    assert not passes.is_error, passes.content[0].text
    result = passes.structured_content["result"]
    assert {p["satellite"] for p in result} == {"NISAR"}
    assert {p["orbit_direction"] for p in result} == {"ascending", "descending"}


def test_stdio_server_predicts_viirs_passes(server_params):
    (passes,) = session(
        server_params,
        [
            lambda c: c.call_tool(
                "next_passes",
                {
                    "zone": DEMO_ZONE,
                    "satellites": ["viirs"],
                    "horizon_days": 1,
                    "start": "2026-12-13T00:00:00Z",
                },
            ),
        ],
    )
    assert not passes.is_error, passes.content[0].text
    result = passes.structured_content["result"]
    assert {p["satellite"] for p in result} == {"NOAA-20", "NOAA-21"}
