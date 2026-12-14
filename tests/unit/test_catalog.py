from datetime import UTC, date, datetime, timedelta, timezone

import pytest

from marsad.orbits.catalog import SATELLITES, UnknownSatelliteError, resolve_satellites

BEFORE_S2A_END = date(2026, 12, 13)


def names(sats):
    return [s.name for s in sats]


def test_family_expands_to_active_members():
    on = BEFORE_S2A_END
    assert names(resolve_satellites("sentinel-1", on)) == ["SENTINEL-1C", "SENTINEL-1D"]
    assert names(resolve_satellites(["S2"], on)) == ["SENTINEL-2A", "SENTINEL-2B", "SENTINEL-2C"]


@pytest.mark.parametrize(
    ("on", "expected"),
    [
        (date(2026, 12, 31), ["SENTINEL-2A", "SENTINEL-2B", "SENTINEL-2C"]),  # last day
        (date(2027, 1, 1), ["SENTINEL-2B", "SENTINEL-2C"]),
        (datetime(2026, 12, 31, 23, 59, tzinfo=UTC), ["SENTINEL-2A", "SENTINEL-2B", "SENTINEL-2C"]),
        (datetime(2027, 1, 1, 0, 0, tzinfo=UTC), ["SENTINEL-2B", "SENTINEL-2C"]),
        # 2027-01-01 01:00 in UTC+3 is still 2026-12-31 22:00 UTC.
        (
            datetime(2027, 1, 1, 1, 0, tzinfo=timezone(timedelta(hours=3))),
            ["SENTINEL-2A", "SENTINEL-2B", "SENTINEL-2C"],
        ),
    ],
)
def test_sentinel_2a_leaves_its_family_after_its_extended_campaign(on, expected):
    assert names(resolve_satellites("sentinel-2", on)) == expected


@pytest.mark.parametrize(
    ("on", "expected"),
    [
        (date(2026, 6, 30), ["SENTINEL-1A", "SENTINEL-1C", "SENTINEL-1D"]),
        (date(2026, 7, 1), ["SENTINEL-1C", "SENTINEL-1D"]),
    ],
)
def test_sentinel_1a_leaves_its_family_after_its_end_of_operations(on, expected):
    assert names(resolve_satellites("S1", on)) == expected


@pytest.mark.parametrize("raw", ["SENTINEL-2A", "S2A", "40697"])
def test_retired_satellite_can_still_be_named_after_its_end_date(raw):
    assert names(resolve_satellites([raw], date(2027, 6, 1))) == ["SENTINEL-2A"]


def test_default_date_is_today():
    today = datetime.now(UTC).date()
    assert resolve_satellites("sentinel-2") == resolve_satellites("sentinel-2", today)


def test_naive_datetime_is_refused():
    with pytest.raises(ValueError, match="timezone-aware"):
        resolve_satellites("sentinel-2", datetime(2027, 1, 1))


@pytest.mark.parametrize("raw", ["Sentinel-2B", "sentinel 2b", "S2B", "42063", "SENTINEL_2B"])
def test_single_satellite_forms(raw):
    assert names(resolve_satellites([raw])) == ["SENTINEL-2B"]


def test_inactive_satellite_can_be_named_explicitly():
    assert names(resolve_satellites(["sentinel-1a"])) == ["SENTINEL-1A"]


def test_no_duplicates_and_catalogue_order():
    sats = resolve_satellites(["S2C", "sentinel-2", "62261"], BEFORE_S2A_END)
    assert names(sats) == ["SENTINEL-1C", "SENTINEL-2A", "SENTINEL-2B", "SENTINEL-2C"]


@pytest.mark.parametrize("raw", [["Sentinel-3A"], ["99999"], []])
def test_unknown_or_empty(raw):
    with pytest.raises(UnknownSatelliteError):
        resolve_satellites(raw)


def test_norad_ids_are_unique():
    ids = [s.norad_id for s in SATELLITES]
    assert len(ids) == len(set(ids))


@pytest.mark.parametrize("raw", ["Landsat-9", "landsat 9", "LANDSAT_9", "L9", "49260"])
def test_landsat_satellite_forms(raw):
    assert names(resolve_satellites([raw])) == ["LANDSAT-9"]


def test_landsat_family_is_landsat_8_and_9():
    assert names(resolve_satellites(["landsat"], BEFORE_S2A_END)) == ["LANDSAT-8", "LANDSAT-9"]


def test_landsat_family_is_not_in_the_sentinel_families():
    sats = resolve_satellites(["sentinel-1", "sentinel-2"], BEFORE_S2A_END)
    assert not [s for s in sats if s.family == "landsat"]


def test_landsat_7_is_not_supported():
    with pytest.raises(UnknownSatelliteError, match="landsat"):
        resolve_satellites(["landsat-7"])


@pytest.mark.parametrize("raw", ["nisar", "NISAR", "65053"])
def test_nisar_forms(raw):
    assert names(resolve_satellites([raw])) == ["NISAR"]


def test_viirs_family_is_noaa_20_and_21():
    assert names(resolve_satellites(["viirs"], BEFORE_S2A_END)) == ["NOAA-20", "NOAA-21"]


@pytest.mark.parametrize("raw", ["NOAA-21", "noaa 21", "N21", "54234"])
def test_noaa_21_forms(raw):
    assert names(resolve_satellites([raw])) == ["NOAA-21"]


def test_suomi_npp_is_not_supported():
    with pytest.raises(UnknownSatelliteError):
        resolve_satellites(["suomi-npp"])
