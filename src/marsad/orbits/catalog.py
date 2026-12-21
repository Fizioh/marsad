"""Satellites supported by Marsad and how user input maps to them."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import UTC, date, datetime

from marsad.orbits.satcat import NON_OPERATIONAL_CODES, SatcatRecord, StatusSource


@dataclass(frozen=True)
class Satellite:
    """A satellite Marsad can predict passes for.

    ``sensor`` is the key of the swath model in :mod:`marsad.orbits.swath`.
    ``operations_end`` is the last day (UTC) of routine operations, when known: after
    it, the satellite is no longer part of its family, but it can still be requested by
    name or NORAD id.
    """

    name: str
    norad_id: int
    family: str
    sensor: str
    operations_end: date | None = None
    note: str = ""

    def active_on(self, day: date | datetime) -> bool:
        """Whether the satellite is in routine operations on ``day`` (UTC)."""
        return self.operations_end is None or _utc_date(day) <= self.operations_end

    def in_operation(self, day: date | datetime, status: SatcatRecord | None = None) -> bool:
        """Whether the satellite belongs to its family on ``day`` (UTC).

        False after ``operations_end``, and also when the SATCAT ``status`` says the
        satellite has decayed (from its decay date) or is nonoperational. SATCAT
        describes the status at the time of the download, so a nonoperational code only
        applies to days from that download on: earlier days rely on ``operations_end``.
        """
        day = _utc_date(day)
        if not self.active_on(day):
            return False
        if status is None or status.operational:
            return True
        if status.decay_date is not None and day >= status.decay_date:
            return False
        if status.ops_status_code in NON_OPERATIONAL_CODES:
            return status.fetched_at is not None and day < _utc_date(status.fetched_at)
        return True


# NORAD catalogue numbers, checked in December 2026 against the public
# Space-Track catalogue (as mirrored by CelesTrak) and the mission status pages of
# ESA and the Copernicus Data Space Ecosystem. See docs/satellites.md.
SATELLITES: tuple[Satellite, ...] = (
    Satellite(
        "SENTINEL-1A",
        39634,
        "sentinel-1",
        "s1-iw",
        operations_end=date(2026, 6, 30),
        note="End of operations on 2026-06-30; kept for historical queries only.",
    ),
    Satellite("SENTINEL-1C", 62261, "sentinel-1", "s1-iw"),
    Satellite("SENTINEL-1D", 66315, "sentinel-1", "s1-iw"),
    Satellite(
        "SENTINEL-2A",
        40697,
        "sentinel-2",
        "s2-msi",
        operations_end=date(2026, 12, 31),
        note="Extended campaign, planned until 2026-12-31.",
    ),
    Satellite("SENTINEL-2B", 42063, "sentinel-2", "s2-msi"),
    Satellite("SENTINEL-2C", 60989, "sentinel-2", "s2-msi"),
    Satellite("LANDSAT-8", 39084, "landsat", "landsat-oli"),
    Satellite("LANDSAT-9", 49260, "landsat", "landsat-oli"),
    Satellite(
        "NISAR",
        65053,
        "nisar",
        "nisar-lsar",
        note="NASA-ISRO L-band radar; NASA L-band data public since July 2026.",
    ),
    Satellite("NOAA-20", 43013, "viirs", "viirs"),
    Satellite("NOAA-21", 54234, "viirs", "viirs"),
)

#: Families and the names they accept (after normalisation: upper case, dashes).
FAMILIES: dict[str, str] = {
    "SENTINEL-1": "sentinel-1",
    "S1": "sentinel-1",
    "SENTINEL-2": "sentinel-2",
    "S2": "sentinel-2",
    "LANDSAT": "landsat",
    "NISAR": "nisar",
    "VIIRS": "viirs",
}


def short_name(satellite: Satellite) -> str:
    """``S2B`` for Sentinel-2B, ``L9`` for Landsat 9, ``N21`` for NOAA-21."""
    return satellite.name.replace("SENTINEL-", "S").replace("LANDSAT-", "L").replace("NOAA-", "N")


class UnknownSatelliteError(ValueError):
    """Raised when a satellite name, family or NORAD id is not supported."""


def _utc_date(day: date | datetime) -> date:
    if isinstance(day, datetime):
        if day.tzinfo is None:
            raise ValueError("datetime must be timezone-aware")
        return day.astimezone(UTC).date()
    return day


def _normalise(text: str) -> str:
    return text.strip().upper().replace("_", "-").replace(" ", "-")


def resolve_satellites(
    names: list[str] | tuple[str, ...] | str,
    on: date | datetime | None = None,
    *,
    status_source: StatusSource | None = None,
) -> list[Satellite]:
    """Turn user input into satellites, without duplicates, in catalogue order.

    Accepted forms, case-insensitive: a satellite name (``"Sentinel-2B"``,
    ``"S2B"``, ``"Landsat 9"``, ``"L9"``), a family (``"sentinel-1"``, ``"S1"``,
    ``"landsat"``, which expands to the members
    active on ``on``, today in UTC by default) or a NORAD catalogue number
    (``"42063"``). Names and NORAD ids select a satellite whatever its status.

    ``status_source`` gives the SATCAT status of the family members (see
    :func:`marsad.orbits.satcat.load_status`). It is called once, and only when a family
    is requested; members it returns no status for are judged on the hard-coded
    ``operations_end`` alone. Without it, only ``operations_end`` is used.
    """
    day = _utc_date(on) if on is not None else datetime.now(UTC).date()
    if isinstance(names, str):
        names = [names]
    if not names:
        raise UnknownSatelliteError("at least one satellite is required")

    by_name = {_normalise(s.name): s for s in SATELLITES}
    by_short = {short_name(s): s for s in SATELLITES}
    by_id = {str(s.norad_id): s for s in SATELLITES}
    families = FAMILIES

    status: Mapping[int, SatcatRecord] | None = None

    def family_members(family: str) -> list[Satellite]:
        nonlocal status
        if status is None:
            status = dict(status_source(s.norad_id for s in SATELLITES)) if status_source else {}
        return [
            s
            for s in SATELLITES
            if s.family == family and s.in_operation(day, status.get(s.norad_id))
        ]

    selected: set[Satellite] = set()
    for raw in names:
        key = _normalise(str(raw))
        if key in families:
            selected.update(family_members(families[key]))
        elif key in by_name:
            selected.add(by_name[key])
        elif key in by_short:
            selected.add(by_short[key])
        elif key in by_id:
            selected.add(by_id[key])
        else:
            known = ", ".join(s.name for s in SATELLITES)
            raise UnknownSatelliteError(
                f"unknown satellite {raw!r}; use a family (sentinel-1, sentinel-2, "
                f"landsat, nisar, viirs), a NORAD id or one of: {known}"
            )
    return [s for s in SATELLITES if s in selected]
