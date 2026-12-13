"""Loading synthetic zones into marsad.maritime_zones (rolled back after each test)."""

import pytest

from marsad.config import BBox
from marsad.loaders.zones import load_zones, parse_zone
from zone_samples import EEZ_A, EEZ_JOINT, feature, square

pytestmark = pytest.mark.integration

BBOX = BBox(10, 10, 13, 12)


def test_load_zones_clips_repairs_and_records_coverage(conn) -> None:
    bowtie = {
        "type": "Polygon",
        "coordinates": [[[10, 10], [11, 11], [11, 10], [10, 11], [10, 10]]],  # self-crossing
    }
    items = [
        parse_zone(EEZ_A, "eez"),
        parse_zone(feature(square(12.5, 11, 20, 20), geoname="Too big"), "eez"),  # clipped
        parse_zone(feature(square(50, 50, 51, 51), geoname="Elsewhere"), "eez"),  # dropped
        parse_zone(feature(bowtie, geoname="Bowtie"), "eez"),
    ]
    assert load_zones(conn, items, "TEST:eez", "eez", BBOX) == 3

    rows = dict(
        conn.execute(
            "SELECT name, ST_AsText(ST_Envelope(geom)) FROM marsad.maritime_zones "
            "WHERE source = 'TEST:eez'"
        ).fetchall()
    )
    assert set(rows) == {"Atlantis Exclusive Economic Zone", "Too big", "Bowtie"}
    assert rows["Too big"] == "POLYGON((12.5 11,12.5 12,13 12,13 11,12.5 11))"

    valid = conn.execute(
        "SELECT bool_and(ST_IsValid(geom)), bool_and(GeometryType(geom) = 'MULTIPOLYGON') "
        "FROM marsad.maritime_zones WHERE source = 'TEST:eez'"
    ).fetchone()
    assert valid == (True, True)

    coverage = conn.execute(
        "SELECT zone_type, ST_AsText(extent) FROM marsad.maritime_zone_coverage "
        "WHERE source = 'TEST:eez'"
    ).fetchone()
    assert coverage == ("eez", "POLYGON((10 10,10 12,13 12,13 10,10 10))")


def test_load_zones_replaces_previous_rows(conn) -> None:
    load_zones(conn, [parse_zone(EEZ_A, "eez")], "TEST:eez", "eez", BBOX)
    load_zones(conn, [parse_zone(EEZ_JOINT, "eez")], "TEST:eez", "eez", BBOX)
    names = conn.execute(
        "SELECT name, sovereign FROM marsad.maritime_zones WHERE source = 'TEST:eez'"
    ).fetchall()
    assert names == [("Joint regime area: Atlantis / Lemuria", "Atlantis / Lemuria")]


def test_geometry_column_has_a_gist_index(conn) -> None:
    load_zones(conn, [], "TEST:eez", "eez", BBOX)
    row = conn.execute(
        "SELECT indexdef FROM pg_indexes WHERE schemaname = 'marsad' "
        "AND indexname = 'maritime_zones_geom_gist'"
    ).fetchone()
    assert row is not None and "gist (geom)" in row[0]
