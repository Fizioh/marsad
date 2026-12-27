"""Accept a zone as GeoJSON, shapely geometry or (later) a maritime zone name.

Zones that cross the antimeridian are accepted in two forms: split at +/-180
degrees into a MultiPolygon (as RFC 7946 recommends), or as one polygon whose
longitudes go past 180 (for example 175 to 185). Both are turned into the same
continuous geometry, which may have longitudes above 180; see
:func:`to_geometry`.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from typing import Any

import shapely
from shapely.affinity import translate
from shapely.geometry import MultiPolygon, Polygon, box, shape
from shapely.geometry.base import BaseGeometry

Zone = Mapping[str, Any] | Polygon | MultiPolygon | str
ZoneResolver = Callable[[str], Polygon | MultiPolygon | Mapping[str, Any]]

#: Longitudes accepted on input. Beyond [-180, 180] so that a zone drawn across
#: the antimeridian (175 to 185) or in the 0..360 convention is accepted.
MAX_ABS_LONGITUDE = 360.0
#: Largest real longitude extent of a zone.
MAX_LONGITUDE_SPAN = 180.0


class InvalidZoneError(ValueError):
    """Raised when a zone cannot be turned into a valid lon/lat polygon."""


def to_geometry(zone: Zone, resolver: ZoneResolver | None = None) -> Polygon | MultiPolygon:
    """Return the zone as a valid shapely (Multi)Polygon in WGS84 lon/lat.

    Strings are maritime zone names. They need a ``resolver`` (for example a
    lookup in the PostGIS database); without one, a :class:`NotImplementedError`
    is raised.

    Longitudes may go from -360 to 360. The zone must not span more than 180
    degrees of real longitude. A zone that crosses the antimeridian, given as a
    MultiPolygon split at +/-180 or as a polygon going past 180, is returned as
    one continuous geometry whose western edge is in [-180, 180) and whose
    eastern edge is above 180: the parts are shifted by 360 degrees and those
    that touch at the antimeridian are merged. Other zones are returned in
    [-180, 180], unchanged.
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
            geometry = shape(dict(data))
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
    if min_lon < -MAX_ABS_LONGITUDE or max_lon > MAX_ABS_LONGITUDE or min_lat < -90 or max_lat > 90:
        raise InvalidZoneError(
            "coordinates must be WGS84 longitude (-360 to 360), latitude (-90 to 90) in degrees"
        )
    return _normalise_longitudes(geometry)


def _span_error() -> InvalidZoneError:
    return InvalidZoneError(
        f"zones spanning more than {MAX_LONGITUDE_SPAN:.0f} degrees of longitude are not "
        "supported; a zone crossing the antimeridian must be split at +/-180 into a "
        "MultiPolygon, or drawn with longitudes going past 180 (for example 175 to 185)"
    )


def _check_valid(geometry: BaseGeometry) -> None:
    if not geometry.is_valid:
        raise InvalidZoneError(f"invalid polygon: {shapely.is_valid_reason(geometry)}")


def _normalise_longitudes(geometry: Polygon | MultiPolygon) -> Polygon | MultiPolygon:
    """Shift the parts of ``geometry`` by multiples of 360 to make it continuous.

    The shifts are chosen to give the smallest longitude extent. Each part is
    taken literally: a single polygon going from -170 to 170 spans 340 degrees,
    not 20, and is refused.
    """
    parts = list(geometry.geoms) if isinstance(geometry, MultiPolygon) else [geometry]
    for part in parts:
        west, _, east, _ = part.bounds
        if east - west > MAX_LONGITUDE_SPAN:
            raise _span_error()

    # Each part with its western edge in [-180, 180).
    shifts = [-360.0 * ((part.bounds[0] + 180.0) // 360.0) for part in parts]
    wests = [part.bounds[0] + shift for part, shift in zip(parts, shifts, strict=True)]
    easts = [part.bounds[2] + shift for part, shift in zip(parts, shifts, strict=True)]

    # Try each part's western edge as the western edge of the zone: the parts
    # further west move 360 degrees east. Keep the narrowest arrangement.
    best: tuple[float, float] | None = None  # (span, western edge)
    for frame_west in sorted(set(wests)):
        frame_east = max(
            east + (360.0 if west < frame_west else 0.0)
            for west, east in zip(wests, easts, strict=True)
        )
        if best is None or frame_east - frame_west < best[0]:
            best = (frame_east - frame_west, frame_west)
    assert best is not None
    span, frame_west = best
    if span > MAX_LONGITUDE_SPAN:
        raise _span_error()

    offsets = [
        shift + (360.0 if west < frame_west else 0.0)
        for shift, west in zip(shifts, wests, strict=True)
    ]
    if not any(offsets) and geometry.bounds[0] >= -180.0 and geometry.bounds[2] <= 180.0:
        # Already continuous in [-180, 180]: keep the zone as it was given.
        _check_valid(geometry)
        return geometry

    for part in parts:
        _check_valid(part)
    moved = [
        translate(part, xoff=offset) if offset else part
        for part, offset in zip(parts, offsets, strict=True)
    ]
    if len(moved) == 1:
        return moved[0]
    # Parts split at the antimeridian now touch along it: merge them.
    merged = shapely.union_all(moved)
    if not isinstance(merged, Polygon | MultiPolygon):  # pragma: no cover - defensive
        raise InvalidZoneError(f"the zone parts do not form a polygon ({merged.geom_type})")
    _check_valid(merged)
    return merged


def wrap_to_rfc7946(geometry: BaseGeometry) -> BaseGeometry:
    """Return ``geometry`` with longitudes in [-180, 180], split at the antimeridian.

    The inverse of the normalisation done by :func:`to_geometry`, for output
    (RFC 7946, section 3.1.9). Geometries already in [-180, 180] are returned
    unchanged.
    """
    if geometry.is_empty:
        return geometry
    min_lon, _, max_lon, _ = geometry.bounds
    if min_lon >= -180.0 and max_lon <= 180.0:
        return geometry
    pieces = []
    for k in (-1, 0, 1):
        window = box(-180.0 + 360.0 * k, -90.0, 180.0 + 360.0 * k, 90.0)
        piece = geometry.intersection(window)
        if not piece.is_empty:
            pieces.append(translate(piece, xoff=-360.0 * k))
    if not isinstance(geometry, Polygon | MultiPolygon):
        return shapely.union_all(pieces)
    # Intersections with the windows can leave lines or points on their edges.
    polygons = [p for piece in pieces for p in shapely.get_parts(piece) if isinstance(p, Polygon)]
    return polygons[0] if len(polygons) == 1 else MultiPolygon(polygons)
