"""Marsad HTTP API: the MCP server's lookups as a read-only JSON API.

Run it with ``marsad-api`` (needs the ``api`` extra: ``pip install marsad[api]``). The
OpenAPI description is served at ``/openapi.json`` and browsable at ``/docs``.

The API calls the same checked queries as the MCP server (:mod:`marsad.queries`), so the
limits and messages are the same. Errors are JSON ``{"detail": "..."}`` with a status
code saying whose fault it is: 4xx for the request, 502 for an upstream data provider,
503 when the database or its data is missing, 504 when a query took too long.
"""

from __future__ import annotations

import argparse
import logging
import os
from typing import Annotated, Any

import psycopg
import psycopg.errors
import pydantic
from fastapi import FastAPI, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import AwareDatetime, BaseModel, Field

from marsad import __version__, db
from marsad.acquisitions import MAX_CHECK_DAYS, PassAcquisition, check_passes
from marsad.bathymetry import DepthResult, depth_at
from marsad.images import CatalogueError, Image
from marsad.models import DataNotLoadedError
from marsad.orbits.catalog import UnknownSatelliteError
from marsad.orbits.celestrak import CelesTrakError
from marsad.orbits.satcat import StatusSource
from marsad.passes import MAX_HORIZON_DAYS, MAX_TRACK_HOURS, InvalidZoneError, Pass, ground_tracks
from marsad.passes.api import TLESource
from marsad.queries import (
    MAX_IMAGES,
    MAX_SATELLITES,
    MAX_ZONE_NAME_LENGTH,
    ImageSource,
    images_over,
    passes_over,
)
from marsad.zones import UnknownZoneError, ZoneResult, maritime_zone_at

logger = logging.getLogger(__name__)

#: Comma separated origins allowed to call the API from a browser (the map front end).
CORS_ENV = "MARSAD_CORS_ORIGINS"

Zone = Annotated[
    dict[str, Any] | Annotated[str, Field(max_length=MAX_ZONE_NAME_LENGTH)],
    Field(
        description=(
            "Sea area: a GeoJSON Polygon or MultiPolygon (geometry or Feature) in WGS84 "
            "lon/lat, or the name of a loaded maritime zone."
        ),
        examples=["Omani Exclusive Economic Zone"],
    ),
]
Longitude = Annotated[float, Query(ge=-180, le=180, description="WGS84 longitude, degrees east")]
Latitude = Annotated[float, Query(ge=-90, le=90, description="WGS84 latitude, degrees north")]


class PassQuery(BaseModel):
    """Body of ``POST /v1/passes``."""

    zone: Zone
    satellites: list[str] = Field(
        default=["sentinel-1", "sentinel-2"],
        min_length=1,
        max_length=MAX_SATELLITES,
        description="Satellites or families, e.g. 'sentinel-1', 'S2B', 'landsat', 'viirs'.",
    )
    horizon_days: float = Field(default=3.0, ge=0, le=MAX_HORIZON_DAYS)
    start: AwareDatetime | None = Field(default=None, description="Default: now.")
    include_footprint: bool = Field(
        default=False, description="Add the part of the zone each pass covers, as GeoJSON."
    )


class ImageQuery(BaseModel):
    """Body of ``POST /v1/images``."""

    zone: Zone
    start: AwareDatetime | None = Field(default=None, description="Default: 7 days before end.")
    end: AwareDatetime | None = Field(default=None, description="Default: now.")
    collections: list[str] = Field(
        default=["sentinel-1", "sentinel-2"],
        min_length=1,
        max_length=6,
        description=(
            "'sentinel-1', 'sentinel-2', 'sentinel-2-l1c', 'landsat', 'nisar' and/or 'viirs'."
        ),
    )
    max_cloud_cover: float | None = Field(default=None, ge=0, le=100)
    limit: int = Field(default=50, ge=1, le=MAX_IMAGES)
    include_footprint: bool = False


class AcquisitionQuery(BaseModel):
    """Body of ``POST /v1/acquisitions``."""

    zone: Zone
    start: AwareDatetime
    end: AwareDatetime = Field(description=f"At most {MAX_CHECK_DAYS} days after start.")
    satellites: list[str] = Field(
        default=["sentinel-1", "sentinel-2"], min_length=1, max_length=MAX_SATELLITES
    )


class Health(BaseModel):
    status: str
    version: str


#: Exception type -> HTTP status, most specific first.
ERROR_STATUS: tuple[tuple[type[Exception], int], ...] = (
    (UnknownZoneError, 404),
    (DataNotLoadedError, 503),
    (CelesTrakError, 502),
    (CatalogueError, 502),
    (NotImplementedError, 501),
    (psycopg.errors.QueryCanceled, 504),
    (psycopg.OperationalError, 503),
    (InvalidZoneError, 422),
    (UnknownSatelliteError, 422),
    (pydantic.ValidationError, 422),
    (ValueError, 422),
)

MESSAGES = {
    psycopg.errors.QueryCanceled: "the database query took too long and was cancelled; "
    "try a smaller zone",
    psycopg.OperationalError: "the Marsad database is unreachable; try again later",
}


def _error_response(request: Request, exc: Exception) -> JSONResponse:
    for kind, status in ERROR_STATUS:
        if isinstance(exc, kind):
            message = next((m for k, m in MESSAGES.items() if isinstance(exc, k)), str(exc))
            if status >= 500:
                logger.warning("%s %s: %s", request.method, request.url.path, exc)
            return JSONResponse({"detail": message}, status_code=status)
    raise exc


def create_app(
    *,
    tle_source: TLESource | None = None,
    status_source: StatusSource | None = None,
    image_source: ImageSource | None = None,
    cors_origins: list[str] | None = None,
) -> FastAPI:
    """Build the API. The sources replace the network downloads (used by tests)."""
    app = FastAPI(
        title="Marsad",
        version=__version__,
        summary="Which satellite sees which sea area, and when.",
        description=(
            "Read-only API over open data: Sentinel-1, Sentinel-2, Landsat 8/9, NISAR and "
            "VIIRS (NOAA-20/21) pass predictions, images in the Copernicus Data Space, "
            "USGS LandsatLook and NASA CMR catalogues, GEBCO depth and Marine Regions "
            "maritime zones. Coordinates are WGS84, times UTC. Not for navigation or legal "
            "use."
        ),
        license_info={"name": "Apache-2.0", "identifier": "Apache-2.0"},
    )
    for kind, _ in ERROR_STATUS:
        app.add_exception_handler(kind, _error_response)
    if cors_origins is None:
        cors_origins = [o.strip() for o in os.environ.get(CORS_ENV, "").split(",") if o.strip()]
    if cors_origins:
        app.add_middleware(
            CORSMiddleware, allow_origins=cors_origins, allow_methods=["GET", "POST"]
        )

    @app.get("/health", tags=["service"])
    def health() -> Health:
        """Liveness check: the API process answers (the database is not queried)."""
        return Health(status="ok", version=__version__)

    @app.get("/v1/depth", tags=["lookups"])
    def depth(lon: Longitude, lat: Latitude) -> DepthResult:
        """Water depth at a point, from the finest loaded bathymetry grid. Not for navigation."""
        return depth_at(lon, lat)

    @app.get("/v1/zone", tags=["lookups"])
    def zone(lon: Longitude, lat: Latitude) -> ZoneResult:
        """Maritime zone containing a point: territorial sea, EEZ, land or high seas."""
        return maritime_zone_at(lon, lat)

    @app.post("/v1/passes", tags=["satellites"])
    def passes(query: PassQuery) -> list[Pass]:
        """Passes of Sentinel swaths over a sea area, sorted by start time."""
        return passes_over(
            query.zone,
            query.satellites,
            query.horizon_days,
            query.start,
            include_footprint=query.include_footprint,
            tle_source=tle_source,
            status_source=status_source,
        )

    @app.get("/v1/tracks", tags=["satellites"])
    def tracks(
        satellites: Annotated[
            list[str],
            Query(
                min_length=1,
                max_length=MAX_SATELLITES,
                description="Satellites or families; repeat the parameter for several.",
            ),
        ] = ["sentinel-1", "sentinel-2"],  # noqa: B006 - copied per request
        start: Annotated[AwareDatetime | None, Query(description="Default: now.")] = None,
        hours: Annotated[float, Query(gt=0, le=MAX_TRACK_HOURS)] = 24.0,
    ) -> dict[str, Any]:
        """Ground tracks as a GeoJSON FeatureCollection, one Feature per satellite.

        Tracks crossing the antimeridian are MultiLineStrings split at +/-180.
        """
        return ground_tracks(
            satellites, start, hours, tle_source=tle_source, status_source=status_source
        )

    @app.post("/v1/acquisitions", tags=["satellites"])
    def acquisitions(query: AcquisitionQuery) -> list[PassAcquisition]:
        """Past passes over a sea area, each with the catalogue images taken during it.

        ``status`` is ``image_found``, ``no_image``, or ``not_yet_published`` for passes
        of the last 48 hours.
        """
        return check_passes(
            query.zone,
            query.start,
            query.end,
            query.satellites,
            tle_source=tle_source,
            status_source=status_source,
            image_source=image_source,
        )

    @app.post("/v1/images", tags=["satellites"])
    def images(query: ImageQuery) -> list[Image]:
        """Sentinel images acquired over a sea area (catalogue metadata), newest first."""
        return images_over(
            query.zone,
            query.start,
            query.end,
            query.collections,
            query.max_cloud_cover,
            query.limit,
            query.include_footprint,
            image_source=image_source,
        )

    return app


def main(argv: list[str] | None = None) -> None:
    import uvicorn

    parser = argparse.ArgumentParser(prog="marsad-api", description=__doc__.splitlines()[0])
    parser.add_argument("--host", default="127.0.0.1", help="listen address")
    parser.add_argument("--port", type=int, default=8080, help="listen port")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO)
    try:
        db.statement_timeout_ms(db.settings())
    except ValueError as exc:
        parser.error(str(exc))
    uvicorn.run(create_app(), host=args.host, port=args.port)


if __name__ == "__main__":
    main()
