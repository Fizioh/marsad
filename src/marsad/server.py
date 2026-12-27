"""Marsad MCP server: satellite passes, depth and maritime zones as MCP tools.

Run it with ``marsad-mcp`` (stdio, for desktop MCP clients) or
``marsad-mcp --transport streamable-http`` (HTTP, for remote clients).
"""

from __future__ import annotations

import argparse
import logging
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Annotated, Any

import psycopg
import psycopg.errors
from mcp.server.auth.provider import TokenVerifier
from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations
from pydantic import AwareDatetime, Field

from marsad import __version__, db
from marsad.acquisitions import MAX_CHECK_DAYS, PassAcquisition, check_passes
from marsad.auth import AuthConfig, AuthConfigError, IntrospectionTokenVerifier
from marsad.bathymetry import DepthResult, depth_at
from marsad.images import Image
from marsad.orbits.satcat import StatusSource
from marsad.passes import MAX_HORIZON_DAYS, Pass
from marsad.passes.api import TLESource
from marsad.queries import (
    DEFAULT_IMAGE_PERIOD,
    EXPECTED_ERRORS,
    MAX_IMAGES,
    MAX_SATELLITES,
    MAX_ZONE_AREA_DEG2,
    MAX_ZONE_NAME_LENGTH,
    ImageSource,
    images_over,
    passes_over,
)
from marsad.zones import ZoneResult, maritime_zone_at

logger = logging.getLogger(__name__)

INSTRUCTIONS = """\
Marsad answers five questions about the ocean from open data:
- next_passes: when Sentinel-1 or NISAR (radar), Sentinel-2 or Landsat 8/9 (optical), or
  VIIRS on NOAA-20/21 (day and night, sees ship lights) swaths will cover a sea area.
- available_images: which Sentinel, Landsat, NISAR or VIIRS images were actually acquired
  over a sea area (Copernicus Data Space, USGS LandsatLook and NASA CMR catalogues).
- past_passes: which past passes over a sea area produced an image, and which did not.
- depth_at: water depth at a point (GEBCO bathymetry).
- maritime_zone_at: the EEZ or territorial sea containing a point, land, or high seas.
Coordinates are WGS84 longitude and latitude in degrees. Times are UTC.
Predictions are geometric: a pass means the sensor could image the area, not that an
image was acquired. Depths and boundaries are not fit for navigation or legal use.
"""

READ_ONLY = ToolAnnotations(read_only_hint=True, destructive_hint=False, idempotent_hint=True)

Longitude = Annotated[
    float, Field(ge=-180, le=180, description="WGS84 longitude in degrees east (-180 to 180)")
]
Latitude = Annotated[
    float, Field(ge=-90, le=90, description="WGS84 latitude in degrees north (-90 to 90)")
]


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


def create_server(
    *,
    tle_source: TLESource | None = None,
    status_source: StatusSource | None = None,
    image_source: ImageSource | None = None,
    auth: AuthConfig | None = None,
    token_verifier: TokenVerifier | None = None,
) -> MCPServer:
    """Build the MCP server.

    ``tle_source`` and ``status_source`` replace the CelesTrak GP and SATCAT downloads,
    ``image_source`` the catalogue search (used by tests). ``auth`` turns on bearer
    token checks over HTTP (see :mod:`marsad.auth`); ``token_verifier`` replaces the
    introspection client (used by tests).
    """
    if auth is not None and token_verifier is None:
        token_verifier = IntrospectionTokenVerifier(auth)
    server = MCPServer(
        name="marsad",
        title="Marsad",
        description="Which satellite sees which sea area, and when.",
        instructions=INSTRUCTIONS,
        website_url="https://github.com/Fizioh/marsad",
        version=__version__,
        auth=auth.settings() if auth is not None else None,
        token_verifier=token_verifier if auth is not None else None,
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
                    "Satellites or families: 'sentinel-1', 'sentinel-2', 'landsat', "
                    "'nisar', 'viirs', or names such as 'SENTINEL-2B' / 'S2B', "
                    "'LANDSAT-9' / 'L9' or 'NOAA-21' / 'N21'. Families expand to the "
                    "members in operation on the start date."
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
        centre. Sentinel-2 and Landsat night-time (ascending) passes are left out, since
        the optical sensors do not acquire then. A pass in progress at the start or end of the
        search is included with its real start and end and 'overlaps_window_edge' true.
        """

        def run() -> list[Pass]:
            return passes_over(
                zone,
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
                max_length=6,
                description=(
                    "'sentinel-1' (radar, GRD), 'sentinel-2' (optical, L2A), "
                    "'landsat' (Landsat 8 and 9 optical, Collection 2 level 2), "
                    "'nisar' (L-band radar, level 1 RSLC) and/or 'viirs' (NOAA-20 and "
                    "NOAA-21 day/night band, 6-minute granules)."
                ),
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
        """List the satellite images acquired over a sea area in a period, newest first.

        Answers 'which images exist?', where next_passes answers 'when could the area be
        seen?'. Each image gives its catalogue id, satellite, acquisition time (UTC),
        orbit direction and relative orbit (WRS-2 path for Landsat), cloud cover for optical
        images and a link to the catalogue item. Sentinel-2 images are cut in 110 km
        tiles and Landsat images in 185 km scenes, so one acquisition can appear as
        several images. At most ``limit`` images are returned, the newest: when the answer has
        that many, older ones may be missing, so raise ``limit`` or shorten the period.
        Metadata only: no image is downloaded. Sources: Copernicus Data
        Space Ecosystem catalogue, credit "Copernicus Sentinel data [year]"; USGS
        LandsatLook catalogue, credit "Landsat imagery courtesy of the U.S. Geological
        Survey"; NASA CMR (Alaska Satellite Facility) for NISAR, NASA open data. NISAR
        mostly images land, ice and coasts, rarely the open ocean. NASA CMR (LAADS) for
        VIIRS, NASA open data.
        """

        def run() -> list[Image]:
            return images_over(
                zone,
                start,
                end,
                collections,
                max_cloud_cover,
                limit,
                include_footprint,
                image_source=image_source,
            )

        try:
            return _call(run)
        except ValueError as exc:
            raise ToolError(str(exc)) from exc

    @server.tool(name="past_passes", title="Past passes and their images", annotations=READ_ONLY)
    def past_passes_tool(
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
        satellites: Annotated[
            list[str],
            Field(
                min_length=1,
                max_length=MAX_SATELLITES,
                description="Satellites or families, as for next_passes.",
            ),
        ] = ["sentinel-1", "sentinel-2"],  # noqa: B006 - copied by pydantic per call
        start: Annotated[
            AwareDatetime | None,
            Field(
                description=(
                    "Start of the period, ISO 8601 with a time zone; default 7 days before "
                    f"its end. At most {MAX_CHECK_DAYS} days."
                )
            ),
        ] = None,
        end: Annotated[
            AwareDatetime | None,
            Field(description="End of the period, not in the future; default now."),
        ] = None,
    ) -> list[PassAcquisition]:
        """List the past passes over a sea area, each with the images taken during it.

        Answers 'was the area really imaged?': next_passes only gives opportunities, and a
        satellite does not record all of them. ``status`` is 'image_found' (the catalogue
        ids are in ``image_ids``), 'no_image', or 'not_yet_published' when the pass is too
        recent for its images to be in the catalogue (48 hours, 45 days for NISAR). Use
        available_images for the details of the images. Sorted by start time.
        """

        def run() -> list[PassAcquisition]:
            now = datetime.now(UTC)
            stop = end or now
            return check_passes(
                zone,
                start or stop - DEFAULT_IMAGE_PERIOD,
                stop,
                satellites,
                now=now,
                tle_source=tle_source,
                status_source=status_source,
                image_source=image_source,
            )

        return _call(run)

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

    try:
        auth = AuthConfig.from_env()
    except AuthConfigError as exc:
        parser.error(str(exc))
    if auth is not None and args.transport == "stdio":
        parser.error("MARSAD_AUTH_* token checks only apply to --transport streamable-http")

    server = create_server(auth=auth)
    if args.transport == "stdio":
        server.run("stdio")
    else:
        server.run("streamable-http", host=args.host, port=args.port)


if __name__ == "__main__":
    main()
