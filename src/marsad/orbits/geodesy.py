"""Small spherical-Earth helpers, vectorised with numpy.

A sphere is accurate to a few kilometres at the scale of a satellite swath,
which is well inside the uncertainty of the simplified swath model.
"""

from __future__ import annotations

import numpy as np

EARTH_RADIUS_KM = 6371.0088  # IUGG mean radius


def haversine_km(lon1, lat1, lon2, lat2):
    """Great-circle distance in km between points given in degrees."""
    lon1, lat1, lon2, lat2 = map(np.radians, (lon1, lat1, lon2, lat2))
    a = (
        np.sin((lat2 - lat1) / 2) ** 2
        + np.cos(lat1) * np.cos(lat2) * np.sin((lon2 - lon1) / 2) ** 2
    )
    return 2 * EARTH_RADIUS_KM * np.arcsin(np.sqrt(np.clip(a, 0.0, 1.0)))


def initial_bearing_deg(lon1, lat1, lon2, lat2):
    """Initial bearing (degrees clockwise from north) from point 1 to point 2."""
    lon1, lat1, lon2, lat2 = map(np.radians, (lon1, lat1, lon2, lat2))
    dlon = lon2 - lon1
    y = np.sin(dlon) * np.cos(lat2)
    x = np.cos(lat1) * np.sin(lat2) - np.sin(lat1) * np.cos(lat2) * np.cos(dlon)
    return np.degrees(np.arctan2(y, x)) % 360.0


def destination(lon, lat, bearing_deg, distance_km):
    """Point reached from (lon, lat) after ``distance_km`` along ``bearing_deg``.

    Returns ``(lon, lat)`` in degrees; longitudes are continuous with the input
    (not wrapped to [-180, 180]) so that short lines never jump across the map.
    """
    lat1 = np.radians(lat)
    brg = np.radians(bearing_deg)
    delta = np.asarray(distance_km) / EARTH_RADIUS_KM
    lat2 = np.arcsin(np.sin(lat1) * np.cos(delta) + np.cos(lat1) * np.sin(delta) * np.cos(brg))
    dlon = np.arctan2(
        np.sin(brg) * np.sin(delta) * np.cos(lat1),
        np.cos(delta) - np.sin(lat1) * np.sin(lat2),
    )
    return np.asarray(lon) + np.degrees(dlon), np.degrees(lat2)


def wrap_lon(lon, center: float = 0.0):
    """Wrap longitudes into ``[center - 180, center + 180)``."""
    return (np.asarray(lon) - center + 180.0) % 360.0 - 180.0 + center
