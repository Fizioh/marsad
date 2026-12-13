from tle_samples import FIXTURES, T0, load_fixture_tles

__all__ = ["DEMO_ZONE", "FIXTURES", "T0", "load_fixture_tles"]

#: Demonstration area: Sharjah coast, Gulf of Oman, approach to Hormuz.
DEMO_ZONE = {
    "type": "Polygon",
    "coordinates": [[[54.0, 22.0], [60.0, 22.0], [60.0, 27.0], [54.0, 27.0], [54.0, 22.0]]],
}
