"""The MCP server reads the database through a read-only account and bounded sessions.

The account (``MARSAD_READER_USER``) is created by db/create-reader.sh when the Compose
database starts. These tests open connections exactly as the lookups behind the MCP tools
do (``db.connect(read_only=True)``) and check that nothing can be written through them.
"""

import asyncio
import contextlib
import os
import uuid

import pytest
from mcp import Client

from marsad import db
from marsad.server import create_server

psycopg = pytest.importorskip("psycopg")
errors = pytest.importorskip("psycopg.errors")

pytestmark = pytest.mark.integration

#: Errors PostgreSQL raises for a write through the reader: read-only transaction, or
#: missing privilege when the session setting has been turned off.
REFUSED = (errors.ReadOnlySqlTransaction, errors.InsufficientPrivilege)


@pytest.fixture
def reader(db_conn):
    """A connection opened like the MCP server opens one (``db_conn`` checks the database)."""
    try:
        connection = db.connect(autocommit=True, connect_timeout=3, read_only=True)
    except psycopg.OperationalError as exc:
        message = f"cannot connect as the read-only account ({exc}); see db/create-reader.sh"
        if os.getenv("MARSAD_REQUIRE_DB") == "1":
            pytest.fail(message)
        pytest.skip(message)
    with connection:
        yield connection


@pytest.fixture
def probe_table(db_conn):
    """A committed table in schema marsad, created by the owner and dropped afterwards.

    Committed (unlike the other fixtures) because the reader is a separate session.
    """
    name = f"marsad.read_only_probe_{uuid.uuid4().hex[:8]}"
    db_conn.execute(f"CREATE TABLE {name} (id integer)")
    db_conn.execute(f"INSERT INTO {name} VALUES (1)")
    try:
        yield name
    finally:
        db_conn.execute(f"DROP TABLE IF EXISTS {name}")


def test_reader_is_not_the_owner(reader, db_conn):
    user = reader.execute("SELECT current_user").fetchone()[0]
    assert user == db.settings()["MARSAD_READER_USER"]
    assert user != db_conn.execute("SELECT current_user").fetchone()[0]
    superuser, createdb, createrole = reader.execute(
        "SELECT rolsuper, rolcreatedb, rolcreaterole FROM pg_roles WHERE rolname = current_user"
    ).fetchone()
    assert not (superuser or createdb or createrole)


def test_reader_session_is_read_only_and_bounded(reader):
    assert reader.execute("SHOW default_transaction_read_only").fetchone()[0] == "on"
    timeout_ms = reader.execute(
        "SELECT setting::int FROM pg_settings WHERE name = 'statement_timeout'"
    ).fetchone()[0]
    assert timeout_ms == db.statement_timeout_ms(db.settings())


def test_reader_can_read_tables_created_later_by_the_owner(reader, probe_table):
    # Default privileges grant SELECT on tables the loaders create after the role.
    assert reader.execute(f"SELECT id FROM {probe_table}").fetchone() == (1,)


@pytest.mark.parametrize(
    "statement",
    [
        "INSERT INTO {table} VALUES (2)",
        "UPDATE {table} SET id = 3",
        "DELETE FROM {table}",
        "TRUNCATE {table}",
        "DROP TABLE {table}",
        "CREATE TABLE marsad.read_only_intruder (id integer)",
        "CREATE TABLE public.read_only_intruder (id integer)",
        "CREATE TEMP TABLE read_only_intruder (id integer)",
        "CREATE SCHEMA read_only_intruder",
    ],
)
def test_reader_cannot_write(reader, probe_table, statement):
    with pytest.raises(REFUSED):
        reader.execute(statement.format(table=probe_table))


@pytest.mark.parametrize(
    "statement",
    [
        "INSERT INTO {table} VALUES (2)",
        "DELETE FROM {table}",
        "CREATE TABLE marsad.read_only_intruder (id integer)",
    ],
)
def test_reader_cannot_write_even_after_leaving_read_only_mode(reader, probe_table, statement):
    """The role's privileges hold on their own, should a session turn read-only off."""
    reader.execute("SET default_transaction_read_only = off")
    with pytest.raises(errors.InsufficientPrivilege):
        reader.execute(statement.format(table=probe_table))


def test_reader_statements_are_cancelled_after_the_timeout(monkeypatch, db_conn):
    monkeypatch.setenv("MARSAD_STATEMENT_TIMEOUT_MS", "200")
    with db.connect(autocommit=True, read_only=True) as connection:  # noqa: SIM117
        with pytest.raises(errors.QueryCanceled):
            connection.execute("SELECT pg_sleep(2)")


def test_connection_used_by_the_mcp_server_refuses_writes(reader, probe_table, monkeypatch):
    """Call a tool, keep the connection it opened, and try to write through it."""
    real_connect = db.connect
    opened = []

    def spy(**kwargs):
        connection = real_connect(**kwargs)
        opened.append((kwargs, connection))
        return contextlib.nullcontext(connection)  # left open for the checks below

    monkeypatch.setattr(db, "connect", spy)

    async def run():
        async with Client(create_server()) as client:
            return await client.call_tool("maritime_zone_at", {"longitude": 56, "latitude": 25})

    asyncio.run(run())
    assert opened, "the tool did not open a database connection"
    for kwargs, connection in opened:
        with connection:
            assert kwargs.get("read_only") is True
            for statement in (
                f"INSERT INTO {probe_table} VALUES (2)",
                "CREATE TABLE marsad.read_only_intruder (id integer)",
            ):
                with pytest.raises(REFUSED):
                    connection.execute(statement)
    assert reader.execute(f"SELECT count(*) FROM {probe_table}").fetchone() == (1,)
