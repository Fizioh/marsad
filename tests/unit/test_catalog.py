import pytest

from marsad.orbits.catalog import SATELLITES, UnknownSatelliteError, resolve_satellites


def names(sats):
    return [s.name for s in sats]


def test_family_expands_to_active_members():
    assert names(resolve_satellites("sentinel-1")) == ["SENTINEL-1C", "SENTINEL-1D"]
    assert names(resolve_satellites(["S2"])) == ["SENTINEL-2A", "SENTINEL-2B", "SENTINEL-2C"]


@pytest.mark.parametrize("raw", ["Sentinel-2B", "sentinel 2b", "S2B", "42063", "SENTINEL_2B"])
def test_single_satellite_forms(raw):
    assert names(resolve_satellites([raw])) == ["SENTINEL-2B"]


def test_inactive_satellite_can_be_named_explicitly():
    assert names(resolve_satellites(["sentinel-1a"])) == ["SENTINEL-1A"]


def test_no_duplicates_and_catalogue_order():
    sats = resolve_satellites(["S2C", "sentinel-2", "62261"])
    assert names(sats) == ["SENTINEL-1C", "SENTINEL-2A", "SENTINEL-2B", "SENTINEL-2C"]


@pytest.mark.parametrize("raw", [["Landsat-9"], ["99999"], []])
def test_unknown_or_empty(raw):
    with pytest.raises(UnknownSatelliteError):
        resolve_satellites(raw)


def test_norad_ids_are_unique():
    ids = [s.norad_id for s in SATELLITES]
    assert len(ids) == len(set(ids))
