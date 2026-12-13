"""Checked queries shared by the MCP server and the HTTP API.

Both front ends accept the same inputs, apply the same limits and call the same
functions, so a zone refused by one is refused by the other with the same message.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from datetime import UTC, datetime, timedelta
from typing import Any

import pydantic
import shapely
import shapely.prepared
from shapely.geometry import shape

from marsad.images import CatalogueError, Image, search_images
from marsad.models import DataNotLoadedError
from marsad.orbits.catalog import UnknownSatelliteError
from marsad.orbits.celestrak import CelesTrakError
from marsad.orbits.satcat import StatusSource
from marsad.passes import InvalidZoneError, Pass, next_passes
from marsad.passes.api import TLESource
from marsad.passes.zones import to_geometry
from marsad.zones import UnknownZoneError, zone_geometry

#: Largest zone accepted, in square degrees. The demonstration area (6 x 5 degrees) is
#: 30; larger zones make the search slow and the answer long.
MAX_ZONE_AREA_DEG2 = 100.0
#: Largest number of vertices in a zone polygon: bounds the cost of the swath intersections.
MAX_ZONE_VERTICES = 10_000
#: Longest zone name, and most satellites, accepted by the pass search.
MAX_ZONE_NAME_LENGTH = 200
MAX_SATELLITES = 10
#: Longest period searched for images, and most images returned.
MAX_IMAGE_PERIOD_DAYS = 31
MAX_IMAGES = 200
#: Default period of the image search, ending now.
DEFAULT_IMAGE_PERIOD = timedelta(days=7)

ImageSource = Callable[..., list[Image]]

#: Failures caused by the request or by missing data, with a message fit for the client.
EXPECTED_ERRORS: tuple[type[Exception], ...] = (
    pydantic.ValidationError,
    InvalidZoneError,
    UnknownSatelliteError,
    UnknownZoneError,
    DataNotLoadedError,
    CelesTrakError,
    CatalogueError,
    NotImplementedError,
)


def _check_vertex_count(geometry: Any) -> None:
    """Refuse client polygons with too many vertices (loaded zones are trusted)."""
    vertices = shapely.get_num_coordinates(geometry)
    if vertices > MAX_ZONE_VERTICES:
        raise InvalidZoneError(
            f"the zone has {vertices} vertices; the limit is {MAX_ZONE_VERTICES} "
            "(simplify the polygon)"
        )


def _check_zone_size(geometry: dict[str, Any]) -> None:
    area = shape(geometry).area
    if area > MAX_ZONE_AREA_DEG2:
        raise InvalidZoneError(
            f"the zone covers {area:.0f} square degrees; the limit is "
            f"{MAX_ZONE_AREA_DEG2:.0f} (split it into smaller zones)"
        )


def checked_zone(zone: dict[str, Any] | str) -> dict[str, Any]:
    """GeoJSON geometry of a client zone (checked) or of a loaded maritime zone."""
    if isinstance(zone, str):
        geometry = zone_geometry(zone)
    else:
        polygon = to_geometry(zone)
        _check_vertex_count(polygon)
        geometry = polygon.__geo_interface__
    _check_zone_size(geometry)
    return geometry


def passes_over(
    zone: dict[str, Any] | str,
    satellites: Sequence[str],
    horizon_days: float,
    start: datetime | None = None,
    *,
    include_footprint: bool = False,
    tle_source: TLESource | None = None,
    status_source: StatusSource | None = None,
) -> list[Pass]:
    """Passes over a checked zone (see :func:`marsad.passes.next_passes`)."""
    return next_passes(
        checked_zone(zone),
        list(satellites),
        horizon_days,
        start,
        tle_source=tle_source,
        status_source=status_source,
        include_footprint=include_footprint,
    )


def images_over(
    zone: dict[str, Any] | str,
    start: datetime | None = None,
    end: datetime | None = None,
    collections: Sequence[str] = ("sentinel-1", "sentinel-2"),
    max_cloud_cover: float | None = None,
    limit: int = 50,
    include_footprint: bool = False,
    *,
    image_source: ImageSource | None = None,
    search_limit: int = MAX_IMAGES,
) -> list[Image]:
    """Images acquired over a checked zone, newest first.

    Searches the catalogue over the zone's bounding box, then keeps the images whose
    footprint meets the zone. ``ValueError`` (a subclass, :class:`InvalidZoneError`, for
    the zone and period) reports a bad request.
    """
    search = image_source or search_images
    geometry = checked_zone(zone)
    shape_ = shape(geometry)
    west, south, east, north = shape_.bounds
    if west < -180 or east > 180:
        raise InvalidZoneError(
            "zones crossing the antimeridian are not supported by available_images yet"
        )
    stop = end or datetime.now(UTC)
    begin = start or stop - DEFAULT_IMAGE_PERIOD
    if stop - begin > timedelta(days=MAX_IMAGE_PERIOD_DAYS):
        raise InvalidZoneError(f"the period is longer than {MAX_IMAGE_PERIOD_DAYS} days; split it")
    images = search(
        (west, south, east, north),
        begin,
        stop,
        collections,
        limit=search_limit,
        max_cloud_cover=max_cloud_cover,
    )
    prepared = shapely.prepared.prep(shape_)
    kept = [
        image
        for image in images
        if image.footprint is None or prepared.intersects(shape(image.footprint))
    ]
    kept.sort(key=lambda i: i.acquired, reverse=True)
    if not include_footprint:
        kept = [i.model_copy(update={"footprint": None}) for i in kept]
    return kept[:limit]
