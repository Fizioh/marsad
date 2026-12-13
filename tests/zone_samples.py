"""Synthetic Marine Regions-like features shared by unit and integration tests."""


def square(west: float, south: float, east: float, north: float) -> dict:
    ring = [[west, south], [east, south], [east, north], [west, north], [west, south]]
    return {"type": "Polygon", "coordinates": [ring]}


def feature(geometry: dict | None, **properties) -> dict:
    return {"type": "Feature", "geometry": geometry, "properties": properties}


def collection(*features: dict) -> dict:
    return {"type": "FeatureCollection", "features": list(features)}


# Attribute names as published by Marine Regions (EEZ v12 / 12 nm layers).
EEZ_A = feature(
    square(10, 10, 12, 12),
    MRGID=1001,
    GEONAME="Atlantis Exclusive Economic Zone",
    POL_TYPE="200NM",
    SOVEREIGN1="Atlantis",
    TERRITORY1="Atlantis",
)
EEZ_JOINT = feature(
    square(12, 10, 13, 12),
    mrgid="1002",
    geoname="Joint regime area: Atlantis / Lemuria",
    pol_type="Joint regime",
    sovereign1="Atlantis",
    sovereign2="Lemuria",
    territory1="Atlantis",
    territory2="Lemuria",
)
TS_A = feature(
    square(10, 10, 10.5, 12),
    mrgid=2001,
    geoname="Atlantis 12 NM",
    pol_type="12NM",
    sovereign1="Atlantis",
    territory1="Atlantis",
)
