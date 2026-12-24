"""Download CelesTrak GP orbital elements (TLE format) with a local file cache.

CelesTrak refreshes GP data about every two hours and blocks clients that
download the same data more often. This module therefore:

- keeps one cache file per satellite under ``<data dir>/cache/celestrak/``,
  with the time of the download;
- downloads again only when the cached copy is older than ``max_age``, which
  cannot be set below two hours;
- makes a single request per call and never retries in a loop. On an HTTP error
  (403, 404, 5xx...) or a network error it falls back to a stale cached copy if
  there is one, and raises :class:`CelesTrakError` otherwise.
"""

from __future__ import annotations

import json
import logging
import os
import threading
from dataclasses import asdict, dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path

import httpx

from marsad import __version__

logger = logging.getLogger(__name__)

GP_URL = "https://celestrak.org/NORAD/elements/gp.php"
USER_AGENT = f"marsad/{__version__} (+https://github.com/Fizioh/marsad)"

MIN_MAX_AGE = timedelta(hours=2)
DEFAULT_MAX_AGE = timedelta(hours=6)
DEFAULT_TIMEOUT = 20.0

DATA_DIR_ENV = "MARSAD_DATA_DIR"
MAX_AGE_ENV = "MARSAD_TLE_MAX_AGE_HOURS"


class CelesTrakError(RuntimeError):
    """Raised when elements cannot be downloaded and no cached copy exists."""


@dataclass(frozen=True)
class TLE:
    """A two-line element set, with the time it was downloaded (if known)."""

    name: str
    norad_id: int
    line1: str
    line2: str
    fetched_at: datetime | None = None


def data_dir() -> Path:
    """Root directory for downloaded data.

    ``$MARSAD_DATA_DIR`` when set; otherwise ``./data`` when it exists (a clone of the
    repository); otherwise the user cache directory (``$XDG_CACHE_HOME/marsad``, by
    default ``~/.cache/marsad``), so that an installed ``marsad-mcp`` started from any
    directory, even a read-only one, has somewhere to keep its cache.
    """
    configured = os.environ.get(DATA_DIR_ENV)
    if configured:
        return Path(configured)
    local = Path("data")
    if local.is_dir():
        return local
    cache_home = os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache"
    return Path(cache_home) / "marsad"


def default_max_age() -> timedelta:
    """Cache lifetime: ``$MARSAD_TLE_MAX_AGE_HOURS`` or six hours."""
    raw = os.environ.get(MAX_AGE_ENV)
    if raw is None:
        return DEFAULT_MAX_AGE
    try:
        return timedelta(hours=float(raw))
    except ValueError as exc:
        raise ValueError(f"{MAX_AGE_ENV} must be a number of hours, got {raw!r}") from exc


def parse_tle(text: str, norad_id: int | None = None) -> TLE:
    """Parse the first element set of a 3-line (or 2-line) TLE text.

    Checks that both lines are present, have valid checksums and refer to the
    same satellite (and to ``norad_id`` when given).
    """
    lines = [line.rstrip() for line in text.strip().splitlines() if line.strip()]
    if len(lines) >= 3 and lines[1].startswith("1 ") and lines[2].startswith("2 "):
        name, line1, line2 = lines[0].strip(), lines[1], lines[2]
    elif len(lines) >= 2 and lines[0].startswith("1 ") and lines[1].startswith("2 "):
        line1, line2 = lines[0], lines[1]
        name = f"NORAD {line1[2:7].strip()}"
    else:
        raise CelesTrakError(f"response is not in TLE format: {text[:80]!r}")

    for line in (line1, line2):
        if len(line) != 69 or _checksum(line) != int(line[68]):
            raise CelesTrakError(f"invalid TLE line: {line!r}")
    catnr = int(line1[2:7])
    if int(line2[2:7]) != catnr:
        raise CelesTrakError("TLE lines refer to different satellites")
    if norad_id is not None and catnr != norad_id:
        raise CelesTrakError(f"expected NORAD {norad_id}, got {catnr}")
    return TLE(name=name, norad_id=catnr, line1=line1, line2=line2)


def _checksum(line: str) -> int:
    total = 0
    for char in line[:68]:
        if char.isdigit():
            total += int(char)
        elif char == "-":
            total += 1
    return total % 10


def cache_path(norad_id: int, root: Path | None = None) -> Path:
    return (root or data_dir()) / "cache" / "celestrak" / f"{norad_id}.json"


def _read_cache(path: Path) -> TLE | None:
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
        return TLE(
            name=raw["name"],
            norad_id=int(raw["norad_id"]),
            line1=raw["line1"],
            line2=raw["line2"],
            fetched_at=datetime.fromisoformat(raw["fetched_at"]),
        )
    except FileNotFoundError:
        return None
    except (OSError, ValueError, KeyError) as exc:
        logger.warning("ignoring unreadable TLE cache %s: %s", path, exc)
        return None


def _write_cache(path: Path, tle: TLE) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = asdict(tle)
    payload["fetched_at"] = tle.fetched_at.isoformat() if tle.fetched_at else None
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    tmp.replace(path)


_locks: dict[Path, threading.Lock] = {}
_locks_guard = threading.Lock()


def download_lock(path: Path) -> threading.Lock:
    """Lock held while the cache file ``path`` is read and, if needed, downloaded.

    The HTTP server answers requests in threads: without it, two requests that find the
    cache empty would both download the same satellite.
    """
    with _locks_guard:
        return _locks.setdefault(path.absolute(), threading.Lock())


def fetch_tle(
    norad_id: int,
    *,
    client: httpx.Client | None = None,
    max_age: timedelta | None = None,
    root: Path | None = None,
    now: datetime | None = None,
) -> TLE:
    """Return the current element set for ``norad_id``, from cache when fresh.

    ``client`` lets callers (and tests) supply their own :class:`httpx.Client`;
    its headers are used as they are, so set the User-Agent on it yourself.
    """
    max_age = default_max_age() if max_age is None else max_age
    if max_age < MIN_MAX_AGE:
        raise ValueError(
            f"max_age must be at least {MIN_MAX_AGE}: CelesTrak updates GP data every "
            "two hours and blocks clients that download more often"
        )
    now = now or datetime.now(UTC)
    path = cache_path(norad_id, root)
    with download_lock(path):
        return _cached_or_downloaded(norad_id, path, client, max_age, now)


def _cached_or_downloaded(
    norad_id: int, path: Path, client: httpx.Client | None, max_age: timedelta, now: datetime
) -> TLE:
    cached = _read_cache(path)
    if cached and cached.fetched_at and now - cached.fetched_at < max_age:
        return cached

    try:
        text = _download(norad_id, client)
        tle = parse_tle(text, norad_id)
    except (httpx.HTTPError, CelesTrakError) as exc:
        if cached:
            logger.warning(
                "CelesTrak download for NORAD %s failed (%s); using cached copy from %s",
                norad_id,
                exc,
                cached.fetched_at,
            )
            return cached
        raise CelesTrakError(f"cannot get elements for NORAD {norad_id}: {exc}") from exc

    tle = TLE(tle.name, tle.norad_id, tle.line1, tle.line2, fetched_at=now)
    _write_cache(path, tle)
    return tle


def _download(norad_id: int, client: httpx.Client | None) -> str:
    params = {"CATNR": str(norad_id), "FORMAT": "TLE"}
    if client is None:
        with httpx.Client(
            headers={"User-Agent": USER_AGENT}, timeout=DEFAULT_TIMEOUT
        ) as own_client:
            response = own_client.get(GP_URL, params=params)
    else:
        response = client.get(GP_URL, params=params)
    # One attempt only: 403 means we are blocked, 404 an unknown object, 5xx a
    # server problem. None of these gets better by retrying straight away.
    response.raise_for_status()
    text = response.text
    if "No GP data found" in text:
        raise CelesTrakError(f"CelesTrak has no GP data for NORAD {norad_id}")
    return text
