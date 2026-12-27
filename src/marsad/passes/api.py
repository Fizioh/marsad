"""Public entry point: the next passes of satellites over a zone."""

from __future__ import annotations

import logging
from collections.abc import Callable, Iterable
from datetime import UTC, datetime, timedelta

from shapely.geometry import mapping

from marsad.orbits import satcat
from marsad.orbits.catalog import Satellite, resolve_satellites
from marsad.orbits.celestrak import TLE, fetch_tle
from marsad.orbits.propagation import to_satellite
from marsad.orbits.swath import get_swath_model
from marsad.passes.compute import find_passes
from marsad.passes.schemas import Pass, PassQuery
from marsad.passes.zones import Zone, ZoneResolver, to_geometry, wrap_to_rfc7946

logger = logging.getLogger(__name__)

TLESource = Callable[[int], TLE]

#: Warn when predictions go further than this past the element epoch.
TLE_STALE_AFTER = timedelta(days=14)


def next_passes(
    zone: Zone,
    satellites: Iterable[str] | str,
    horizon_days: float,
    start: datetime | None = None,
    *,
    tle_source: TLESource | None = None,
    status_source: satcat.StatusSource | None = None,
    zone_resolver: ZoneResolver | None = None,
    all_orbit_directions: bool = False,
    include_footprint: bool = False,
) -> list[Pass]:
    """Passes of the satellites' swaths over ``zone``, sorted by start time.

    Every pass that overlaps the search window ``[start, start + horizon_days]``
    is returned with its real start and end. A pass already in progress at the
    start of the window (so it comes first, with a ``start`` before the window)
    or still in progress at its end has ``overlaps_window_edge=True``.

    Args:
        zone: GeoJSON Polygon/MultiPolygon (geometry or Feature dict), a shapely
            (Multi)Polygon, or a maritime zone name (needs ``zone_resolver``).
            A zone crossing the antimeridian is given split at +/-180 into a
            MultiPolygon, or with longitudes going past 180 (175 to 185).
        satellites: names (``"SENTINEL-2B"``, ``"S2B"``, ``"L9"``), families
            (``"sentinel-1"``, ``"sentinel-2"``, ``"landsat"``: members in operation on the
            start date, see ``status_source``) or NORAD ids.
        horizon_days: how far ahead to look, from 0 to 16 days.
        start: timezone-aware start of the search; defaults to now (UTC).
        tle_source: function returning the elements for a NORAD id; defaults to
            CelesTrak with the local cache (:func:`marsad.orbits.celestrak.fetch_tle`).
        status_source: function returning the SATCAT status of NORAD ids, used to
            leave nonoperational satellites out of families; defaults to CelesTrak
            SATCAT with the local cache (:func:`marsad.orbits.satcat.load_status`),
            which falls back to the hard-coded catalogue when SATCAT is unreachable.
            Only called when a family is requested.
        zone_resolver: turns a zone name into a polygon.
        all_orbit_directions: also return passes on which the sensor normally
            does not acquire (Sentinel-2 and Landsat ascending, night-time passes).
        include_footprint: add the covered part of the zone as GeoJSON, with
            longitudes in [-180, 180] (split at the antimeridian if needed).

    Raises:
        UnknownSatelliteError: a satellite is not supported.
        InvalidZoneError: the zone is not a valid lon/lat polygon.
        NotImplementedError: a zone name is given without a resolver.
        pydantic.ValidationError: invalid horizon or naive start datetime.
    """
    query = PassQuery(
        satellites=[satellites] if isinstance(satellites, str) else list(satellites),
        horizon_days=horizon_days,
        start=start,
    )
    begin = (query.start or datetime.now(UTC)).astimezone(UTC)
    # Families expand to the satellites in operation when the search starts.
    sats: list[Satellite] = resolve_satellites(
        query.satellites,
        on=begin,
        status_source=status_source if status_source is not None else satcat.load_status,
    )
    geometry = to_geometry(zone, zone_resolver)
    end = begin + timedelta(days=query.horizon_days)
    if end <= begin:
        return []

    source = tle_source or fetch_tle
    results: list[Pass] = []
    for sat in sats:
        tle = source(sat.norad_id)
        orbit = to_satellite(tle)
        epoch = orbit.epoch.utc_datetime()
        if end - epoch > TLE_STALE_AFTER or epoch - begin > TLE_STALE_AFTER:
            logger.warning(
                "elements of %s (epoch %s) are far from the requested period; "
                "pass times may be off by minutes",
                sat.name,
                epoch.isoformat(),
            )
        model = get_swath_model(sat.sensor)
        directions = frozenset({"ascending", "descending"}) if all_orbit_directions else None
        for raw in find_passes(
            orbit,
            model,
            geometry,
            begin,
            end,
            norad_id=sat.norad_id,
            orbit_directions=directions,
            with_footprint=include_footprint,
        ):
            results.append(
                Pass(
                    satellite=sat.name,
                    norad_id=raw.norad_id,
                    sensor=raw.sensor,
                    start=raw.start,
                    end=raw.end,
                    max_elevation_deg=round(raw.max_elevation_deg, 2),
                    orbit_direction=raw.orbit_direction,
                    footprint=(
                        mapping(wrap_to_rfc7946(raw.footprint))
                        if raw.footprint is not None
                        else None
                    ),
                    overlaps_window_edge=raw.overlaps_window_edge,
                )
            )
    results.sort(key=lambda p: (p.start, p.satellite))
    return results
