"""Accept a zone as GeoJSON, shapely geometry or (later) a maritime zone name."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from typing import Any

import shapely
from shapely.geometry import MultiPolygon, Polygon, shape
from shapely.geometry.base import BaseGeometry

Zone = Mapping[str, Any] | Polygon | MultiPolygon | str
ZoneResolver = Callable[[str], Polygon | MultiPolygon | Mapping[str, Any]]


class InvalidZoneError(ValueError):
    """Raised when a zone cannot be turned into a valid lon/lat polygon."""


def to_geometry(zone: Zone, resolver: ZoneResolver | None = None) -> Polygon | MultiPolygon:
    """Return the zone as a valid shapely (Multi)Polygon in WGS84 lon/lat.

    Strings are maritime zone names. They need a ``resolver`` (for example a
    lookup in the PostGIS database); without one, a :class:`NotImplementedError`
    is raised.
    """
    if isinstance(zone, str):
        if resolver is None:
            raise NotImplementedError(
                f"zone names such as {zone!r} need a zone resolver (maritime zones are "
                "loaded from the database); pass a GeoJSON polygon instead"
            )
        return to_geometry(resolver(zone))

    geometry: BaseGeometry
    if isinstance(zone, BaseGeometry):
        geometry = zone
    elif isinstance(zone, Mapping):
        data = zone.get("geometry", zone) if zone.get("type") == "Feature" else zone
        if data is None:
            raise InvalidZoneError("the GeoJSON Feature has no geometry")
        try:
            geometry = shape(data)
        except (KeyError, TypeError, ValueError, AttributeError) as exc:
            raise InvalidZoneError(f"invalid GeoJSON geometry: {exc}") from exc
    else:
        raise InvalidZoneError(f"unsupported zone type: {type(zone).__name__}")

    if not isinstance(geometry, Polygon | MultiPolygon):
        raise InvalidZoneError(
            f"the zone must be a Polygon or MultiPolygon, not {geometry.geom_type}"
        )
    if geometry.is_empty:
        raise InvalidZoneError("the zone is empty")
    min_lon, min_lat, max_lon, max_lat = geometry.bounds
    if min_lon < -180 or max_lon > 180 or min_lat < -90 or max_lat > 90:
        raise InvalidZoneError("coordinates must be WGS84 longitude, latitude in degrees")
    if max_lon - min_lon > 180:
        raise InvalidZoneError(
            "zones spanning more than 180 degrees of longitude (or crossing the "
            "antimeridian) are not supported yet"
        )
    if not geometry.is_valid:
        raise InvalidZoneError(f"invalid polygon: {shapely.is_valid_reason(geometry)}")
    return geometry
