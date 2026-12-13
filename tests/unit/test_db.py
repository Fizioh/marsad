from pathlib import Path

import pytest

from marsad import db

KEYS = list(db.DEFAULTS)


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch):
    for key in KEYS:
        monkeypatch.delenv(key, raising=False)


def test_read_env_file_parses_pairs_and_skips_comments(tmp_path: Path) -> None:
    path = tmp_path / ".env"
    path.write_text("# comment\n\nPOSTGRES_PORT=5433\nPOSTGRES_DB='mar=sad'\nJUNK\n")
    assert db.read_env_file(path) == {"POSTGRES_PORT": "5433", "POSTGRES_DB": "mar=sad"}


def test_read_env_file_missing_returns_empty(tmp_path: Path) -> None:
    assert db.read_env_file(tmp_path / ".env") == {}
    assert db.read_env_file(None) == {}


def test_settings_prefers_environment_then_file_then_defaults(monkeypatch, tmp_path) -> None:
    path = tmp_path / ".env"
    path.write_text("POSTGRES_PORT=5433\nPOSTGRES_USER=from_file\n")
    monkeypatch.setenv("POSTGRES_USER", "from_env")
    values = db.settings(path)
    assert values["POSTGRES_USER"] == "from_env"
    assert values["POSTGRES_PORT"] == "5433"
    assert values["POSTGRES_HOST"] == "localhost"


def test_find_env_file_walks_up(tmp_path: Path) -> None:
    (tmp_path / ".env").write_text("X=1\n")
    nested = tmp_path / "a" / "b"
    nested.mkdir(parents=True)
    assert db.find_env_file(nested) == tmp_path / ".env"


def test_conninfo_quotes_values(tmp_path: Path) -> None:
    path = tmp_path / ".env"
    path.write_text("POSTGRES_PASSWORD=with space\n")
    info = db.conninfo(path)
    assert "password='with space'" in info
    assert "dbname=marsad" in info


def test_owner_conninfo_has_no_session_options(tmp_path: Path) -> None:
    path = tmp_path / ".env"
    path.write_text("POSTGRES_USER=owner\nPOSTGRES_PASSWORD=pw\n")
    info = db.conninfo(path)
    assert "user=owner" in info
    assert "options" not in info


def test_read_only_conninfo_uses_the_reader_and_bounds_the_session(tmp_path: Path) -> None:
    path = tmp_path / ".env"
    path.write_text(
        "POSTGRES_USER=owner\nPOSTGRES_PASSWORD=owner-pw\n"
        "MARSAD_READER_USER=reader\nMARSAD_READER_PASSWORD=reader-pw\n"
    )
    info = db.conninfo(path, read_only=True)
    assert "user=reader" in info
    assert "password=reader-pw" in info
    assert "owner" not in info
    assert "default_transaction_read_only=on" in info
    assert "statement_timeout=5000" in info


def test_reader_defaults_to_marsad_reader(tmp_path: Path) -> None:
    info = db.conninfo(tmp_path / "missing.env", read_only=True)
    assert "user=marsad_reader" in info


def test_statement_timeout_is_configurable(monkeypatch, tmp_path: Path) -> None:
    monkeypatch.setenv("MARSAD_STATEMENT_TIMEOUT_MS", "1500")
    assert "statement_timeout=1500" in db.conninfo(tmp_path / "missing.env", read_only=True)


@pytest.mark.parametrize("value", ["0", "-5", "five"])
def test_statement_timeout_must_be_a_positive_integer(monkeypatch, value) -> None:
    monkeypatch.setenv("MARSAD_STATEMENT_TIMEOUT_MS", value)
    with pytest.raises(ValueError, match="MARSAD_STATEMENT_TIMEOUT_MS"):
        db.statement_timeout_ms(db.settings(Path("/nonexistent/.env")))
