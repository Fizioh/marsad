"""Read ESA Sentinel acquisition plans (KML) into data takes.

The plans are KML files with one ``Placemark`` per planned data take: its times are in
``ExtendedData`` (``ObservationTimeStart`` / ``ObservationTimeStop``) or in a
``TimeSpan``, its footprint in one or more ``Polygon`` elements. The reader does not
depend on the namespace or on the exact field names, which differ between the
Sentinel-1 and Sentinel-2 plans and between plan versions.
"""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from shapely.geometry import MultiPolygon, Polygon
from shapely.ops import unary_union

_SATELLITE = re.compile(r"\bS(?:ENTINEL)?[-_ ]?([12])([A-D])\b", re.IGNORECASE)
_START_KEYS = ("observationtimestart", "starttime", "start", "begin")
_STOP_KEYS = ("observationtimestop", "stoptime", "stop", "end")
_ID_KEYS = ("datatakeid", "datatake", "id")
_MODE_KEYS = ("mode", "sensormode", "instrumentmode")
_SATELLITE_KEYS = ("satelliteid", "satellite", "spacecraft", "platform", "mission")


class PlanFormatError(ValueError):
    """A plan file cannot be read as an acquisition plan."""


@dataclass(frozen=True)
class DataTake:
    """One planned acquisition: a satellite records from ``start`` to ``stop``."""

    satellite: str  # e.g. SENTINEL-1C, same names as marsad.orbits.catalog
    datatake_id: str
    mode: str
    start: datetime
    stop: datetime
    footprint: Polygon | MultiPolygon
    source: str  # plan file name


def satellite_name(text: str) -> str | None:
    """``SENTINEL-1C`` for ``S1C``, ``Sentinel-1C``, ``S1C_MP_ACQ...``; None otherwise."""
    match = _SATELLITE.search(text.replace("_", " "))
    if match is None:
        return None
    return f"SENTINEL-{match.group(1)}{match.group(2).upper()}"


def parse_time(text: str) -> datetime:
    """An ISO 8601 time from a plan, as an aware UTC datetime."""
    value = text.strip().replace("Z", "+00:00")
    parsed = datetime.fromisoformat(value)
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=UTC)
    return parsed.astimezone(UTC)


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _children(element: ET.Element, name: str) -> list[ET.Element]:
    return [e for e in element.iter() if _local(e.tag) == name]


def _fields(placemark: ET.Element) -> dict[str, str]:
    """``ExtendedData`` values by lower-case name, plus the ``name`` and ``TimeSpan``."""
    fields: dict[str, str] = {}
    for data in _children(placemark, "Data"):
        value = next((e.text for e in data if _local(e.tag) == "value"), None)
        if data.get("name") and value:
            fields[data.get("name", "").strip().lower()] = value.strip()
    for data in _children(placemark, "SimpleData"):
        if data.get("name") and data.text:
            fields[data.get("name", "").strip().lower()] = data.text.strip()
    for child in placemark:
        if _local(child.tag) == "name" and child.text:
            fields.setdefault("name", child.text.strip())
    for span in _children(placemark, "TimeSpan"):
        for child in span:
            if child.text:
                fields.setdefault(f"timespan_{_local(child.tag).lower()}", child.text.strip())
    return fields


def _first(fields: dict[str, str], keys: tuple[str, ...]) -> str | None:
    for key in keys:
        if fields.get(key):
            return fields[key]
    return None


def _ring(text: str) -> list[tuple[float, float]]:
    points = []
    for item in text.split():
        parts = item.split(",")
        points.append((float(parts[0]), float(parts[1])))
    return points


def _footprint(placemark: ET.Element) -> Polygon | MultiPolygon | None:
    polygons = []
    for polygon in _children(placemark, "Polygon"):
        outer = [
            c
            for b in polygon
            if _local(b.tag) == "outerBoundaryIs"
            for c in _children(b, "coordinates")
        ]
        if outer and outer[0].text:
            ring = _ring(outer[0].text)
            if len(ring) >= 3:
                polygons.append(Polygon(ring).buffer(0))
    if not polygons:
        return None
    merged = unary_union(polygons)
    return merged if isinstance(merged, Polygon | MultiPolygon) else None


def read_plan(path: Path | str) -> list[DataTake]:
    """The data takes of one KML plan file that have times and a footprint."""
    path = Path(path)
    try:
        root = ET.parse(path).getroot()
    except ET.ParseError as exc:
        raise PlanFormatError(f"{path.name}: not a KML file ({exc})") from exc
    file_satellite = satellite_name(path.name)
    takes = []
    for number, placemark in enumerate(_children(root, "Placemark"), start=1):
        fields = _fields(placemark)
        start = _first(fields, _START_KEYS) or fields.get("timespan_begin")
        stop = _first(fields, _STOP_KEYS) or fields.get("timespan_end")
        footprint = _footprint(placemark)
        if not start or not stop or footprint is None or footprint.is_empty:
            continue
        satellite = (
            satellite_name(_first(fields, _SATELLITE_KEYS) or "")
            or file_satellite
            or satellite_name(fields.get("name", ""))
        )
        if satellite is None:
            raise PlanFormatError(f"{path.name}: placemark {number} names no satellite")
        takes.append(
            DataTake(
                satellite=satellite,
                datatake_id=_first(fields, _ID_KEYS) or fields.get("name") or str(number),
                mode=(_first(fields, _MODE_KEYS) or "").upper(),
                start=parse_time(start),
                stop=parse_time(stop),
                footprint=footprint,
                source=path.name,
            )
        )
    return takes
