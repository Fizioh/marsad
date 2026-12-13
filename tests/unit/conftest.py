from datetime import UTC, datetime
from pathlib import Path

import pytest

from marsad.orbits.celestrak import TLE, parse_tle

FIXTURES = Path(__file__).resolve().parent.parent / "fixtures"

#: Close to the epochs of the fixture elements (10 to 13 December 2026).
T0 = datetime(2026, 12, 13, tzinfo=UTC)

#: Demonstration area: Sharjah coast, Gulf of Oman, approach to Hormuz.
DEMO_ZONE = {
    "type": "Polygon",
    "coordinates": [[[54.0, 22.0], [60.0, 22.0], [60.0, 27.0], [54.0, 27.0], [54.0, 22.0]]],
}


def load_fixture_tles() -> dict[int, TLE]:
    lines = [
        line
        for line in (FIXTURES / "sentinel_tle.txt").read_text().splitlines()
        if line.strip() and not line.startswith("#")
    ]
    tles = {}
    for i in range(0, len(lines), 3):
        tle = parse_tle("\n".join(lines[i : i + 3]))
        tles[tle.norad_id] = tle
    return tles


@pytest.fixture(scope="session")
def fixture_tles() -> dict[int, TLE]:
    return load_fixture_tles()


@pytest.fixture(scope="session")
def tle_source(fixture_tles):
    def source(norad_id: int) -> TLE:
        return fixture_tles[norad_id]

    return source
