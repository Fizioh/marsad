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
        for line in (FIXTURES / "satellite_tle.txt").read_text().splitlines()
        if line.strip() and not line.startswith("#")
    ]
    tles = {}
    for i in range(0, len(lines), 3):
        tle = parse_tle("\n".join(lines[i : i + 3]))
        tles[tle.norad_id] = tle
    return tles


def fill_satcat_cache(
    root: Path, fetched_at: datetime, codes: dict[int, str] | None = None
) -> None:
    """Write a fresh SATCAT cache entry for every catalogue satellite under ``root``.

    The status is operational (``+``) unless ``codes`` gives another one. Lets the
    default SATCAT source run offline: no request is made while the cache is fresh.
    """
    from marsad.orbits.catalog import SATELLITES
    from marsad.orbits.satcat import SatcatRecord, cache_path, write_cache

    codes = codes or {}
    for sat in SATELLITES:
        record = SatcatRecord(
            sat.norad_id, sat.name, codes.get(sat.norad_id, "+"), fetched_at=fetched_at
        )
        write_cache(cache_path(sat.norad_id, root), record)
