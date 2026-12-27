"""Find when a satellite swath intersects a zone polygon.

Algorithm (per satellite):

1. Propagate the sub-satellite point over the whole interval at a coarse step
   (30 s by default), vectorised.
2. Keep the samples whose nadir is close enough to the zone for the swath to
   reach it (zone radius + swath reach + distance flown in one coarse step),
   and group consecutive samples into candidate windows.
3. In each window, sample at a fine step and test whether the instantaneous
   footprint (a cross-track segment from the swath model) intersects the zone.
4. Refine the first and last intersecting instants by bisection.

The interval is first widened on both sides by more than the longest possible
pass over the zone (:func:`_edge_margin_s`), so that a pass already in progress
at the start of the search, or still in progress at its end, is found with its
real start and end. Passes that do not overlap the requested interval are then
dropped, and the others are flagged with ``overlaps_window_edge`` when they
start before it or end after it.

A pass is the interval between the first and last instant at which the
footprint touches the zone during one candidate window. Its maximum elevation
is the highest elevation of the satellite above the horizon, seen from the
zone centroid at sea level, during that interval.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Literal

import numpy as np
import shapely
from shapely.geometry import LineString
from shapely.geometry.base import BaseGeometry
from skyfield.api import EarthSatellite, wgs84

from marsad.orbits.geodesy import haversine_km, wrap_lon
from marsad.orbits.propagation import Track, subpoints, times
from marsad.orbits.swath import SwathModel, swath_edges, swath_polygon_from_track

# Ground speed of a low Earth orbit sub-satellite point is about 7 km/s.
_GROUND_SPEED_KM_S = 7.5
# Lower bound of the same speed, to bound the duration of a pass from above.
_MIN_GROUND_SPEED_KM_S = 6.0


@dataclass(frozen=True)
class RawPass:
    """A pass as computed, before being wrapped into the public schema."""

    satellite: str
    norad_id: int
    sensor: str
    start: datetime
    end: datetime
    max_elevation_deg: float
    orbit_direction: Literal["ascending", "descending"]
    footprint: BaseGeometry | None = None
    overlaps_window_edge: bool = False


def _zone_frame(zone: BaseGeometry) -> tuple[float, float, float]:
    """Centroid lon/lat and radius (km) of the smallest centroid-centred circle."""
    centroid = zone.centroid
    coords = np.asarray(shapely.get_coordinates(zone))
    radius = float(np.max(haversine_km(centroid.x, centroid.y, coords[:, 0], coords[:, 1])))
    return float(centroid.x), float(centroid.y), radius


def _edge_margin_s(zone_radius_km: float, model: SwathModel, coarse_step_s: float) -> float:
    """Seconds to search beyond each end of the interval to see whole passes.

    The swath can only touch the zone while the nadir is within ``zone radius +
    swath reach`` of the centroid, a disc the satellite crosses in at most its
    diameter divided by the slowest ground speed. Two coarse steps are added for
    the candidate windows to close around it.
    """
    diameter_km = 2.0 * (zone_radius_km + model.max_reach_km)
    return diameter_km / _MIN_GROUND_SPEED_KM_S + 2.0 * coarse_step_s


def _windows(mask: np.ndarray) -> list[tuple[int, int]]:
    """Index ranges ``[i, j]`` (inclusive) of consecutive True values."""
    if not mask.any():
        return []
    padded = np.concatenate([[False], mask, [False]]).astype(int)
    diff = np.diff(padded)
    starts = np.flatnonzero(diff == 1)
    ends = np.flatnonzero(diff == -1) - 1
    return list(zip(starts.tolist(), ends.tolist(), strict=True))


class _FootprintTester:
    """Tests footprint/zone intersection at arbitrary instants of one window."""

    def __init__(self, sat: EarthSatellite, model: SwathModel, zone: BaseGeometry, start: datetime):
        self.sat = sat
        self.model = model
        self.zone = zone
        self.start = start
        self.center_lon = float(zone.centroid.x)
        shapely.prepare(zone)

    def track(self, offsets_s: np.ndarray) -> Track:
        track = subpoints(self.sat, self.start, offsets_s)
        # Express longitudes around the zone so that geometry never jumps.
        return Track(
            track.start,
            track.offsets_s,
            wrap_lon(track.lon, self.center_lon),
            track.lat,
            track.altitude_km,
        )

    def hits(self, offsets_s: np.ndarray) -> np.ndarray:
        """Boolean array: does the footprint intersect the zone at each offset?

        Headings need a neighbour, so each offset is paired with a point 1 s later.
        """
        offsets_s = np.asarray(offsets_s, dtype=float)
        pairs = np.column_stack([offsets_s, offsets_s + 1.0]).ravel()
        track = self.track(pairs)
        left, right = swath_edges(track, self.model)
        left, right = left[::2], right[::2]
        lines = shapely.linestrings(np.stack([left, right], axis=1))
        return np.asarray(shapely.intersects(lines, self.zone))

    def bisect(self, outside: float, inside: float, tolerance_s: float) -> float:
        """Instant where the footprint enters or leaves the zone, to ``tolerance_s``."""
        while abs(inside - outside) > tolerance_s:
            mid = (inside + outside) / 2.0
            if self.hits(np.array([mid]))[0]:
                inside = mid
            else:
                outside = mid
        return inside


def find_passes(
    sat: EarthSatellite,
    model: SwathModel,
    zone: BaseGeometry,
    start: datetime,
    end: datetime,
    *,
    norad_id: int = 0,
    coarse_step_s: float = 30.0,
    fine_step_s: float = 5.0,
    tolerance_s: float = 0.5,
    orbit_directions: frozenset[str] | None = None,
    with_footprint: bool = False,
) -> list[RawPass]:
    """Passes of ``sat`` whose swath intersects ``zone`` between ``start`` and ``end``.

    ``zone`` is a shapely (Multi)Polygon in WGS84 lon/lat that does not span
    more than 180 degrees of longitude, in one continuous frame: a zone crossing
    the antimeridian has longitudes past 180 (see
    :func:`marsad.passes.zones.to_geometry`), never parts on both sides of it.
    ``orbit_directions`` keeps only ascending and/or descending passes (default:
    ``model.acquires_on``).

    Every pass whose real interval overlaps ``[start, end]`` is returned with its
    real start and end, even when these fall outside ``[start, end]``; such a
    pass has ``overlaps_window_edge=True``. Its maximum elevation, direction and
    footprint are those of the whole pass.
    """
    if (end - start).total_seconds() <= 0:
        return []
    directions = model.acquires_on if orbit_directions is None else orbit_directions

    center_lon, center_lat, zone_radius = _zone_frame(zone)
    reach = zone_radius + model.max_reach_km + _GROUND_SPEED_KM_S * coarse_step_s
    margin_s = _edge_margin_s(zone_radius, model, coarse_step_s)
    window_start_s = margin_s
    window_end_s = margin_s + (end - start).total_seconds()
    start = start - timedelta(seconds=margin_s)
    total_s = window_end_s + margin_s

    coarse = np.arange(0.0, total_s + coarse_step_s, coarse_step_s)
    track = subpoints(sat, start, coarse)
    near = haversine_km(center_lon, center_lat, track.lon, track.lat) <= reach

    tester = _FootprintTester(sat, model, zone, start)
    observer = wgs84.latlon(center_lat, center_lon)
    passes: list[RawPass] = []

    for i, j in _windows(near):
        lo = max(coarse[i] - coarse_step_s, 0.0)
        hi = min(coarse[j] + coarse_step_s, total_s)
        fine = np.arange(lo, hi + fine_step_s, fine_step_s)
        fine = fine[fine <= hi]
        if fine.size == 0 or fine[-1] < hi:
            fine = np.append(fine, hi)
        hits = tester.hits(fine)
        if not hits.any():
            continue
        first, last = int(np.argmax(hits)), int(len(hits) - 1 - np.argmax(hits[::-1]))
        t_start = fine[first]
        if first > 0:
            t_start = tester.bisect(fine[first - 1], fine[first], tolerance_s)
        t_end = fine[last]
        if last < len(fine) - 1:
            t_end = tester.bisect(fine[last + 1], fine[last], tolerance_s)

        if t_end < window_start_s or t_start > window_end_s:
            continue
        inside = np.unique(np.concatenate([[t_start], fine[first : last + 1], [t_end]]))
        lat_rate = np.diff(tester.track(np.array([t_start, t_end + 1.0])).lat)[0]
        direction: Literal["ascending", "descending"] = (
            "ascending" if lat_rate > 0 else "descending"
        )
        if direction not in directions:
            continue

        alt, _, _ = (sat - observer).at(times(start, inside)).altaz()
        footprint = None
        if with_footprint:
            span = inside if inside.size >= 2 else np.array([t_start, t_start + 1.0])
            strip = swath_polygon_from_track(tester.track(span), model)
            footprint = strip.intersection(zone)

        passes.append(
            RawPass(
                satellite=sat.name,
                norad_id=norad_id,
                sensor=model.key,
                start=start + timedelta(seconds=float(t_start)),
                end=start + timedelta(seconds=float(t_end)),
                max_elevation_deg=float(np.max(np.atleast_1d(alt.degrees))),
                orbit_direction=direction,
                footprint=footprint,
                overlaps_window_edge=bool(t_start < window_start_s or t_end > window_end_s),
            )
        )
    return passes


def footprint_line(
    sat: EarthSatellite, model: SwathModel, at: datetime, center_lon: float = 0.0
) -> LineString:
    """Instantaneous footprint of the swath at ``at`` (a cross-track segment).

    Longitudes are expressed in ``[center_lon - 180, center_lon + 180)``.
    """
    track = subpoints(sat, at, np.array([0.0, 1.0]))
    track = Track(
        track.start, track.offsets_s, wrap_lon(track.lon, center_lon), track.lat, track.altitude_km
    )
    left, right = swath_edges(track, model)
    return LineString([tuple(left[0]), tuple(right[0])])
