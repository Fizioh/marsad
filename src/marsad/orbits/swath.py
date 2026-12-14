"""Simplified swath models and swath polygons.

Each sensor is modelled as a band on the ground, perpendicular to the ground
track, between a near and a far cross-track distance from nadir. See
``docs/swath-model.md`` for the figures, their sources and the assumptions.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta

import numpy as np
from shapely.geometry import LineString, Polygon

from marsad.orbits.geodesy import EARTH_RADIUS_KM, destination, initial_bearing_deg
from marsad.orbits.propagation import Track, ground_track


def ground_range_from_incidence_km(incidence_deg, altitude_km):
    """Ground distance from nadir of a point seen at a given incidence angle.

    Spherical Earth: the look angle at the satellite is
    ``asin(R sin(incidence) / (R + h))`` and the Earth central angle is
    ``incidence - look``.
    """
    inc = np.radians(incidence_deg)
    look = np.arcsin(EARTH_RADIUS_KM * np.sin(inc) / (EARTH_RADIUS_KM + np.asarray(altitude_km)))
    return EARTH_RADIUS_KM * (inc - look)


@dataclass(frozen=True)
class SwathModel:
    """A band from ``near`` to ``far`` cross-track, on one side or centred.

    Signed cross-track distances: positive is to the right of the direction of
    flight. For incidence-based models the distances depend on altitude.
    """

    key: str
    label: str
    nominal_width_km: float
    # Either fixed signed distances...
    left_km: float | None = None
    right_km: float | None = None
    # ...or an incidence range on one side (SAR), right of the track unless look is "left".
    incidence_deg: tuple[float, float] | None = None
    look: str = "right"
    # Orbit directions on which the sensor normally acquires.
    acquires_on: frozenset[str] = frozenset({"ascending", "descending"})

    def edges_km(self, altitude_km) -> tuple[np.ndarray, np.ndarray]:
        """Signed cross-track distances (left edge, right edge) for each altitude."""
        altitude_km = np.atleast_1d(np.asarray(altitude_km, dtype=float))
        if self.incidence_deg is not None:
            near, far = self.incidence_deg
            near_km = ground_range_from_incidence_km(near, altitude_km)
            far_km = ground_range_from_incidence_km(far, altitude_km)
            if self.look == "left":
                return -far_km, -near_km
            return near_km, far_km
        assert self.left_km is not None and self.right_km is not None
        return np.full_like(altitude_km, self.left_km), np.full_like(altitude_km, self.right_km)

    @property
    def max_reach_km(self) -> float:
        """Largest distance from nadir the swath can reach (for pre-filtering)."""
        if self.incidence_deg is not None:
            return float(ground_range_from_incidence_km(self.incidence_deg[1], 900.0))
        return max(abs(self.left_km or 0.0), abs(self.right_km or 0.0))


SWATH_MODELS: dict[str, SwathModel] = {
    # Sentinel-1 C-SAR, Interferometric Wide swath mode: right-looking, 250 km
    # nominal swath. Near edge of IW1 and far edge of IW3 at the lowest orbit
    # altitude (SentiWiki), which give 250 km at 693 km; the 29.1 to 46.0 degree
    # range is the envelope over all altitudes and would give 274 km.
    "s1-iw": SwathModel(
        key="s1-iw",
        label="Sentinel-1 C-SAR IW",
        nominal_width_km=250.0,
        incidence_deg=(30.86, 46.0),
    ),
    # Sentinel-2 MSI: 290 km swath centred on nadir; acquires on the descending
    # (daytime, about 10:30 local time) part of the orbit only.
    "s2-msi": SwathModel(
        key="s2-msi",
        label="Sentinel-2 MSI",
        nominal_width_km=290.0,
        left_km=-145.0,
        right_km=145.0,
        acquires_on=frozenset({"descending"}),
    ),
    # Landsat 8 and 9 OLI (and TIRS, same swath): 185 km swath centred on nadir;
    # daytime images on the descending part of the orbit (about 10:00 local time).
    "landsat-oli": SwathModel(
        key="landsat-oli",
        label="Landsat 8/9 OLI",
        nominal_width_km=185.0,
        left_km=-92.5,
        right_km=92.5,
        acquires_on=frozenset({"descending"}),
    ),
    # NISAR L-band SAR (NASA): incidence 33 to 47 degrees (eoPortal, table 3), which
    # gives about 254 km at 747 km; nominal swath 242 km. Left-looking: the frames
    # published in September 2026 match the left side and miss the right side by about
    # 45 minutes (docs/swath-model.md). Acquires on ascending and descending passes.
    "nisar-lsar": SwathModel(
        key="nisar-lsar",
        label="NISAR L-SAR",
        nominal_width_km=242.0,
        incidence_deg=(33.0, 47.0),
        look="left",
    ),
    # VIIRS on NOAA-20 and NOAA-21: 3040 km swath centred on nadir. The day/night band
    # images by day and by night (it sees ship lights), so both orbit directions count.
    "viirs": SwathModel(
        key="viirs",
        label="VIIRS",
        nominal_width_km=3040.0,
        left_km=-1520.0,
        right_km=1520.0,
    ),
}


def get_swath_model(key: str) -> SwathModel:
    try:
        return SWATH_MODELS[key]
    except KeyError:
        raise ValueError(f"unknown swath model {key!r}; known: {sorted(SWATH_MODELS)}") from None


def headings_deg(track: Track) -> np.ndarray:
    """Direction of flight of the sub-satellite point at each sample."""
    lon, lat = track.lon, track.lat
    if len(lon) < 2:
        raise ValueError("at least two samples are needed to know the direction of flight")
    heading = np.empty_like(lon)
    heading[:-1] = initial_bearing_deg(lon[:-1], lat[:-1], lon[1:], lat[1:])
    # Last point: reverse bearing from the previous point.
    heading[-1] = (initial_bearing_deg(lon[-1], lat[-1], lon[-2], lat[-2]) + 180.0) % 360.0
    return heading


def swath_edges(track: Track, model: SwathModel) -> tuple[np.ndarray, np.ndarray]:
    """Left and right swath edge points, shape ``(n, 2)`` each, as (lon, lat).

    Longitudes are continuous with the (unwrapped) track longitudes.
    """
    lon = np.degrees(np.unwrap(np.radians(track.lon)))
    heading = headings_deg(track)
    left_km, right_km = model.edges_km(track.altitude_km)
    right_bearing = (heading + 90.0) % 360.0
    left = np.column_stack(destination(lon, track.lat, right_bearing, left_km))
    right = np.column_stack(destination(lon, track.lat, right_bearing, right_km))
    return left, right


def cross_track_lines(track: Track, model: SwathModel) -> list[LineString]:
    """The instantaneous footprint (a cross-track segment) at each sample."""
    left, right = swath_edges(track, model)
    return [LineString([tuple(a), tuple(b)]) for a, b in zip(left, right, strict=True)]


def swath_polygon_from_track(track: Track, model: SwathModel) -> Polygon:
    """Polygon swept by the swath along ``track``.

    Longitudes are unwrapped (they can leave [-180, 180] when the track crosses
    the antimeridian); use :func:`marsad.orbits.geodesy.wrap_lon` or split the
    polygon if you need wrapped output.
    """
    left, right = swath_edges(track, model)
    ring = np.vstack([left, right[::-1], left[:1]])
    polygon = Polygon(ring)
    return polygon if polygon.is_valid else polygon.buffer(0)


def swath_polygon(
    sat,
    model: SwathModel,
    start: datetime,
    end: datetime,
    step: timedelta = timedelta(seconds=10),
) -> Polygon:
    """Swath polygon of ``sat`` between ``start`` and ``end``.

    Meant for a single pass (a few minutes). Over long intervals the polygon
    overlaps itself and loses meaning.
    """
    if (end - start).total_seconds() < step.total_seconds():
        end = start + step
    return swath_polygon_from_track(ground_track(sat, start, end, step), model)


def nominal_width_check(model: SwathModel, altitude_km: float) -> float:
    """Modelled swath width in km at a given altitude (for documentation and tests)."""
    left, right = model.edges_km(altitude_km)
    return float(right[0] - left[0])


__all__ = [
    "SWATH_MODELS",
    "SwathModel",
    "cross_track_lines",
    "get_swath_model",
    "ground_range_from_incidence_km",
    "headings_deg",
    "nominal_width_check",
    "swath_edges",
    "swath_polygon",
    "swath_polygon_from_track",
]
