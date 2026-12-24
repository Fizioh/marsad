"""Talk to the ``mcp`` service of Docker Compose over streamable HTTP, like a remote client.

Runs only when ``MARSAD_MCP_URL`` is set, for example after ``docker compose up -d --wait``:

    MARSAD_MCP_URL=http://127.0.0.1:8000/mcp pytest -m e2e

The database of a fresh Compose stack has no data loaded, so the lookups must answer that
the data is missing: proof that the container reached PostGIS with the read-only account.
"""

import asyncio
import os

import pytest
from mcp import Client

pytestmark = pytest.mark.e2e

URL = os.getenv("MARSAD_MCP_URL")


@pytest.fixture
def url():
    if not URL:
        pytest.skip("MARSAD_MCP_URL is not set (start the stack with docker compose up)")
    return URL


def session(url, steps):
    async def run():
        async with Client(url, read_timeout_seconds=30) as client:
            return [await step(client) for step in steps]

    return asyncio.run(run())


def test_http_server_lists_the_tools_and_reaches_the_database(url):
    tools, depth, zone = session(
        url,
        [
            lambda c: c.list_tools(),
            lambda c: c.call_tool("depth_at", {"longitude": 56.5, "latitude": 25.5}),
            lambda c: c.call_tool("maritime_zone_at", {"longitude": 56.5, "latitude": 25.5}),
        ],
    )
    assert {t.name for t in tools.tools} == {
        "next_passes",
        "available_images",
        "past_passes",
        "depth_at",
        "maritime_zone_at",
    }
    for result in (depth, zone):
        text = result.content[0].text
        assert "database is unreachable" not in text, text
        if result.is_error:
            assert "run marsad-load-" in text, text


def test_http_server_refuses_out_of_bounds_requests(url):
    (point, zone) = session(
        url,
        [
            lambda c: c.call_tool("depth_at", {"longitude": 200, "latitude": 0}),
            lambda c: c.call_tool(
                "next_passes",
                {
                    "zone": {
                        "type": "Polygon",
                        "coordinates": [[[0, 0], [20, 0], [20, 20], [0, 20], [0, 0]]],
                    }
                },
            ),
        ],
    )
    assert point.is_error
    assert "validation error" in point.content[0].text
    assert zone.is_error
    assert "limit is 100" in zone.content[0].text
