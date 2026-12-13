"""Satellites supported by Marsad and how user input maps to them."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Satellite:
    """A satellite Marsad can predict passes for.

    ``sensor`` is the key of the swath model in :mod:`marsad.orbits.swath`.
    """

    name: str
    norad_id: int
    family: str
    sensor: str
    active: bool = True
    note: str = ""


# NORAD catalogue numbers, checked in December 2026 against the public
# Space-Track catalogue (as mirrored by CelesTrak) and the mission status pages of
# ESA and the Copernicus Data Space Ecosystem. See docs/satellites.md.
SATELLITES: tuple[Satellite, ...] = (
    Satellite(
        "SENTINEL-1A",
        39634,
        "sentinel-1",
        "s1-iw",
        active=False,
        note="End of operations on 2026-06-30; kept for historical queries only.",
    ),
    Satellite("SENTINEL-1C", 62261, "sentinel-1", "s1-iw"),
    Satellite("SENTINEL-1D", 66315, "sentinel-1", "s1-iw"),
    Satellite(
        "SENTINEL-2A",
        40697,
        "sentinel-2",
        "s2-msi",
        note="Extended campaign, planned until 2026-12-31.",
    ),
    Satellite("SENTINEL-2B", 42063, "sentinel-2", "s2-msi"),
    Satellite("SENTINEL-2C", 60989, "sentinel-2", "s2-msi"),
)


class UnknownSatelliteError(ValueError):
    """Raised when a satellite name, family or NORAD id is not supported."""


def _normalise(text: str) -> str:
    return text.strip().upper().replace("_", "-").replace(" ", "-")


def resolve_satellites(names: list[str] | tuple[str, ...] | str) -> list[Satellite]:
    """Turn user input into satellites, without duplicates, in catalogue order.

    Accepted forms, case-insensitive: a satellite name (``"Sentinel-2B"``,
    ``"S2B"``), a family (``"sentinel-1"``, ``"S1"``, which expands to its
    *active* members) or a NORAD catalogue number (``"42063"``).
    """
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
            selected.update(s for s in SATELLITES if s.family == families[key] and s.active)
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
