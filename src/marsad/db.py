"""Connection to the Marsad PostGIS database.

Settings come from the environment variables ``POSTGRES_HOST``, ``POSTGRES_PORT``,
``POSTGRES_DB``, ``POSTGRES_USER`` and ``POSTGRES_PASSWORD``. Any variable that is not set
is read from a ``.env`` file in the current directory or one of its parents (the same file
Docker Compose uses), then falls back to a default suited to the local Compose database.
"""

from __future__ import annotations

import os
from pathlib import Path

import psycopg
from psycopg.conninfo import make_conninfo

DEFAULTS = {
    "POSTGRES_HOST": "localhost",
    "POSTGRES_PORT": "5432",
    "POSTGRES_DB": "marsad",
    "POSTGRES_USER": "marsad",
    "POSTGRES_PASSWORD": "",
}


def find_env_file(start: Path | None = None) -> Path | None:
    """Return the closest ``.env`` file in ``start`` (default: cwd) or its parents."""
    directory = (start or Path.cwd()).resolve()
    for candidate in (directory, *directory.parents):
        path = candidate / ".env"
        if path.is_file():
            return path
    return None


def read_env_file(path: Path | None) -> dict[str, str]:
    """Parse ``KEY=VALUE`` lines, ignoring blank lines, comments and surrounding quotes."""
    if path is None or not path.is_file():
        return {}
    pairs: dict[str, str] = {}
    for raw in path.read_text().splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        pairs[key.strip()] = value
    return pairs


def settings(env_file: Path | None = None) -> dict[str, str]:
    """Resolve the connection settings: environment, then ``.env``, then defaults."""
    file_values = read_env_file(env_file if env_file is not None else find_env_file())
    return {
        key: os.getenv(key) or file_values.get(key) or default for key, default in DEFAULTS.items()
    }


def conninfo(env_file: Path | None = None) -> str:
    """Build a libpq connection string from :func:`settings`."""
    values = settings(env_file)
    return make_conninfo(
        host=values["POSTGRES_HOST"],
        port=values["POSTGRES_PORT"],
        dbname=values["POSTGRES_DB"],
        user=values["POSTGRES_USER"],
        password=values["POSTGRES_PASSWORD"],
    )


def connect(*, autocommit: bool = False, connect_timeout: int = 5) -> psycopg.Connection:
    """Open a connection to the Marsad database."""
    return psycopg.connect(conninfo(), autocommit=autocommit, connect_timeout=connect_timeout)
