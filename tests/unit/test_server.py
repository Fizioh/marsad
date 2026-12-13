"""The MCP server, called in-process through an MCP client."""

import asyncio
import json
from typing import Any

import pytest
from mcp import Client

from marsad.server import MAX_ZONE_AREA_DEG2, create_server

from .conftest import DEMO_ZONE, T0


def call(server, tool: str, arguments: dict[str, Any]):
    async def run():
        async with Client(server) as client:
            return await client.call_tool(tool, arguments)

    return asyncio.run(run())


def list_tools(server):
    async def run():
        async with Client(server) as client:
            return (await client.list_tools()).tools

    return asyncio.run(run())


@pytest.fixture(scope="module")
def server(tle_source):
    return create_server(tle_source=tle_source)


def test_server_lists_the_three_read_only_tools(server):
    tools = {tool.name: tool for tool in list_tools(server)}
    assert set(tools) == {"next_passes", "depth_at", "maritime_zone_at"}
    for tool in tools.values():
        assert tool.description
        assert tool.output_schema is not None
        assert tool.annotations.read_only_hint is True


def test_point_tools_describe_their_coordinates(server):
    tools = {tool.name: tool for tool in list_tools(server)}
    for name in ("depth_at", "maritime_zone_at"):
        properties = tools[name].input_schema["properties"]
        assert properties["longitude"]["maximum"] == 180
        assert properties["latitude"]["minimum"] == -90
        assert "WGS84" in properties["longitude"]["description"]


def test_next_passes_returns_sorted_structured_passes(server):
    result = call(
        server,
        "next_passes",
        {
            "zone": DEMO_ZONE,
            "satellites": ["sentinel-2"],
            "horizon_days": 3,
            "start": T0.isoformat(),
        },
    )
    assert not result.is_error
    passes = result.structured_content["result"]
    assert passes, "the demonstration area is seen by Sentinel-2 within 3 days"
    assert [p["start"] for p in passes] == sorted(p["start"] for p in passes)
    assert {p["sensor"] for p in passes} == {"s2-msi"}
    assert json.loads(result.content[0].text)


def test_next_passes_defaults_to_both_families(server):
    result = call(server, "next_passes", {"zone": DEMO_ZONE, "start": T0.isoformat()})
    assert not result.is_error
    sensors = {p["sensor"] for p in result.structured_content["result"]}
    assert sensors == {"s1-iw", "s2-msi"}


def test_next_passes_uses_the_injected_satcat_status(tle_source):
    from marsad.orbits.satcat import SatcatRecord

    def status_source(norad_ids):
        return {42063: SatcatRecord(42063, "SENTINEL-2B", "-", fetched_at=T0)}

    custom = create_server(tle_source=tle_source, status_source=status_source)
    arguments = {"zone": DEMO_ZONE, "satellites": ["sentinel-2"], "start": T0.isoformat()}
    result = call(custom, "next_passes", arguments)
    assert not result.is_error
    satellites = {p["satellite"] for p in result.structured_content["result"]}
    assert "SENTINEL-2B" not in satellites
    assert satellites


def test_next_passes_accepts_a_zone_split_at_the_antimeridian(server):
    zone = {
        "type": "MultiPolygon",
        "coordinates": [
            [[[175, -25], [180, -25], [180, -15], [175, -15], [175, -25]]],
            [[[-180, -25], [-175, -25], [-175, -15], [-180, -15], [-180, -25]]],
        ],
    }
    result = call(
        server,
        "next_passes",
        {"zone": zone, "satellites": ["sentinel-1"], "horizon_days": 3, "start": T0.isoformat()},
    )
    assert not result.is_error, result.content[0].text
    assert result.structured_content["result"]


@pytest.mark.parametrize(
    ("arguments", "message"),
    [
        ({"satellites": ["landsat-9"]}, "landsat-9"),
        ({"horizon_days": 30}, "horizon_days"),
        ({"start": "2026-12-13T00:00:00"}, "start"),
        (
            {"zone": {"type": "Point", "coordinates": [56, 25]}},
            "Polygon or MultiPolygon",
        ),
        (
            {
                "zone": {
                    "type": "Polygon",
                    "coordinates": [[[0, 0], [20, 0], [20, 20], [0, 20], [0, 0]]],
                }
            },
            f"limit is {MAX_ZONE_AREA_DEG2:.0f}",
        ),
    ],
)
def test_next_passes_rejects_invalid_input_with_a_clear_error(server, arguments, message):
    result = call(server, "next_passes", {"zone": DEMO_ZONE, **arguments})
    assert result.is_error
    assert message in result.content[0].text


@pytest.mark.parametrize("tool", ["depth_at", "maritime_zone_at"])
@pytest.mark.parametrize(("longitude", "latitude"), [(200, 0), (0, -91), (-180.5, 10)])
def test_point_tools_reject_out_of_range_coordinates(server, tool, longitude, latitude):
    result = call(server, tool, {"longitude": longitude, "latitude": latitude})
    assert result.is_error
    assert "validation error" in result.content[0].text


@pytest.mark.parametrize("tool", ["depth_at", "maritime_zone_at"])
def test_point_tools_report_an_unreachable_database(server, tool, monkeypatch):
    monkeypatch.setenv("POSTGRES_HOST", "127.0.0.1")
    monkeypatch.setenv("POSTGRES_PORT", "9")  # discard port: nothing listens there
    result = call(server, tool, {"longitude": 56.5, "latitude": 25.5})
    assert result.is_error
    assert "database is unreachable" in result.content[0].text


def test_zone_names_are_resolved_from_the_database(server, monkeypatch):
    monkeypatch.setenv("POSTGRES_HOST", "127.0.0.1")
    monkeypatch.setenv("POSTGRES_PORT", "9")
    result = call(server, "next_passes", {"zone": "Omani Exclusive Economic Zone"})
    assert result.is_error
    assert "database is unreachable" in result.content[0].text


def test_next_passes_rejects_a_polygon_with_too_many_vertices(server):
    import math

    from marsad.server import MAX_ZONE_VERTICES

    n = MAX_ZONE_VERTICES + 10
    ring = [
        [56 + math.cos(2 * math.pi * i / n), 25 + math.sin(2 * math.pi * i / n)] for i in range(n)
    ]
    ring.append(ring[0])
    result = call(server, "next_passes", {"zone": {"type": "Polygon", "coordinates": [ring]}})
    assert result.is_error
    assert f"the limit is {MAX_ZONE_VERTICES}" in result.content[0].text


def test_next_passes_rejects_too_many_satellites(server):
    from marsad.server import MAX_SATELLITES

    satellites = ["sentinel-2"] * (MAX_SATELLITES + 1)
    result = call(server, "next_passes", {"zone": DEMO_ZONE, "satellites": satellites})
    assert result.is_error
    assert "satellites" in result.content[0].text


def test_next_passes_rejects_an_overlong_zone_name(server):
    from marsad.server import MAX_ZONE_NAME_LENGTH

    result = call(server, "next_passes", {"zone": "x" * (MAX_ZONE_NAME_LENGTH + 1)})
    assert result.is_error
    assert "zone" in result.content[0].text


def test_point_tools_report_a_cancelled_query(server, monkeypatch):
    import psycopg.errors

    from marsad import server as server_module

    def slow(*_args, **_kwargs):
        raise psycopg.errors.QueryCanceled("canceling statement due to statement timeout")

    monkeypatch.setattr(server_module, "depth_at", slow)
    result = call(create_server(), "depth_at", {"longitude": 56.5, "latitude": 25.5})
    assert result.is_error
    assert "took too long" in result.content[0].text


def test_lookups_open_read_only_connections(monkeypatch):
    """depth_at, maritime_zone_at and zone_geometry never use the owner account."""
    from marsad import bathymetry, db, zones

    seen = []

    class Stop(Exception):
        pass

    def fake_connect(**kwargs):
        seen.append(kwargs)
        raise Stop

    monkeypatch.setattr(db, "connect", fake_connect)
    for lookup in (
        lambda: bathymetry.depth_at(56, 25),
        lambda: zones.maritime_zone_at(56, 25),
        lambda: zones.zone_geometry("Omani Exclusive Economic Zone"),
    ):
        with pytest.raises(Stop):
            lookup()
    assert [kwargs.get("read_only") for kwargs in seen] == [True, True, True]


def test_main_refuses_an_invalid_statement_timeout(monkeypatch):
    from marsad.server import main

    monkeypatch.setenv("MARSAD_STATEMENT_TIMEOUT_MS", "0")
    with pytest.raises(SystemExit) as excinfo:
        main(["--transport", "stdio"])
    assert excinfo.value.code == 2
