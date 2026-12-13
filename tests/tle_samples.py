"""Real Sentinel element sets from tests/fixtures, shared by unit and integration tests."""

from datetime import UTC, datetime
from pathlib import Path

from marsad.orbits.celestrak import TLE, parse_tle

FIXTURES = Path(__file__).resolve().parent / "fixtures"

#: Close to the epochs of the fixture elements (10 to 13 December 2026).
T0 = datetime(2026, 12, 13, tzinfo=UTC)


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
