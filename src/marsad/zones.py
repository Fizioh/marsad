"""Maritime zones (EEZ and territorial sea) in ``marsad.maritime_zones``, and the lookup.

``marsad.maritime_zone_coverage`` records the area each loaded layer was clipped to, so a
lookup can tell "no zone here" (high seas) from "no data loaded here" (out of coverage).

EEZ and territorial sea polygons exclude land, so a point on land is in no zone. To tell it
from the high seas, the lookup reads the bathymetry grid (``marsad.bathymetry``) at points
that fall in no zone: a grid value of 0 m or above means land.
"""

from __future__ import annotations

from typing import Literal

import psycopg
from pydantic import BaseModel, Field

from marsad import bathymetry, db
from marsad.models import DataNotLoadedError, Point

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


ZoneType = Literal["territorial_sea", "eez"]


class Zone(BaseModel):
    """A maritime zone as loaded from Marine Regions."""

    zone_type: ZoneType
    name: str
    sovereign: str | None = Field(
        default=None, description='sovereign state(s), joined with " / " for joint areas'
    )
    territory: str | None = None
    mrgid: int | None = Field(default=None, description="Marine Regions identifier")
    source: str = Field(description="dataset the zone comes from, e.g. MarineRegions:eez")


class ZoneResult(BaseModel):
    """Answer of :func:`maritime_zone_at`.

    ``zone_type`` is one of:

    - ``territorial_sea`` or ``eez``: the point is in that zone (described by ``name``,
      ``sovereign``, ...). A territorial sea wins over the EEZ that also contains it;
    - ``land``: the point is inside the area where EEZs were loaded, in no zone, and the
      loaded bathymetry grid is at or above 0 m there. ``source`` names that grid;
    - ``high_seas``: the point is inside the area where EEZs were loaded, in no zone, and
      not known to be on land. Without a loaded bathymetry grid covering the point (no
      ``marsad.bathymetry`` table, no grid there, or a nodata pixel), land cannot be told
      from the high seas and a point on land is also reported as ``high_seas``;
    - ``out_of_coverage``: no EEZ data was loaded for this point, so nothing can be said.

    Land is only checked for points in no zone: a coastal pixel at or above 0 m inside a
    territorial sea or EEZ still reports that zone. The land test is as coarse as the grid
    (about 460 m for GEBCO's 15 arc-seconds), so points near the coast can go either way.

    A point on a boundary counts as inside the zone. ``also_in`` lists the other zones
    containing the point: the EEZ around a territorial sea, a neighbour on a shared
    boundary, or overlapping claims.
    """

    longitude: float
    latitude: float
    zone_type: Literal["territorial_sea", "eez", "land", "high_seas", "out_of_coverage"]
    name: str | None = None
    sovereign: str | None = None
    territory: str | None = None
    mrgid: int | None = None
    source: str | None = None
    also_in: list[Zone] = Field(default_factory=list)


ZONES_QUERY = """
SELECT zone_type, name, sovereign, territory, mrgid, source
FROM marsad.maritime_zones
WHERE ST_Intersects(geom, ST_SetSRID(ST_MakePoint(%(lon)s, %(lat)s), 4326))
ORDER BY CASE zone_type WHEN 'territorial_sea' THEN 0 ELSE 1 END, name, id
"""

EEZ_COVERAGE_QUERY = """
SELECT EXISTS (
    SELECT 1 FROM marsad.maritime_zone_coverage
    WHERE zone_type = 'eez'
      AND ST_Intersects(extent, ST_SetSRID(ST_MakePoint(%(lon)s, %(lat)s), 4326))
)
"""

TABLES = ("marsad.maritime_zones", "marsad.maritime_zone_coverage")


def maritime_zone_at(
    lon: float, lat: float, *, conn: psycopg.Connection | None = None
) -> ZoneResult:
    """Return the maritime zone containing a WGS84 point, "land" or "high seas".

    See :class:`ZoneResult` for the cases, including how land is detected.

    Raises ``pydantic.ValidationError`` (a ``ValueError``) for invalid coordinates and
    :class:`~marsad.models.DataNotLoadedError` if the zone tables do not exist.
    """
    point = Point(longitude=lon, latitude=lat)
    if conn is None:
        with db.connect(autocommit=True, read_only=True) as own:
            return maritime_zone_at(lon, lat, conn=own)

    for table in TABLES:
        if not conn.execute("SELECT to_regclass(%s) IS NOT NULL", (table,)).fetchone()[0]:
            raise DataNotLoadedError(f"{table} does not exist: run marsad-load-zones")

    params = {"lon": point.longitude, "lat": point.latitude}
    base = {"longitude": point.longitude, "latitude": point.latitude}
    columns = ("zone_type", "name", "sovereign", "territory", "mrgid", "source")
    rows = conn.execute(ZONES_QUERY, params).fetchall()
    found = [Zone(**dict(zip(columns, row, strict=True))) for row in rows]
    if found:
        first, *others = found
        return ZoneResult(**base, **first.model_dump(), also_in=others)

    if not conn.execute(EEZ_COVERAGE_QUERY, params).fetchone()[0]:
        return ZoneResult(**base, zone_type="out_of_coverage")
    land_source = _land_source(conn, point)
    if land_source is not None:
        return ZoneResult(**base, zone_type="land", name="Land", source=land_source)
    return ZoneResult(**base, zone_type="high_seas", name="High seas")


def _land_source(conn: psycopg.Connection, point: Point) -> str | None:
    """Name of the bathymetry grid that puts ``point`` on land, or None if not known."""
    if not bathymetry.table_exists(conn):
        return None
    depth = bathymetry.depth_at(point.longitude, point.latitude, conn=conn)
    return depth.source if depth.status == "land" else None


class UnknownZoneError(LookupError):
    """No loaded maritime zone has the requested name."""


ZONE_BY_NAME_QUERY = """
SELECT ST_AsGeoJSON(ST_Multi(ST_Union(geom)))::json
FROM marsad.maritime_zones
WHERE lower(name) = lower(%(name)s)
HAVING count(*) > 0
"""

ZONE_NAMES_QUERY = """
SELECT DISTINCT name FROM marsad.maritime_zones
WHERE name ILIKE %(pattern)s
ORDER BY name
LIMIT %(limit)s
"""


def zone_geometry(name: str, *, conn: psycopg.Connection | None = None) -> dict:
    """Return the GeoJSON geometry of the loaded maritime zone called ``name``.

    The match ignores case. Zones loaded in several pieces are merged into one
    MultiPolygon. Raises :class:`UnknownZoneError` when no zone has that name, with
    close names in the message, and :class:`~marsad.models.DataNotLoadedError` if
    the zone tables do not exist.
    """
    if conn is None:
        with db.connect(autocommit=True, read_only=True) as own:
            return zone_geometry(name, conn=own)

    if not conn.execute("SELECT to_regclass(%s) IS NOT NULL", (TABLES[0],)).fetchone()[0]:
        raise DataNotLoadedError(f"{TABLES[0]} does not exist: run marsad-load-zones")
    row = conn.execute(ZONE_BY_NAME_QUERY, {"name": name}).fetchone()
    if row is not None:
        return row[0]

    words = [word for word in name.split() if len(word) > 2] or [name]
    pattern = "%" + "%".join(words) + "%"
    close = [r[0] for r in conn.execute(ZONE_NAMES_QUERY, {"pattern": pattern, "limit": 5})]
    hint = f"; did you mean: {', '.join(close)}?" if close else ""
    raise UnknownZoneError(f"no loaded maritime zone is named {name!r}{hint}")
