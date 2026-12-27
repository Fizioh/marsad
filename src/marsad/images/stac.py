"""Search the public STAC catalogues for Sentinel and Landsat images.

Marsad predicts when a sensor *can* see a zone; the catalogue says which images were
actually acquired and published. Two public STAC APIs are searched, both without an
account:

- the Copernicus Data Space Ecosystem catalogue for Sentinel-1 and Sentinel-2;
- the USGS LandsatLook catalogue for Landsat 8 and 9 (Collection 2, level 2);
- NASA's CMR-STAC catalogue (Alaska Satellite Facility) for NISAR L-band radar (level 1
  RSLC, one item per frame acquired);
- NASA's CMR-STAC catalogue (LAADS) for VIIRS on NOAA-20 and NOAA-21 (day/night band level
  1B, one item per 6-minute granule).

Each search is a ``POST {root}/search`` with ``collections``, ``bbox``, ``datetime`` and
``limit``; the ``next`` link of each page is followed until the requested number of images
is reached, with a hard cap on the number of pages so a broad query cannot loop for long.

Only metadata is read: identifier, acquisition time, platform, orbit direction and
relative orbit (the WRS-2 path for Landsat), cloud cover, footprint and a link to the
item. No image is downloaded.

The Copernicus Data Space quotas allow a few concurrent connections per user. Marsad sends
catalogue requests one at a time per process, at least ``MIN_INTERVAL`` seconds apart, and
reports HTTP 429 (too many requests) as an error instead of retrying. See DATA_LICENSES.md.
"""

from __future__ import annotations

import re
import threading
import time
from collections.abc import Iterable, Sequence
from datetime import UTC, datetime
from typing import Any, Literal

import httpx
from pydantic import AwareDatetime, BaseModel, Field

from marsad.orbits.celestrak import USER_AGENT

CDSE_STAC_URL = "https://stac.dataspace.copernicus.eu/v1"
USGS_STAC_URL = "https://landsatlook.usgs.gov/stac-server"
ASF_STAC_URL = "https://cmr.earthdata.nasa.gov/stac/ASF"
LAADS_STAC_URL = "https://cmr.earthdata.nasa.gov/stac/LAADS"

#: Marsad names of the collections searched, and their identifiers in the catalogue.
COLLECTIONS: dict[str, str] = {
    "sentinel-1": "sentinel-1-grd",
    "sentinel-2": "sentinel-2-l2a",
    "sentinel-2-l1c": "sentinel-2-l1c",
    "landsat": "landsat-c2l2-sr",
    "nisar": "NISAR_L1_RSLC_PROVISIONAL_V1_1",
    "viirs": "VJ102DNB_2.1",
}

#: Marsad names that stand for more than one catalogue collection.
COLLECTION_GROUPS: dict[str, tuple[str, ...]] = {"viirs": ("VJ102DNB_2.1", "VJ202DNB_2.1")}

#: Catalogue of each collection: ``cdse`` (Copernicus Data Space) or ``usgs`` (LandsatLook).
CATALOGUE_OF: dict[str, str] = {
    "sentinel-1-grd": "cdse",
    "sentinel-2-l2a": "cdse",
    "sentinel-2-l1c": "cdse",
    "landsat-c2l2-sr": "usgs",
    "NISAR_L1_RSLC_PROVISIONAL_V1_1": "asf",
    "VJ102DNB_2.1": "laads",
    "VJ202DNB_2.1": "laads",
}
CATALOGUE_NAMES = {
    "cdse": "Copernicus Data Space",
    "usgs": "USGS LandsatLook",
    "asf": "NASA CMR (ASF)",
    "laads": "NASA CMR (LAADS)",
}

#: Satellite of the collections whose items carry no ``platform``.
COLLECTION_SATELLITES = {
    "NISAR_L1_RSLC_PROVISIONAL_V1_1": "NISAR",
    "VJ102DNB_2.1": "NOAA-20",
    "VJ202DNB_2.1": "NOAA-21",
}

#: NISAR product names: ``NISAR_L1_PR_RSLC_<cycle>_<relative orbit>_<A|D>_<frame>_...``
#: (JPL D-102255C, NISAR L-SAR file naming convention).
_NISAR_NAME = re.compile(r"^NISAR_[LS]\d_[A-Z]{2}_[A-Z0-9]+_\d{3}_(\d{3})_([AD])_\d{3}_")

#: Last WRS-2 row of the descending (daytime) half of a Landsat orbit; rows 123 to 248 are
#: on the ascending (night-time) half.
LAST_DESCENDING_WRS_ROW = 122

#: Images per page requested from the catalogue, and pages followed at most.
PAGE_SIZE = 100
MAX_PAGES = 10
MIN_INTERVAL = 0.2
"""Seconds between two catalogue requests from this process."""

_request_lock = threading.Lock()
_last_request = float("-inf")


def _paced_request(http: httpx.Client, method: str, url: str, payload: Any) -> httpx.Response:
    """Send one catalogue request, one at a time and at most one per ``MIN_INTERVAL``."""
    global _last_request
    with _request_lock:
        wait = _last_request + MIN_INTERVAL - time.monotonic()
        if wait > 0:
            time.sleep(wait)
        try:
            return http.request(method, url, json=payload)
        finally:
            _last_request = time.monotonic()


TIMEOUT = httpx.Timeout(30.0)


class CatalogueError(RuntimeError):
    """The catalogue could not be queried or answered something unexpected."""


class Image(BaseModel):
    """One image (STAC item) of the catalogue."""

    id: str
    collection: str = Field(description="catalogue collection, e.g. sentinel-2-l2a")
    satellite: str | None = Field(
        description="e.g. SENTINEL-2B or LANDSAT-9, from the item's platform"
    )
    acquired: AwareDatetime = Field(description="acquisition time (UTC)")
    start: AwareDatetime | None = None
    end: AwareDatetime | None = None
    orbit_direction: Literal["ascending", "descending"] | None = None
    relative_orbit: int | None = Field(
        default=None, description="relative orbit; the WRS-2 path for Landsat"
    )
    cloud_cover: float | None = Field(default=None, description="percent, optical only")
    footprint: dict[str, Any] | None = Field(default=None, description="GeoJSON geometry")
    url: str | None = Field(default=None, description="link to the item in the catalogue")


def _time(value: Any) -> datetime | None:
    if not value:
        return None
    parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=UTC)


def _satellite(platform: Any) -> str | None:
    """``SENTINEL-2B`` for ``sentinel-2b``, ``LANDSAT-9`` for ``LANDSAT_9``; None if missing."""
    return str(platform).upper().replace("_", "-") if platform else None


def _int(value: Any) -> int | None:
    try:
        return int(value) if value is not None else None
    except (TypeError, ValueError):
        return None


def _direction(props: dict[str, Any], name: str = "") -> Literal["ascending", "descending"] | None:
    """Orbit direction from ``sat:orbit_state``, the NISAR name or the Landsat WRS-2 row."""
    state = props.get("sat:orbit_state")
    if state in ("ascending", "descending"):
        return state
    nisar = _NISAR_NAME.match(name)
    if nisar:
        return "ascending" if nisar.group(2) == "A" else "descending"
    row = _int(props.get("landsat:wrs_row"))
    if row is None:
        return None
    return "descending" if row <= LAST_DESCENDING_WRS_ROW else "ascending"


def parse_item(item: dict[str, Any]) -> Image:
    """An :class:`Image` from a STAC item (GeoJSON Feature)."""
    props = item.get("properties") or {}
    acquired = _time(props.get("datetime")) or _time(props.get("start_datetime"))
    if acquired is None:
        raise CatalogueError(f"item {item.get('id')!r} has no acquisition time")
    self_link = next(
        (link.get("href") for link in item.get("links", []) if link.get("rel") == "self"),
        None,
    )
    relative_orbit = _int(props.get("sat:relative_orbit"))
    if relative_orbit is None:
        relative_orbit = _int(props.get("landsat:wrs_path"))
    name = str(item.get("id", ""))
    nisar = _NISAR_NAME.match(name)
    if relative_orbit is None and nisar:
        relative_orbit = int(nisar.group(1))
    collection = str(item.get("collection", ""))
    cloud = props.get("eo:cloud_cover")
    return Image(
        id=str(item.get("id")),
        collection=collection,
        satellite=_satellite(props.get("platform")) or COLLECTION_SATELLITES.get(collection),
        acquired=acquired,
        start=_time(props.get("start_datetime")),
        end=_time(props.get("end_datetime")),
        orbit_direction=_direction(props, name),
        relative_orbit=relative_orbit,
        cloud_cover=float(cloud) if cloud is not None else None,
        footprint=item.get("geometry"),
        url=self_link,
    )


def _iso(value: datetime) -> str:
    if value.tzinfo is None:
        raise ValueError("start and end must be timezone-aware")
    return value.astimezone(UTC).isoformat().replace("+00:00", "Z")


def _collections(names: Iterable[str]) -> list[str]:
    ids: list[str] = []
    catalogue_ids = {value.lower(): value for value in CATALOGUE_OF}
    for name in names:
        key = name.strip().lower()
        if key in COLLECTION_GROUPS:
            ids.extend(COLLECTION_GROUPS[key])
        elif key in COLLECTIONS:
            ids.append(COLLECTIONS[key])
        elif key in catalogue_ids:
            ids.append(catalogue_ids[key])
        else:
            known = ", ".join(sorted(COLLECTIONS))
            raise ValueError(f"unknown collection {name!r}; known: {known}")
    return list(dict.fromkeys(ids))


def _search_catalogue(
    http: httpx.Client, root: str, name: str, body: dict[str, Any], limit: int
) -> list[Image]:
    """Images of one catalogue, following ``next`` links up to ``limit`` or ``MAX_PAGES``."""
    images: list[Image] = []
    url: str | None = f"{root.rstrip('/')}/search"
    method = "POST"
    payload: dict[str, Any] | None = body
    for _ in range(MAX_PAGES):
        if url is None or len(images) >= limit:
            break
        try:
            response = _paced_request(http, method, url, payload)
            if response.status_code == 429:
                raise CatalogueError(
                    f"the {name} catalogue refused the request: too many "
                    "requests (HTTP 429). Wait a minute before searching again."
                )
            response.raise_for_status()
            page = response.json()
        except (httpx.HTTPError, ValueError) as exc:
            raise CatalogueError(f"STAC search failed ({name}): {exc}") from exc
        images += [parse_item(item) for item in page.get("features", [])]
        url, method, payload = None, "GET", None
        for link in page.get("links", []):
            if link.get("rel") == "next":
                url = link.get("href")
                method = str(link.get("method", "GET")).upper()
                if method == "POST":
                    payload = (
                        {**body, **link.get("body", {})}
                        if link.get("merge")
                        else (link.get("body") or body)
                    )
                break
    return images


def search_images(
    bbox: Sequence[float],
    start: datetime,
    end: datetime,
    collections: Iterable[str] = ("sentinel-1", "sentinel-2"),
    *,
    limit: int = 200,
    max_cloud_cover: float | None = None,
    root: str = CDSE_STAC_URL,
    usgs_root: str = USGS_STAC_URL,
    asf_root: str = ASF_STAC_URL,
    laads_root: str = LAADS_STAC_URL,
    client: httpx.Client | None = None,
) -> list[Image]:
    """Images of ``collections`` intersecting ``bbox`` acquired between ``start`` and ``end``.

    Args:
        bbox: ``(west, south, east, north)`` in degrees, WGS84.
        start, end: timezone-aware bounds of the acquisition time.
        collections: Marsad names (``sentinel-1``, ``sentinel-2``, ``landsat``,
            ``nisar``, ``viirs``) or catalogue ids.
        limit: most images returned, at most ``PAGE_SIZE * MAX_PAGES``; the newest are kept.
        max_cloud_cover: keep optical images with at most this cloud cover (percent);
            images without cloud cover (radar) are kept.
        root: STAC API root of the Copernicus Data Space catalogue (Sentinel).
        usgs_root: STAC API root of the USGS LandsatLook catalogue (Landsat).
        asf_root: STAC API root of NASA CMR-STAC for the Alaska Satellite Facility (NISAR).
        laads_root: STAC API root of NASA CMR-STAC for LAADS (VIIRS).
        client: HTTP client (tests pass one with a mock transport).

    Returns the images sorted by acquisition time. Each catalogue is searched for up to
    ``limit`` images, one after the other.

    Raises:
        ValueError: invalid bbox, dates, limit or collection.
        CatalogueError: a catalogue cannot be reached or answers an error.
    """
    west, south, east, north = (float(v) for v in bbox)
    if not (-180 <= west < east <= 180 and -90 <= south < north <= 90):
        raise ValueError(f"invalid bbox {tuple(bbox)}")
    if end <= start:
        raise ValueError("end must be after start")
    if not 1 <= limit <= PAGE_SIZE * MAX_PAGES:
        raise ValueError(f"limit must be between 1 and {PAGE_SIZE * MAX_PAGES}")
    roots = {"cdse": root, "usgs": usgs_root, "asf": asf_root, "laads": laads_root}
    by_catalogue: dict[str, list[str]] = {}
    for collection in _collections(collections):
        by_catalogue.setdefault(CATALOGUE_OF.get(collection, "cdse"), []).append(collection)

    own_client = client is None
    http = client or httpx.Client(headers={"User-Agent": USER_AGENT}, timeout=TIMEOUT)
    images: list[Image] = []
    try:
        for catalogue, ids in by_catalogue.items():
            body: dict[str, Any] = {
                "collections": ids,
                "bbox": [west, south, east, north],
                "datetime": f"{_iso(start)}/{_iso(end)}",
                "limit": min(PAGE_SIZE, limit),
                "sortby": [{"field": "properties.datetime", "direction": "desc"}],
            }
            images += _search_catalogue(
                http, roots[catalogue], CATALOGUE_NAMES[catalogue], body, limit
            )
    finally:
        if own_client:
            http.close()

    if max_cloud_cover is not None:
        images = [i for i in images if i.cloud_cover is None or i.cloud_cover <= max_cloud_cover]
    images.sort(key=lambda i: (i.acquired, i.id))
    return images[-limit:]
