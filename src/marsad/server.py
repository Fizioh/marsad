"""Marsad MCP server: satellite passes, depth and maritime zones as MCP tools.

Run it with ``marsad-mcp`` (stdio, for desktop MCP clients) or
``marsad-mcp --transport streamable-http`` (HTTP, for remote clients).
"""

from __future__ import annotations

import argparse
import logging
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Annotated, Any

import psycopg
import psycopg.errors
import pydantic
import shapely
import shapely.prepared
from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations
from pydantic import AwareDatetime, Field
from shapely.geometry import shape

from marsad import __version__, db
from marsad.bathymetry import DepthResult, depth_at
from marsad.images import CatalogueError, Image, search_images
from marsad.models import DataNotLoadedError
from marsad.orbits.catalog import UnknownSatelliteError
from marsad.orbits.celestrak import CelesTrakError
from marsad.orbits.satcat import StatusSource
from marsad.passes import MAX_HORIZON_DAYS, InvalidZoneError, Pass, next_passes
from marsad.passes.api import TLESource
from marsad.passes.zones import to_geometry
from marsad.zones import UnknownZoneError, ZoneResult, maritime_zone_at, zone_geometry

logger = logging.getLogger(__name__)

#: Largest zone accepted by ``next_passes``, in square degrees. The demonstration
#: area (6 x 5 degrees) is 30; larger zones make the search slow and the answer long.
MAX_ZONE_AREA_DEG2 = 100.0
#: Largest number of vertices in a zone polygon: bounds the cost of the swath intersections.
MAX_ZONE_VERTICES = 10_000
#: Longest zone name, and most satellites, accepted by ``next_passes``.
MAX_ZONE_NAME_LENGTH = 200
MAX_SATELLITES = 10
#: Longest period searched by ``available_images``, and most images returned.
MAX_IMAGE_PERIOD_DAYS = 31
MAX_IMAGES = 200

ImageSource = Callable[..., list[Image]]

INSTRUCTIONS = """\
Marsad answers four questions about the ocean from open data:
- next_passes: when Sentinel-1 (radar) and Sentinel-2 (optical) swaths will cover a sea area.
- available_images: which Sentinel images were actually acquired over a sea area
  (Copernicus Data Space catalogue).
- depth_at: water depth at a point (GEBCO bathymetry).
- maritime_zone_at: the EEZ or territorial sea containing a point, land, or high seas.
Coordinates are WGS84 longitude and latitude in degrees. Times are UTC.
Predictions are geometric: a pass means the sensor could image the area, not that an
image was acquired. Depths and boundaries are not fit for navigation or legal use.
"""

READ_ONLY = ToolAnnotations(readOnlyHint=True, destructiveHint=False, idempotentHint=True)

Longitude = Annotated[
    float, Field(ge=-180, le=180, description="WGS84 longitude in degrees east (-180 to 180)")
]
Latitude = Annotated[
    float, Field(ge=-90, le=90, description="WGS84 latitude in degrees north (-90 to 90)")
]

#: Expected failures, reported to the client as tool errors with a readable message.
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


def _call(function: Callable[..., Any], *args: Any, **kwargs: Any) -> Any:
    """Run a lookup and turn expected failures into :class:`ToolError`."""
    try:
        return function(*args, **kwargs)
    except EXPECTED_ERRORS as exc:
        raise ToolError(str(exc)) from exc
    except psycopg.errors.QueryCanceled as exc:
        # statement_timeout of the read-only session (MARSAD_STATEMENT_TIMEOUT_MS).
        logger.warning("database query cancelled: %s", exc)
        raise ToolError(
            "the database query took too long and was cancelled; try a smaller zone"
        ) from exc
    except psycopg.OperationalError as exc:
        logger.warning("database unreachable: %s", exc)
        raise ToolError("the Marsad database is unreachable; try again later") from exc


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


def _zone_geometry(zone: dict[str, Any] | str) -> dict[str, Any]:
    """GeoJSON geometry of a client zone (checked) or of a loaded maritime zone."""
    if isinstance(zone, str):
        geometry = zone_geometry(zone)
    else:
        polygon = to_geometry(zone)
        _check_vertex_count(polygon)
        geometry = polygon.__geo_interface__
    _check_zone_size(geometry)
    return geometry


def create_server(
    *,
    tle_source: TLESource | None = None,
    status_source: StatusSource | None = None,
    image_source: ImageSource | None = None,
) -> MCPServer:
    """Build the MCP server.

    ``tle_source`` and ``status_source`` replace the CelesTrak GP and SATCAT downloads,
    ``image_source`` the catalogue search (used by tests).
    """
    search = image_source or search_images
    server = MCPServer(
        name="marsad",
        title="Marsad",
        description="Which satellite sees which sea area, and when.",
        instructions=INSTRUCTIONS,
        website_url="https://github.com/Fizioh/marsad",
        version=__version__,
    )

    @server.tool(name="next_passes", title="Next satellite passes", annotations=READ_ONLY)
    def next_passes_tool(
        zone: Annotated[
            dict[str, Any] | Annotated[str, Field(max_length=MAX_ZONE_NAME_LENGTH)],
            Field(
                description=(
                    "Sea area: a GeoJSON Polygon or MultiPolygon (geometry or Feature) in "
                    "WGS84 lon/lat, or the name of a loaded maritime zone, e.g. "
                    "'Omani Exclusive Economic Zone'. A zone crossing the antimeridian is "
                    "split at +/-180 into a MultiPolygon, or drawn with longitudes past 180 "
                    "(e.g. 175 to 185). "
                    f"At most {MAX_ZONE_AREA_DEG2:.0f} "
                    "square degrees."
                )
            ),
        ],
        satellites: Annotated[
            list[str],
            Field(
                min_length=1,
                max_length=MAX_SATELLITES,
                description=(
                    "Satellites or families: 'sentinel-1', 'sentinel-2', or names such as "
                    "'SENTINEL-2B' / 'S2B'. Families expand to the members in operation on "
                    "the start date."
                ),
            ),
        ] = ["sentinel-1", "sentinel-2"],  # noqa: B006 - copied by pydantic per call
        horizon_days: Annotated[
            float,
            Field(ge=0, le=MAX_HORIZON_DAYS, description="How many days ahead to search."),
        ] = 3.0,
        start: Annotated[
            AwareDatetime | None,
            Field(description="Start of the search, ISO 8601 with a time zone; default now."),
        ] = None,
    ) -> list[Pass]:
        """List the passes of satellite swaths over a sea area, sorted by start time.

        Each pass gives the satellite, sensor, UTC start and end of the swath over the
        area, orbit direction and the satellite's maximum elevation seen from the area's
        centre. Sentinel-2 night-time (ascending) passes are left out, since the optical
        sensor does not acquire then. A pass in progress at the start or end of the
        search is included with its real start and end and 'overlaps_window_edge' true.
        """

        def run() -> list[Pass]:
            geometry = _zone_geometry(zone)
            return next_passes(
                geometry,
                satellites,
                horizon_days,
                start,
                tle_source=tle_source,
                status_source=status_source,
            )

        return _call(run)

    @server.tool(
        name="available_images", title="Images acquired over an area", annotations=READ_ONLY
    )
    def available_images_tool(
        zone: Annotated[
            dict[str, Any] | Annotated[str, Field(max_length=MAX_ZONE_NAME_LENGTH)],
            Field(
                description=(
                    "Sea area: a GeoJSON Polygon or MultiPolygon (geometry or Feature) in "
                    "WGS84 lon/lat, or the name of a loaded maritime zone. "
                    f"At most {MAX_ZONE_AREA_DEG2:.0f} square degrees."
                )
            ),
        ],
        start: Annotated[
            AwareDatetime | None,
            Field(
                description="Start of the period, ISO 8601 with a time zone; default 7 days ago."
            ),
        ] = None,
        end: Annotated[
            AwareDatetime | None,
            Field(description="End of the period, ISO 8601 with a time zone; default now."),
        ] = None,
        collections: Annotated[
            list[str],
            Field(
                min_length=1,
                max_length=3,
                description="'sentinel-1' (radar, GRD) and/or 'sentinel-2' (optical, L2A).",
            ),
        ] = ["sentinel-1", "sentinel-2"],  # noqa: B006 - copied by pydantic per call
        max_cloud_cover: Annotated[
            float | None,
            Field(
                ge=0, le=100, description="Keep optical images with at most this cloud cover (%)."
            ),
        ] = None,
        limit: Annotated[int, Field(ge=1, le=MAX_IMAGES, description="Most images returned.")] = 50,
        include_footprint: Annotated[
            bool, Field(description="Add each image's footprint as GeoJSON (longer answer).")
        ] = False,
    ) -> list[Image]:
        """List the Sentinel images acquired over a sea area in a period, newest first.

        Answers 'which images exist?', where next_passes answers 'when could the area be
        seen?'. Each image gives its catalogue id, satellite, acquisition time (UTC),
        orbit direction and relative orbit, cloud cover for optical images and a link to
        the catalogue item. Sentinel-2 images are cut in 110 km tiles, so one acquisition
        can appear as several images. Metadata only: no image is downloaded. Source:
        Copernicus Data Space Ecosystem catalogue; credit "Copernicus Sentinel data [year]".
        """

        def run() -> list[Image]:
            geometry = _zone_geometry(zone)
            shape_ = shape(geometry)
            west, south, east, north = shape_.bounds
            if west < -180 or east > 180:
                raise InvalidZoneError(
                    "zones crossing the antimeridian are not supported by available_images yet"
                )
            stop = end or datetime.now(UTC)
            begin = start or stop - timedelta(days=7)
            if stop - begin > timedelta(days=MAX_IMAGE_PERIOD_DAYS):
                raise InvalidZoneError(
                    f"the period is longer than {MAX_IMAGE_PERIOD_DAYS} days; split it"
                )
            images = search(
                (west, south, east, north),
                begin,
                stop,
                collections,
                limit=MAX_IMAGES,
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

        try:
            return _call(run)
        except ValueError as exc:
            raise ToolError(str(exc)) from exc

    @server.tool(name="depth_at", title="Depth at a point", annotations=READ_ONLY)
    def depth_at_tool(longitude: Longitude, latitude: Latitude) -> DepthResult:
        """Water depth at a point, from the finest loaded bathymetry grid.

        ``status`` is 'sea' (``depth_m`` is metres below mean sea level, positive down),
        'land' (no depth; ``elevation_m`` is the height) or 'out_of_coverage' (no grid
        loaded there). Not for navigation.
        """
        return _call(depth_at, longitude, latitude)

    @server.tool(name="maritime_zone_at", title="Maritime zone at a point", annotations=READ_ONLY)
    def maritime_zone_at_tool(longitude: Longitude, latitude: Latitude) -> ZoneResult:
        """The maritime zone containing a point: territorial sea, EEZ, land, or high seas.

        A territorial sea wins over the EEZ around it; ``also_in`` lists other zones
        that contain the point. 'land' means the point is in no zone and the loaded
        bathymetry grid is at or above 0 m there; where no grid is loaded, land is
        reported as 'high_seas'. 'out_of_coverage' means no zone data is loaded there.
        Boundaries come from Marine Regions and have no legal value.
        """
        return _call(maritime_zone_at, longitude, latitude)

    return server


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="marsad-mcp", description=__doc__.splitlines()[0])
    parser.add_argument(
        "--transport", choices=["stdio", "streamable-http"], default="stdio", help="MCP transport"
    )
    parser.add_argument("--host", default="127.0.0.1", help="HTTP host (streamable-http)")
    parser.add_argument("--port", type=int, default=8000, help="HTTP port (streamable-http)")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO)
    try:
        db.statement_timeout_ms(db.settings())
    except ValueError as exc:
        parser.error(str(exc))

    server = create_server()
    if args.transport == "stdio":
        server.run("stdio")
    else:
        server.run("streamable-http", host=args.host, port=args.port)


if __name__ == "__main__":
    main()
