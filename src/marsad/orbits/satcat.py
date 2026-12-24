"""Operational status of satellites from the CelesTrak satellite catalogue (SATCAT).

A family such as ``sentinel-2`` should only expand to satellites that are still in
operation. The catalogue in :mod:`marsad.orbits.catalog` knows the planned end dates;
SATCAT tells when a satellite has been declared nonoperational or has decayed, without
a code change.

The downloads follow the same rules as :mod:`marsad.orbits.celestrak`:

- one cache file per satellite under ``<data dir>/cache/celestrak-satcat/``, with the
  time of the download;
- a new download only when the cached copy is older than ``max_age`` (24 hours by
  default, never below two hours): SATCAT changes rarely;
- a single request per satellite and never a retry loop. After the first HTTP or
  network error (403, 404, 5xx...) no other request is made in the same call; stale
  cached copies are used, and satellites with no status at all are left out of the
  result, so the caller falls back to the hard-coded catalogue.
"""

from __future__ import annotations

import json
import logging
import os
from collections.abc import Callable, Iterable, Mapping
from dataclasses import asdict, dataclass
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import httpx

from marsad.orbits.celestrak import (
    DEFAULT_TIMEOUT,
    USER_AGENT,
    CelesTrakError,
    data_dir,
    download_lock,
)

logger = logging.getLogger(__name__)

SATCAT_URL = "https://celestrak.org/satcat/records.php"

MIN_MAX_AGE = timedelta(hours=2)
DEFAULT_MAX_AGE = timedelta(hours=24)
MAX_AGE_ENV = "MARSAD_SATCAT_MAX_AGE_HOURS"

#: SATCAT operational status codes that take a satellite out of its family:
#: ``-`` nonoperational and ``D`` decayed/deorbited (https://celestrak.org/satcat/status.php).
#: The active codes (``+``, ``P``, ``B``, ``S``, ``X``) and ``?`` (unknown) keep it in.
NON_OPERATIONAL_CODES = frozenset({"-", "D"})


@dataclass(frozen=True)
class SatcatRecord:
    """The SATCAT fields Marsad uses, with the time of the download."""

    norad_id: int
    name: str
    ops_status_code: str
    decay_date: date | None = None
    fetched_at: datetime | None = None

    @property
    def operational(self) -> bool:
        """False when SATCAT marks the satellite nonoperational or decayed."""
        return self.ops_status_code not in NON_OPERATIONAL_CODES and self.decay_date is None


#: Returns the SATCAT records it could get for the given NORAD ids. Ids missing from
#: the result have no known status (the hard-coded catalogue is used for them).
StatusSource = Callable[[Iterable[int]], Mapping[int, SatcatRecord]]


def default_max_age() -> timedelta:
    """Cache lifetime: ``$MARSAD_SATCAT_MAX_AGE_HOURS`` or 24 hours."""
    raw = os.environ.get(MAX_AGE_ENV)
    if raw is None:
        return DEFAULT_MAX_AGE
    try:
        return timedelta(hours=float(raw))
    except ValueError as exc:
        raise ValueError(f"{MAX_AGE_ENV} must be a number of hours, got {raw!r}") from exc


def cache_path(norad_id: int, root: Path | None = None) -> Path:
    return (root or data_dir()) / "cache" / "celestrak-satcat" / f"{norad_id}.json"


def parse_records(text: str, norad_id: int) -> SatcatRecord:
    """Read the record of ``norad_id`` from a SATCAT JSON response."""
    try:
        rows = json.loads(text)
    except ValueError as exc:
        raise CelesTrakError(f"SATCAT response is not JSON: {text[:80]!r}") from exc
    if isinstance(rows, dict):
        rows = [rows]
    if not isinstance(rows, list):
        raise CelesTrakError(f"unexpected SATCAT response: {text[:80]!r}")
    for row in rows:
        if not isinstance(row, dict) or str(row.get("NORAD_CAT_ID", "")).strip() != str(norad_id):
            continue
        try:
            return SatcatRecord(
                norad_id=norad_id,
                name=str(row.get("OBJECT_NAME") or "").strip(),
                ops_status_code=str(row.get("OPS_STATUS_CODE") or "?").strip() or "?",
                decay_date=_parse_date(row.get("DECAY_DATE")),
            )
        except ValueError as exc:
            raise CelesTrakError(f"invalid SATCAT record for NORAD {norad_id}: {exc}") from exc
    raise CelesTrakError(f"SATCAT has no record for NORAD {norad_id}")


def _parse_date(value: object) -> date | None:
    if value is None or not str(value).strip():
        return None
    return date.fromisoformat(str(value).strip()[:10])


def _read_cache(path: Path) -> SatcatRecord | None:
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
        return SatcatRecord(
            norad_id=int(raw["norad_id"]),
            name=raw["name"],
            ops_status_code=raw["ops_status_code"],
            decay_date=_parse_date(raw.get("decay_date")),
            fetched_at=datetime.fromisoformat(raw["fetched_at"]),
        )
    except FileNotFoundError:
        return None
    except (OSError, ValueError, KeyError, TypeError) as exc:
        logger.warning("ignoring unreadable SATCAT cache %s: %s", path, exc)
        return None


def write_cache(path: Path, record: SatcatRecord) -> None:
    """Store ``record`` at ``path`` (also used by tests to pre-fill the cache)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = asdict(record)
    payload["decay_date"] = record.decay_date.isoformat() if record.decay_date else None
    payload["fetched_at"] = record.fetched_at.isoformat() if record.fetched_at else None
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    tmp.replace(path)


def load_status(
    norad_ids: Iterable[int],
    *,
    client: httpx.Client | None = None,
    max_age: timedelta | None = None,
    root: Path | None = None,
    now: datetime | None = None,
) -> dict[int, SatcatRecord]:
    """SATCAT records for ``norad_ids``, from cache when fresh.

    Never raises for download problems: satellites whose status cannot be obtained
    (no download and no cached copy) are missing from the result, with a warning.
    ``client`` lets callers (and tests) supply their own :class:`httpx.Client`; its
    headers are used as they are, so set the User-Agent on it yourself.
    """
    max_age = default_max_age() if max_age is None else max_age
    if max_age < MIN_MAX_AGE:
        raise ValueError(f"max_age must be at least {MIN_MAX_AGE}")
    now = now or datetime.now(UTC)

    records: dict[int, SatcatRecord] = {}
    failure: Exception | None = None
    for norad_id in dict.fromkeys(norad_ids):
        path = cache_path(norad_id, root)
        with download_lock(path):
            cached = _read_cache(path)
            if cached and cached.fetched_at and now - cached.fetched_at < max_age:
                records[norad_id] = cached
                continue
            if failure is None:
                try:
                    record = parse_records(_download(norad_id, client), norad_id)
                except (httpx.HTTPError, CelesTrakError) as exc:
                    # Stop downloading for this call: CelesTrak asks clients to stop on
                    # errors instead of trying again (and blocks those that do not).
                    failure = exc
                else:
                    record = SatcatRecord(
                        record.norad_id,
                        record.name,
                        record.ops_status_code,
                        record.decay_date,
                        fetched_at=now,
                    )
                    write_cache(path, record)
                    records[norad_id] = record
                    continue
            if cached:
                logger.warning(
                    "SATCAT download for NORAD %s failed or skipped (%s); "
                    "using cached status from %s",
                    norad_id,
                    failure,
                    cached.fetched_at,
                )
                records[norad_id] = cached
            else:
                logger.warning(
                    "no SATCAT status for NORAD %s (%s); using the built-in catalogue",
                    norad_id,
                    failure,
                )
    return records


def _download(norad_id: int, client: httpx.Client | None) -> str:
    params = {"CATNR": str(norad_id), "FORMAT": "JSON"}
    if client is None:
        with _new_client() as own_client:
            response = own_client.get(SATCAT_URL, params=params)
    else:
        response = client.get(SATCAT_URL, params=params)
    # One attempt only, as for GP data: see marsad.orbits.celestrak.
    response.raise_for_status()
    return response.text


def _new_client() -> httpx.Client:
    return httpx.Client(headers={"User-Agent": USER_AGENT}, timeout=DEFAULT_TIMEOUT)
