"""When a planned data take is over a zone.

A plan gives a data take's start, stop and ground footprint, not the time of each point
of the footprint. Points are dated by their position along the track: in an inertial
frame the satellite moves on a great circle at a near-constant rate (Sentinel orbits are
almost circular), so time is linear in the angle along that circle.

1. The footprint vertices are turned into unit vectors and rotated from the Earth-fixed
   frame to an inertial one using a first estimate of their time.
2. The orbit plane is the plane through the Earth's centre that best fits them (the
   footprint is a band along the ground track, offset to the side for a SAR, which
   leaves the plane unchanged).
3. Each vertex gets its angle along that plane; the footprint's extreme angles are the
   start and stop edges, so the angle maps linearly to time between ``start`` and
   ``stop``. Steps 1 to 3 are repeated with the new times.

The direction of flight is not in the footprint. It comes from the local solar time at
the footprint: Sentinel-1 ascends at about 18:00 and descends at about 06:00, Sentinel-2
descends at about 10:30 and ascends at about 22:30, so a pass between 12:00 and 24:00
local solar time is ascending (northbound). Data takes that go over a pole are not
supported.

The time over a zone is the first and last time a cross-track line of the footprint
touches the zone, the same definition as a predicted pass.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta

import numpy as np
from shapely.affinity import translate
from shapely.geometry.base import BaseGeometry

from marsad.validation.plans import DataTake

#: Earth rotation rate (rad/s, sidereal).
EARTH_RATE = 7.2921150e-5
_ITERATIONS = 4


def _unit_vectors(lon_deg: np.ndarray, lat_deg: np.ndarray) -> np.ndarray:
    lon, lat = np.radians(lon_deg), np.radians(lat_deg)
    return np.column_stack((np.cos(lat) * np.cos(lon), np.cos(lat) * np.sin(lon), np.sin(lat)))


def _to_inertial(vectors: np.ndarray, dt_s: np.ndarray) -> np.ndarray:
    """Rotate Earth-fixed vectors by the Earth rotation since the reference time."""
    angle = EARTH_RATE * dt_s
    c, s = np.cos(angle), np.sin(angle)
    x, y, z = vectors[:, 0], vectors[:, 1], vectors[:, 2]
    return np.column_stack((c * x - s * y, s * x + c * y, z))


def _vertices(geometry: BaseGeometry) -> np.ndarray:
    polygons = getattr(geometry, "geoms", [geometry])
    points = [np.asarray(p.exterior.coords)[:, :2] for p in polygons if not p.is_empty]
    return np.vstack(points) if points else np.empty((0, 2))


def is_ascending(take: DataTake) -> bool:
    """True when the data take flies northbound (see the module docstring)."""
    middle = take.start + (take.stop - take.start) / 2
    lon = take.footprint.centroid.x
    hours = middle.hour + middle.minute / 60 + middle.second / 3600 + lon / 15.0
    return 12.0 <= hours % 24.0 < 24.0


@dataclass(frozen=True)
class AlongTrack:
    """Dates points of one data take from their position along the track."""

    take: DataTake
    basis: np.ndarray  # rows b1, b2: in-plane axes, angle = atan2(x.b2, x.b1)
    sign: float  # +1 when the angle grows with time
    angle_start: float
    angle_stop: float

    @property
    def duration_s(self) -> float:
        return (self.take.stop - self.take.start).total_seconds()

    @property
    def middle_s(self) -> float:
        return self.duration_s / 2.0

    def _angles(self, inertial: np.ndarray) -> np.ndarray:
        return self.sign * np.arctan2(inertial @ self.basis[1], inertial @ self.basis[0])

    def seconds(self, lon: np.ndarray, lat: np.ndarray) -> np.ndarray:
        """Seconds after ``take.start`` at which the track is abreast of each point."""
        vectors = _unit_vectors(np.asarray(lon, float), np.asarray(lat, float))
        t = np.full(len(vectors), self.middle_s)
        for _ in range(_ITERATIONS):
            angles = self._angles(_to_inertial(vectors, t - self.middle_s))
            t = (angles - self.angle_start) / (self.angle_stop - self.angle_start)
            t = t * self.duration_s
        return t


def along_track(take: DataTake) -> AlongTrack:
    """Fit the orbit plane of ``take`` from its footprint."""
    coords = _vertices(take.footprint)
    if len(coords) < 3:
        raise ValueError(f"data take {take.datatake_id}: footprint has too few vertices")
    vectors = _unit_vectors(coords[:, 0], coords[:, 1])
    duration = (take.stop - take.start).total_seconds()
    if duration <= 0:
        raise ValueError(f"data take {take.datatake_id}: stop is not after start")
    ascending = is_ascending(take)
    t = np.full(len(vectors), duration / 2.0)
    fit: AlongTrack | None = None
    for _ in range(_ITERATIONS):
        inertial = _to_inertial(vectors, t - duration / 2.0)
        # Plane through the centre that best fits the points: smallest singular vector.
        _, _, vt = np.linalg.svd(inertial, full_matrices=False)
        normal = vt[2]
        b1 = inertial.mean(axis=0)
        b1 -= normal * (b1 @ normal)
        b1 /= np.linalg.norm(b1)
        b2 = np.cross(normal, b1)
        angles = np.arctan2(inertial @ b2, inertial @ b1)
        # Northbound flights: time grows with latitude (z), southbound: the reverse.
        trend = np.polyfit(angles, inertial[:, 2], 1)[0]
        sign = 1.0 if (trend > 0) == ascending else -1.0
        signed = sign * angles
        fit = AlongTrack(
            take=take,
            basis=np.vstack((b1, b2)),
            sign=sign,
            angle_start=float(signed.min()),
            angle_stop=float(signed.max()),
        )
        t = (signed - fit.angle_start) / (fit.angle_stop - fit.angle_start) * duration
    assert fit is not None
    return fit


def interval_over_zone(take: DataTake, zone: BaseGeometry) -> tuple[datetime, datetime] | None:
    """First and last time the data take's footprint touches ``zone``, or None."""
    # Footprint longitudes may go past ±180°: look for the zone one turn away too.
    parts = (take.footprint.intersection(translate(zone, turn)) for turn in (0.0, -360.0, 360.0))
    part = next((p for p in parts if not p.is_empty), None)
    if part is None:
        return None
    polygons = [g for g in getattr(part, "geoms", [part]) if g.geom_type == "Polygon"]
    if not polygons:
        return None
    coords = np.vstack([np.asarray(p.exterior.coords)[:, :2] for p in polygons])
    seconds = along_track(take).seconds(coords[:, 0], coords[:, 1])
    seconds = np.clip(seconds, 0.0, (take.stop - take.start).total_seconds())
    return (
        take.start + timedelta(seconds=float(seconds.min())),
        take.start + timedelta(seconds=float(seconds.max())),
    )
