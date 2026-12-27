"""Connection to the Marsad PostGIS database.

Settings come from the environment variables ``POSTGRES_HOST``, ``POSTGRES_PORT``,
``POSTGRES_DB``, ``POSTGRES_USER`` and ``POSTGRES_PASSWORD``. Any variable that is not set
is read from a ``.env`` file in the current directory or one of its parents (the same file
Docker Compose uses), then falls back to a default suited to the local Compose database.

There are two kinds of connections:

- the owner account (``POSTGRES_USER``), used by the loaders, which create and fill tables;
- the read-only account (``MARSAD_READER_USER`` / ``MARSAD_READER_PASSWORD``, created by
  ``db/reader.sql``), used by the lookups and so by the MCP server. Its sessions are
  read-only and every statement is cancelled after ``MARSAD_STATEMENT_TIMEOUT_MS``.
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
    "MARSAD_READER_USER": "marsad_reader",
    "MARSAD_READER_PASSWORD": "",
    "MARSAD_STATEMENT_TIMEOUT_MS": "5000",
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


def statement_timeout_ms(values: dict[str, str]) -> int:
    """The per-statement timeout of read-only sessions, in milliseconds (at least 1)."""
    raw = values["MARSAD_STATEMENT_TIMEOUT_MS"]
    try:
        timeout = int(raw)
    except ValueError:
        raise ValueError(f"MARSAD_STATEMENT_TIMEOUT_MS must be an integer, not {raw!r}") from None
    if timeout < 1:
        # 0 would disable the timeout in PostgreSQL.
        raise ValueError(f"MARSAD_STATEMENT_TIMEOUT_MS must be at least 1, not {timeout}")
    return timeout


def conninfo(env_file: Path | None = None, *, read_only: bool = False) -> str:
    """Build a libpq connection string from :func:`settings`.

    With ``read_only``, connect as the read-only account and ask the server to make every
    transaction read-only and to cancel statements that run longer than the timeout.
    """
    values = settings(env_file)
    if not read_only:
        return make_conninfo(
            host=values["POSTGRES_HOST"],
            port=values["POSTGRES_PORT"],
            dbname=values["POSTGRES_DB"],
            user=values["POSTGRES_USER"],
            password=values["POSTGRES_PASSWORD"],
        )
    options = (
        f"-c default_transaction_read_only=on -c statement_timeout={statement_timeout_ms(values)}"
    )
    return make_conninfo(
        host=values["POSTGRES_HOST"],
        port=values["POSTGRES_PORT"],
        dbname=values["POSTGRES_DB"],
        user=values["MARSAD_READER_USER"],
        password=values["MARSAD_READER_PASSWORD"],
        options=options,
        application_name="marsad-reader",
    )


def connect(
    *, autocommit: bool = False, connect_timeout: int = 5, read_only: bool = False
) -> psycopg.Connection:
    """Open a connection to the Marsad database.

    ``read_only=True`` uses the read-only account (see :func:`conninfo`); the lookups and
    the MCP server always do. The loaders use the owner account.
    """
    return psycopg.connect(
        conninfo(read_only=read_only), autocommit=autocommit, connect_timeout=connect_timeout
    )


def table_exists(conn: psycopg.Connection, table: str) -> bool:
    """Whether ``table`` (``schema.name``) exists; it may be empty."""
    row = conn.execute("SELECT to_regclass(%s) IS NOT NULL", (table,)).fetchone()
    return row is not None and bool(row[0])
