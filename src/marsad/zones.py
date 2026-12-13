"""Maritime zones (EEZ and territorial sea) stored in ``marsad.maritime_zones``.

``marsad.maritime_zone_coverage`` records the area each loaded layer was clipped to, so a
lookup can tell "no zone here" (high seas) from "no data loaded here" (out of coverage).
"""

from __future__ import annotations

import psycopg

ZONE_TYPES = ("territorial_sea", "eez")

DDL = """
CREATE SCHEMA IF NOT EXISTS marsad;
CREATE TABLE IF NOT EXISTS marsad.maritime_zones (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    zone_type text NOT NULL CHECK (zone_type IN ('territorial_sea', 'eez')),
    name text NOT NULL,
    sovereign text,
    territory text,
    mrgid integer,
    pol_type text,
    source text NOT NULL,
    geom geometry(MultiPolygon, 4326) NOT NULL
);
CREATE INDEX IF NOT EXISTS maritime_zones_geom_gist
    ON marsad.maritime_zones USING gist (geom);
CREATE INDEX IF NOT EXISTS maritime_zones_source_idx ON marsad.maritime_zones (source);
COMMENT ON TABLE marsad.maritime_zones IS
    'EEZ and territorial sea polygons in EPSG:4326, clipped to the loaded area.';

CREATE TABLE IF NOT EXISTS marsad.maritime_zone_coverage (
    source text PRIMARY KEY,
    zone_type text NOT NULL CHECK (zone_type IN ('territorial_sea', 'eez')),
    extent geometry(Polygon, 4326) NOT NULL,
    loaded_at timestamptz NOT NULL DEFAULT now()
);
COMMENT ON TABLE marsad.maritime_zone_coverage IS
    'Area each maritime zone source was loaded for. Outside it, lookups have no data.';
"""


def ensure_schema(conn: psycopg.Connection) -> None:
    """Create the maritime zone tables and indexes if they do not exist."""
    conn.execute(DDL)
