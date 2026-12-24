import json
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from pathlib import Path

import httpx
import pytest

from marsad import __version__
from marsad.orbits import celestrak
from marsad.orbits.celestrak import CelesTrakError, fetch_tle, parse_tle

from .conftest import FIXTURES

NOW = datetime(2026, 12, 13, 12, 0, tzinfo=UTC)


def tle_text(norad_id: int = 42063) -> str:
    lines = (FIXTURES / "satellite_tle.txt").read_text().splitlines()
    for i, line in enumerate(lines):
        if line.startswith(f"1 {norad_id}"):
            return "\n".join(lines[i - 1 : i + 2]) + "\n"
    raise AssertionError(norad_id)


class Recorder:
    """httpx MockTransport handler that records requests."""

    def __init__(self, status: int = 200, body: str | None = None):
        self.status = status
        self.body = tle_text() if body is None else body
        self.requests: list[httpx.Request] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        return httpx.Response(self.status, text=self.body)

    def client(self) -> httpx.Client:
        return httpx.Client(
            transport=httpx.MockTransport(self),
            headers={"User-Agent": celestrak.USER_AGENT},
        )


def test_parse_tle_three_lines():
    tle = parse_tle(tle_text())
    assert tle.name == "SENTINEL-2B"
    assert tle.norad_id == 42063


def test_parse_tle_rejects_bad_checksum():
    text = tle_text()
    broken = text.replace("0  9991", "0  9990")
    with pytest.raises(CelesTrakError, match="invalid TLE line"):
        parse_tle(broken)


def test_parse_tle_rejects_wrong_satellite():
    with pytest.raises(CelesTrakError, match="expected NORAD 1"):
        parse_tle(tle_text(), norad_id=1)


def test_parse_tle_rejects_html():
    with pytest.raises(CelesTrakError, match="not in TLE format"):
        parse_tle("<html>Forbidden</html>")


def test_fetch_downloads_and_writes_cache(tmp_path):
    recorder = Recorder()
    tle = fetch_tle(42063, client=recorder.client(), root=tmp_path, now=NOW)
    assert tle.norad_id == 42063
    assert tle.fetched_at == NOW
    (request,) = recorder.requests
    assert request.url.host == "celestrak.org"
    assert request.url.params["CATNR"] == "42063"
    assert request.url.params["FORMAT"] == "TLE"
    cached = json.loads((tmp_path / "cache" / "celestrak" / "42063.json").read_text())
    assert cached["fetched_at"] == NOW.isoformat()
    assert cached["line1"] == tle.line1


def test_user_agent_is_generic():
    assert celestrak.USER_AGENT.startswith(f"marsad/{__version__}")
    assert "@" not in celestrak.USER_AGENT


def test_default_client_sends_user_agent(tmp_path, monkeypatch):
    recorder = Recorder()
    real_client = httpx.Client

    def fake_client(**kwargs):
        return real_client(transport=httpx.MockTransport(recorder), **kwargs)

    monkeypatch.setattr(celestrak.httpx, "Client", fake_client)
    fetch_tle(42063, root=tmp_path, now=NOW)
    assert recorder.requests[0].headers["User-Agent"] == celestrak.USER_AGENT


def test_fresh_cache_is_used_without_request(tmp_path):
    fetch_tle(42063, client=Recorder().client(), root=tmp_path, now=NOW)
    recorder = Recorder()
    tle = fetch_tle(
        42063, client=recorder.client(), root=tmp_path, now=NOW + timedelta(hours=1, minutes=59)
    )
    assert recorder.requests == []
    assert tle.fetched_at == NOW


def test_stale_cache_triggers_one_download(tmp_path):
    fetch_tle(42063, client=Recorder().client(), root=tmp_path, now=NOW)
    recorder = Recorder()
    later = NOW + timedelta(hours=7)
    tle = fetch_tle(42063, client=recorder.client(), root=tmp_path, now=later)
    assert len(recorder.requests) == 1
    assert tle.fetched_at == later


@pytest.mark.parametrize("status", [403, 404, 500, 503])
def test_http_error_without_cache_raises_after_one_request(tmp_path, status):
    recorder = Recorder(status=status, body="error")
    with pytest.raises(CelesTrakError):
        fetch_tle(42063, client=recorder.client(), root=tmp_path, now=NOW)
    assert len(recorder.requests) == 1


def test_http_error_with_stale_cache_returns_cache(tmp_path, caplog):
    fetch_tle(42063, client=Recorder().client(), root=tmp_path, now=NOW)
    recorder = Recorder(status=403, body="Forbidden")
    tle = fetch_tle(42063, client=recorder.client(), root=tmp_path, now=NOW + timedelta(days=1))
    assert tle.fetched_at == NOW
    assert len(recorder.requests) == 1
    assert "using cached copy" in caplog.text


def test_no_gp_data_is_an_error(tmp_path):
    recorder = Recorder(body="No GP data found")
    with pytest.raises(CelesTrakError, match="no GP data"):
        fetch_tle(42063, client=recorder.client(), root=tmp_path, now=NOW)


def test_network_error(tmp_path):
    def fail(request):
        raise httpx.ConnectError("unreachable", request=request)

    client = httpx.Client(transport=httpx.MockTransport(fail))
    with pytest.raises(CelesTrakError, match="unreachable"):
        fetch_tle(42063, client=client, root=tmp_path, now=NOW)


def test_max_age_below_two_hours_is_refused(tmp_path):
    with pytest.raises(ValueError, match="at least"):
        fetch_tle(42063, client=Recorder().client(), root=tmp_path, max_age=timedelta(hours=1))


def test_data_dir_and_max_age_from_environment(tmp_path, monkeypatch):
    monkeypatch.setenv("MARSAD_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("MARSAD_TLE_MAX_AGE_HOURS", "3")
    assert celestrak.data_dir() == tmp_path
    assert celestrak.default_max_age() == timedelta(hours=3)
    fetch_tle(42063, client=Recorder().client(), now=NOW)
    assert (tmp_path / "cache" / "celestrak" / "42063.json").exists()
    recorder = Recorder()
    fetch_tle(42063, client=recorder.client(), now=NOW + timedelta(hours=3, minutes=1))
    assert len(recorder.requests) == 1


def test_data_dir_defaults(tmp_path, monkeypatch):
    monkeypatch.delenv("MARSAD_DATA_DIR", raising=False)
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path / "xdg"))
    monkeypatch.chdir(tmp_path)
    assert celestrak.data_dir() == tmp_path / "xdg" / "marsad"
    (tmp_path / "data").mkdir()
    assert celestrak.data_dir() == Path("data")


def test_invalid_max_age_env(monkeypatch):
    monkeypatch.setenv("MARSAD_TLE_MAX_AGE_HOURS", "soon")
    with pytest.raises(ValueError, match="number of hours"):
        celestrak.default_max_age()


def test_corrupt_cache_is_ignored(tmp_path):
    path = tmp_path / "cache" / "celestrak" / "42063.json"
    path.parent.mkdir(parents=True)
    path.write_text("{not json")
    recorder = Recorder()
    fetch_tle(42063, client=recorder.client(), root=tmp_path, now=NOW)
    assert len(recorder.requests) == 1


def test_concurrent_requests_download_once(tmp_path):
    class Slow(Recorder):
        def __call__(self, request):
            time.sleep(0.05)
            return super().__call__(request)

    recorder = Slow()
    with recorder.client() as client, ThreadPoolExecutor(4) as pool:
        futures = [
            pool.submit(fetch_tle, 42063, client=client, root=tmp_path, now=NOW) for _ in range(4)
        ]
        assert {f.result().norad_id for f in futures} == {42063}
    assert len(recorder.requests) == 1
