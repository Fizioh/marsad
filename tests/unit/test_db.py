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
    path.write_text("# comment\n\nPOSTGRES_PORT=5433\nPOSTGRES_PASSWORD='s3cr=t'\nJUNK\n")
    assert db.read_env_file(path) == {"POSTGRES_PORT": "5433", "POSTGRES_PASSWORD": "s3cr=t"}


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
