import json
import logging
from datetime import UTC, date, datetime, timedelta

import httpx
import pytest

from marsad.orbits import satcat
from marsad.orbits.catalog import resolve_satellites
from marsad.orbits.celestrak import USER_AGENT, CelesTrakError
from marsad.orbits.satcat import SatcatRecord, load_status, parse_records

NOW = datetime(2026, 12, 13, 12, 0, tzinfo=UTC)


def satcat_row(norad_id: int, code: str = "+", decay: str | None = None) -> dict:
    """A record shaped like https://celestrak.org/satcat/records.php?CATNR=<id>&FORMAT=JSON."""
    return {
        "OBJECT_NAME": f"OBJECT {norad_id}",
        "OBJECT_ID": "2015-028A",
        "NORAD_CAT_ID": norad_id,
        "OBJECT_TYPE": "PAY",
        "OPS_STATUS_CODE": code,
        "OWNER": "ESA",
        "LAUNCH_DATE": "2015-06-23",
        "DECAY_DATE": decay,
    }


class Satcat:
    """httpx MockTransport handler serving SATCAT records and recording requests."""

    def __init__(self, codes: dict[int, str] | None = None, status: int = 200):
        self.codes = codes or {}
        self.status = status
        self.requests: list[httpx.Request] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        if self.status != 200:
            return httpx.Response(self.status, text="error")
        norad_id = int(request.url.params["CATNR"])
        return httpx.Response(200, json=[satcat_row(norad_id, self.codes.get(norad_id, "+"))])

    def client(self) -> httpx.Client:
        return httpx.Client(transport=httpx.MockTransport(self), headers={"User-Agent": USER_AGENT})


def test_parse_records():
    record = parse_records(json.dumps([satcat_row(39634, "-")]), 39634)
    assert record == SatcatRecord(39634, "OBJECT 39634", "-")
    assert not record.operational


@pytest.mark.parametrize("code", ["+", "P", "B", "S", "X", "?"])
def test_active_and_unknown_codes_are_operational(code):
    assert parse_records(json.dumps([satcat_row(1, code)]), 1).operational


def test_decay_date_makes_a_satellite_nonoperational():
    record = parse_records(json.dumps([satcat_row(1, "D", "2026-11-02")]), 1)
    assert record.decay_date == date(2026, 11, 2)
    assert not record.operational


@pytest.mark.parametrize(
    "text", ["No SATCAT records found", "[]", json.dumps([satcat_row(2)]), '{"a": 1}', "3"]
)
def test_parse_records_rejects_unusable_responses(text):
    with pytest.raises(CelesTrakError):
        parse_records(text, 1)


def test_load_status_downloads_once_and_caches(tmp_path):
    server = Satcat({39634: "-"})
    records = load_status([39634, 42063], client=server.client(), root=tmp_path, now=NOW)
    assert {k: r.ops_status_code for k, r in records.items()} == {39634: "-", 42063: "+"}
    assert [r.url.params["CATNR"] for r in server.requests] == ["39634", "42063"]
    assert server.requests[0].url.path == "/satcat/records.php"
    assert server.requests[0].url.params["FORMAT"] == "JSON"
    assert server.requests[0].headers["User-Agent"] == USER_AGENT
    assert (tmp_path / "cache" / "celestrak-satcat" / "39634.json").exists()

    again = Satcat()
    later = NOW + timedelta(hours=23)
    assert load_status([39634], client=again.client(), root=tmp_path, now=later) == {
        39634: records[39634]
    }
    assert again.requests == []


def test_load_status_refreshes_after_max_age(tmp_path):
    load_status([39634], client=Satcat().client(), root=tmp_path, now=NOW)
    server = Satcat({39634: "-"})
    records = load_status(
        [39634], client=server.client(), root=tmp_path, now=NOW + timedelta(hours=25)
    )
    assert len(server.requests) == 1
    assert records[39634].ops_status_code == "-"


@pytest.mark.parametrize("status", [403, 404, 500, 503])
def test_http_error_stops_downloads_and_falls_back(tmp_path, caplog, status):
    server = Satcat(status=status)
    with caplog.at_level(logging.WARNING):
        records = load_status([39634, 42063, 60989], client=server.client(), root=tmp_path, now=NOW)
    assert records == {}
    assert len(server.requests) == 1  # no retry, no further request in the same call
    assert "built-in catalogue" in caplog.text


def test_stale_cache_is_used_when_satcat_fails(tmp_path, caplog):
    load_status([39634], client=Satcat({39634: "-"}).client(), root=tmp_path, now=NOW)
    later = NOW + timedelta(days=3)
    with caplog.at_level(logging.WARNING):
        records = load_status([39634], client=Satcat(status=403).client(), root=tmp_path, now=later)
    assert records[39634].ops_status_code == "-"
    assert "using cached status" in caplog.text


def test_network_error_falls_back(tmp_path):
    def refuse(request):
        raise httpx.ConnectError("unreachable", request=request)

    client = httpx.Client(transport=httpx.MockTransport(refuse))
    assert load_status([39634], client=client, root=tmp_path, now=NOW) == {}


def test_corrupt_cache_is_ignored(tmp_path):
    path = satcat.cache_path(39634, tmp_path)
    path.parent.mkdir(parents=True)
    path.write_text("{not json")
    server = Satcat()
    assert load_status([39634], client=server.client(), root=tmp_path, now=NOW)[39634]
    assert len(server.requests) == 1


def test_max_age_limits(tmp_path, monkeypatch):
    with pytest.raises(ValueError, match="at least"):
        load_status([1], client=Satcat().client(), root=tmp_path, max_age=timedelta(hours=1))
    assert satcat.default_max_age() == timedelta(hours=24)
    monkeypatch.setenv("MARSAD_SATCAT_MAX_AGE_HOURS", "48")
    assert satcat.default_max_age() == timedelta(hours=48)
    monkeypatch.setenv("MARSAD_SATCAT_MAX_AGE_HOURS", "daily")
    with pytest.raises(ValueError, match="number of hours"):
        satcat.default_max_age()


def test_default_client_sends_user_agent(tmp_path, monkeypatch):
    server = Satcat()

    def client():
        return httpx.Client(
            transport=httpx.MockTransport(server),
            headers={"User-Agent": USER_AGENT},
            timeout=satcat.DEFAULT_TIMEOUT,
        )

    monkeypatch.setattr(satcat, "_new_client", client)
    load_status([42063], root=tmp_path, now=NOW)
    assert server.requests[0].headers["User-Agent"] == USER_AGENT
    assert "@" not in USER_AGENT


# How the status combines with the hard-coded end dates in the catalogue.

DAY = date(2026, 12, 13)


def names(sats):
    return [s.name for s in sats]


def source_of(records):
    calls = []

    def source(norad_ids):
        calls.append(list(norad_ids))
        return records

    source.calls = calls
    return source


def test_nonoperational_satellite_leaves_its_family():
    source = source_of({42063: SatcatRecord(42063, "SENTINEL-2B", "-", fetched_at=NOW)})
    assert names(resolve_satellites("sentinel-2", DAY, status_source=source)) == [
        "SENTINEL-2A",
        "SENTINEL-2C",
    ]


def test_decayed_satellite_leaves_its_family_from_its_decay_date():
    record = SatcatRecord(62261, "SENTINEL-1C", "D", decay_date=date(2026, 11, 1), fetched_at=NOW)
    source = source_of({62261: record})
    assert names(resolve_satellites("S1", DAY, status_source=source)) == ["SENTINEL-1D"]
    assert names(resolve_satellites("S1", date(2026, 10, 31), status_source=source)) == [
        "SENTINEL-1C",
        "SENTINEL-1D",
    ]


def test_nonoperational_status_does_not_rewrite_the_past():
    # SATCAT gives today's status; for earlier searches the end dates decide.
    source = source_of({42063: SatcatRecord(42063, "SENTINEL-2B", "-", fetched_at=NOW)})
    assert "SENTINEL-2B" in names(resolve_satellites("S2", date(2026, 12, 1), status_source=source))


def test_end_date_still_applies_when_satcat_says_operational():
    source = source_of({40697: SatcatRecord(40697, "SENTINEL-2A", "+", fetched_at=NOW)})
    assert names(resolve_satellites("S2", date(2027, 1, 1), status_source=source)) == [
        "SENTINEL-2B",
        "SENTINEL-2C",
    ]


def test_missing_status_falls_back_to_the_catalogue():
    assert names(resolve_satellites("S2", DAY, status_source=source_of({}))) == [
        "SENTINEL-2A",
        "SENTINEL-2B",
        "SENTINEL-2C",
    ]


@pytest.mark.parametrize("raw", ["SENTINEL-2B", "S2B", "42063"])
def test_explicit_names_ignore_the_status(raw):
    source = source_of({42063: SatcatRecord(42063, "SENTINEL-2B", "-", fetched_at=NOW)})
    assert names(resolve_satellites(raw, DAY, status_source=source)) == ["SENTINEL-2B"]
    assert source.calls == []  # no family requested: no status needed


def test_status_is_loaded_once_per_resolution():
    source = source_of({})
    resolve_satellites(["sentinel-1", "sentinel-2"], DAY, status_source=source)
    assert len(source.calls) == 1


def test_resolution_with_the_default_source_and_unreachable_satcat(tmp_path, caplog):
    def refuse(request):
        raise httpx.ConnectError("unreachable", request=request)

    client = httpx.Client(transport=httpx.MockTransport(refuse))

    def source(norad_ids):
        return load_status(norad_ids, client=client, root=tmp_path, now=NOW)

    with caplog.at_level(logging.WARNING):
        sats = resolve_satellites("S1", DAY, status_source=source)
    assert names(sats) == ["SENTINEL-1C", "SENTINEL-1D"]
    assert "built-in catalogue" in caplog.text
