"""Satellite positions and ground tracks with Skyfield (SGP4)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from functools import lru_cache

import numpy as np
from skyfield.api import EarthSatellite, load, wgs84
from skyfield.nutationlib import iau2000b_radians
from skyfield.timelib import Time, Timescale

from marsad.orbits.celestrak import TLE


@lru_cache(maxsize=1)
def timescale() -> Timescale:
    """Skyfield timescale using its built-in tables: no download needed."""
    return load.timescale(builtin=True)


def to_satellite(tle: TLE) -> EarthSatellite:
    return EarthSatellite(tle.line1, tle.line2, tle.name, timescale())


def _require_aware(value: datetime, name: str) -> datetime:
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError(f"{name} must be timezone-aware (for example UTC)")
    return value.astimezone(UTC)


def times(start: datetime, offsets_s: np.ndarray) -> Time:
    """Skyfield times at ``start`` plus each offset in seconds.

    Uses the IAU 2000B nutation model (about 1 milliarcsecond, i.e. centimetres
    on the ground) instead of the full IAU 2000A series, which is about ten
    times slower and dominated the run time of pass searches.
    """
    start = _require_aware(start, "start")
    seconds = start.second + start.microsecond / 1e6 + np.asarray(offsets_s, dtype=float)
    t = timescale().utc(start.year, start.month, start.day, start.hour, start.minute, seconds)
    t._nutation_angles_radians = iau2000b_radians(t)
    return t


@dataclass(frozen=True)
class Track:
    """Sub-satellite points over a time interval (all arrays have one entry per sample)."""

    start: datetime
    offsets_s: np.ndarray
    lon: np.ndarray
    lat: np.ndarray
    altitude_km: np.ndarray

    def datetimes(self) -> list[datetime]:
        return [self.start + timedelta(seconds=float(s)) for s in self.offsets_s]


def subpoints(sat: EarthSatellite, start: datetime, offsets_s: np.ndarray) -> Track:
    """Geodetic (WGS84) sub-satellite points at ``start`` + ``offsets_s``."""
    start = _require_aware(start, "start")
    offsets_s = np.asarray(offsets_s, dtype=float)
    geo = sat.at(times(start, offsets_s))
    lat, lon = wgs84.latlon_of(geo)
    height = wgs84.height_of(geo)
    return Track(
        start=start,
        offsets_s=offsets_s,
        lon=np.atleast_1d(lon.degrees),
        lat=np.atleast_1d(lat.degrees),
        altitude_km=np.atleast_1d(height.km),
    )


def ground_track(
    sat: EarthSatellite, start: datetime, end: datetime, step: timedelta = timedelta(seconds=60)
) -> Track:
    """Sub-satellite points from ``start`` to ``end`` (inclusive) every ``step``."""
    start = _require_aware(start, "start")
    end = _require_aware(end, "end")
    if end < start:
        raise ValueError("end must not be before start")
    step_s = step.total_seconds()
    if step_s <= 0:
        raise ValueError("step must be positive")
    total = (end - start).total_seconds()
    offsets = np.arange(0.0, total + 1e-9, step_s)
    if offsets[-1] < total:
        offsets = np.append(offsets, total)
    return subpoints(sat, start, offsets)


def split_antimeridian(lon: np.ndarray, lat: np.ndarray) -> list[list[list[float]]]:
    """Split a polyline wherever it crosses the antimeridian (RFC 7946, 3.1.9).

    The crossing latitude is interpolated so both pieces end exactly on +/-180.
    """
    parts: list[list[list[float]]] = []
    current: list[list[float]] = [[float(lon[0]), float(lat[0])]]
    for i in range(1, len(lon)):
        lon0, lat0, lon1, lat1 = lon[i - 1], lat[i - 1], lon[i], lat[i]
        if abs(lon1 - lon0) > 180.0:
            # Unwrap the second point next to the first, interpolate on +/-180.
            edge = 180.0 if lon0 > 0 else -180.0
            lon1_unwrapped = lon1 + (360.0 if lon0 > 0 else -360.0)
            frac = (edge - lon0) / (lon1_unwrapped - lon0)
            lat_cross = float(lat0 + frac * (lat1 - lat0))
            current.append([edge, lat_cross])
            parts.append(current)
            current = [[-edge, lat_cross]]
        current.append([float(lon1), float(lat1)])
    parts.append(current)
    return [p for p in parts if len(p) >= 2]


def ground_track_geojson(
    sat: EarthSatellite,
    start: datetime,
    duration: timedelta = timedelta(hours=24),
    step: timedelta = timedelta(seconds=60),
) -> dict:
    """Ground track as a GeoJSON Feature.

    The geometry is a ``LineString`` when the track stays on one side of the
    antimeridian and a ``MultiLineString`` (one part per crossing) otherwise,
    as RFC 7946 recommends.
    """
    start = _require_aware(start, "start")
    track = ground_track(sat, start, start + duration, step)
    parts = split_antimeridian(track.lon, track.lat)
    geometry = (
        {"type": "LineString", "coordinates": parts[0]}
        if len(parts) == 1
        else {"type": "MultiLineString", "coordinates": parts}
    )
    return {
        "type": "Feature",
        "geometry": geometry,
        "properties": {
            "satellite": sat.name,
            "start": start.isoformat(),
            "end": (start + duration).isoformat(),
            "step_seconds": step.total_seconds(),
        },
    }
