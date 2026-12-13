"""Bathymetry stored as PostGIS rasters in ``marsad.bathymetry``, and the depth lookup.

Sign convention: the rasters keep the values of the source grid, which for GEBCO are
*elevations* in metres relative to mean sea level, positive up, so the sea floor is negative
in the table. :func:`depth_at` returns ``depth_m`` as a *depth*: metres below mean sea
level, positive down (a sea floor at -45 m elevation is reported as ``depth_m = 45``). The
raw value is also returned, unchanged, as ``elevation_m``.
"""

from __future__ import annotations

from typing import Literal

import psycopg
from pydantic import BaseModel, Field

from marsad import db
from marsad.models import DataNotLoadedError, Point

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


class DepthResult(BaseModel):
    """Answer of :func:`depth_at`.

    ``status`` says which case applies:

    - ``sea``: the grid value is below 0 m; ``depth_m`` is set (positive down);
    - ``land``: the grid value is 0 m or above; ``depth_m`` is None and ``elevation_m``
      holds the height above mean sea level;
    - ``out_of_coverage``: no loaded grid has a value at this point (outside every grid,
      or on a nodata pixel); every value field is None.
    """

    longitude: float
    latitude: float
    status: Literal["sea", "land", "out_of_coverage"]
    depth_m: float | None = Field(
        default=None, description="metres below mean sea level, positive down; sea only"
    )
    elevation_m: float | None = Field(
        default=None, description="grid value in metres, positive up (as in the source)"
    )
    source: str | None = Field(default=None, description="name of the grid, e.g. GEBCO_2026")
    resolution_arcsec: float | None = Field(
        default=None, description="pixel size of the grid, in arc-seconds"
    )


DEPTH_QUERY = """
WITH point AS (SELECT ST_SetSRID(ST_MakePoint(%(lon)s, %(lat)s), 4326) AS geom)
SELECT source, value, resolution_deg
FROM (
    SELECT b.source,
           ST_Value(b.rast, 1, point.geom, true) AS value,
           abs(ST_ScaleX(b.rast)) AS resolution_deg
    FROM marsad.bathymetry AS b, point
    WHERE ST_Intersects(ST_ConvexHull(b.rast), point.geom)
) AS candidates
WHERE value IS NOT NULL
ORDER BY resolution_deg, source
LIMIT 1
"""


def table_exists(conn: psycopg.Connection) -> bool:
    """Whether ``marsad.bathymetry`` exists (it may still be empty)."""
    return conn.execute("SELECT to_regclass(%s) IS NOT NULL", (TABLE,)).fetchone()[0]


def depth_at(lon: float, lat: float, *, conn: psycopg.Connection | None = None) -> DepthResult:
    """Return the depth at a WGS84 point, from the finest loaded grid that covers it.

    Raises ``pydantic.ValidationError`` (a ``ValueError``) for invalid coordinates and
    :class:`~marsad.models.DataNotLoadedError` if ``marsad.bathymetry`` does not exist.
    """
    point = Point(longitude=lon, latitude=lat)
    if conn is None:
        with db.connect(autocommit=True, read_only=True) as own:
            return depth_at(lon, lat, conn=own)

    if not table_exists(conn):
        raise DataNotLoadedError(f"{TABLE} does not exist: run marsad-load-bathymetry")
    row = conn.execute(DEPTH_QUERY, {"lon": point.longitude, "lat": point.latitude}).fetchone()
    base = {"longitude": point.longitude, "latitude": point.latitude}
    if row is None:
        return DepthResult(**base, status="out_of_coverage")

    source, value, resolution_deg = row
    elevation = float(value)
    common = {
        **base,
        "elevation_m": elevation,
        "source": source,
        "resolution_arcsec": round(float(resolution_deg) * 3600, 6),
    }
    if elevation >= 0:
        return DepthResult(**common, status="land")
    return DepthResult(**common, status="sea", depth_m=-elevation)
