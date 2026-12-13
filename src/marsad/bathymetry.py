"""Bathymetry stored as PostGIS rasters in ``marsad.bathymetry``.

Sign convention: the rasters keep the values of the source grid, which for GEBCO are
*elevations* in metres relative to mean sea level, positive up. Sea floor is therefore
negative in the table. Lookups convert this to a *depth*, positive down.
"""

from __future__ import annotations

import psycopg

TABLE = "marsad.bathymetry"

DDL = """
CREATE SCHEMA IF NOT EXISTS marsad;
CREATE TABLE IF NOT EXISTS marsad.bathymetry (
    rid bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    source text NOT NULL,
    rast raster NOT NULL,
    loaded_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS bathymetry_rast_gist
    ON marsad.bathymetry USING gist (ST_ConvexHull(rast));
CREATE INDEX IF NOT EXISTS bathymetry_source_idx ON marsad.bathymetry (source);
COMMENT ON TABLE marsad.bathymetry IS
    'Elevation grid tiles in EPSG:4326. Values in metres, positive up '
    '(negative below mean sea level), as published by the source.';
"""


def ensure_schema(conn: psycopg.Connection) -> None:
    """Create ``marsad.bathymetry`` and its indexes if they do not exist."""
    conn.execute(DDL)
