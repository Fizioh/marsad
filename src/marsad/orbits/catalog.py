"""Satellites supported by Marsad and how user input maps to them."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, date, datetime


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
)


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
) -> list[Satellite]:
    """Turn user input into satellites, without duplicates, in catalogue order.

    Accepted forms, case-insensitive: a satellite name (``"Sentinel-2B"``,
    ``"S2B"``), a family (``"sentinel-1"``, ``"S1"``, which expands to the members
    active on ``on``, today in UTC by default) or a NORAD catalogue number
    (``"42063"``). Names and NORAD ids select a satellite whatever its status.
    """
    day = _utc_date(on) if on is not None else datetime.now(UTC).date()
    if isinstance(names, str):
        names = [names]
    if not names:
        raise UnknownSatelliteError("at least one satellite is required")

    by_name = {_normalise(s.name): s for s in SATELLITES}
    by_short = {s.name.replace("SENTINEL-", "S"): s for s in SATELLITES}
    by_id = {str(s.norad_id): s for s in SATELLITES}
    families = {
        "SENTINEL-1": "sentinel-1",
        "S1": "sentinel-1",
        "SENTINEL-2": "sentinel-2",
        "S2": "sentinel-2",
    }

    selected: set[Satellite] = set()
    for raw in names:
        key = _normalise(str(raw))
        if key in families:
            selected.update(s for s in SATELLITES if s.family == families[key] and s.active_on(day))
        elif key in by_name:
            selected.add(by_name[key])
        elif key in by_short:
            selected.add(by_short[key])
        elif key in by_id:
            selected.add(by_id[key])
        else:
            known = ", ".join(s.name for s in SATELLITES)
            raise UnknownSatelliteError(
                f"unknown satellite {raw!r}; use a family (sentinel-1, sentinel-2), "
                f"a NORAD id or one of: {known}"
            )
    return [s for s in SATELLITES if s in selected]
