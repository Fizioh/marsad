"""Ground tracks of satellites, as GeoJSON for maps."""

from __future__ import annotations

from collections.abc import Iterable
from datetime import UTC, datetime, timedelta
from typing import Any

from marsad.orbits import satcat
from marsad.orbits.catalog import resolve_satellites
from marsad.orbits.celestrak import fetch_tle
from marsad.orbits.propagation import ground_track_geojson, to_satellite
from marsad.passes.api import TLESource

#: Longest track returned, and the step between two points (one Sentinel orbit is about
#: 100 minutes, so a 60 s step gives about 100 points per orbit).
MAX_TRACK_HOURS = 48.0
TRACK_STEP = timedelta(seconds=60)


def ground_tracks(
    satellites: Iterable[str] | str,
    start: datetime | None = None,
    hours: float = 24.0,
    *,
    tle_source: TLESource | None = None,
    status_source: satcat.StatusSource | None = None,
) -> dict[str, Any]:
    """Ground tracks of the satellites as a GeoJSON FeatureCollection.

    One Feature per satellite, a ``LineString`` or, when the track crosses the
    antimeridian, a ``MultiLineString`` split at +/-180 (RFC 7946). Each Feature has the
    satellite's ``satellite`` name, ``norad_id``, ``sensor``, ``start``, ``end`` and
    ``step_seconds`` as properties. Families (``"sentinel-1"``) expand to the members in
    operation at ``start``, as for :func:`marsad.passes.next_passes`.

    Raises:
        ValueError: ``hours`` out of range or a naive ``start``.
        UnknownSatelliteError: a satellite is not supported.
    """
    if not 0 < hours <= MAX_TRACK_HOURS:
        raise ValueError(f"hours must be more than 0 and at most {MAX_TRACK_HOURS:g}")
    if start is not None and start.tzinfo is None:
        raise ValueError("start must have a time zone")
    begin = (start or datetime.now(UTC)).astimezone(UTC)
    names = [satellites] if isinstance(satellites, str) else list(satellites)
    sats = resolve_satellites(
        names,
        on=begin,
        status_source=status_source if status_source is not None else satcat.load_status,
    )
    source = tle_source or fetch_tle
    features = []
    for sat in sats:
        feature = ground_track_geojson(
            to_satellite(source(sat.norad_id)), begin, timedelta(hours=hours), TRACK_STEP
        )
        feature["properties"].update(satellite=sat.name, norad_id=sat.norad_id, sensor=sat.sensor)
        features.append(feature)
    return {"type": "FeatureCollection", "features": features}
