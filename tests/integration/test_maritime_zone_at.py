"""maritime_zone_at against synthetic polygons (see conftest.py)."""

import pytest

from marsad import bathymetry
from marsad.models import DataNotLoadedError
from marsad.zones import maritime_zone_at

from .conftest import NODATA, insert_raster

pytestmark = pytest.mark.integration

ATLANTIS_EEZ = "Atlantis Exclusive Economic Zone"
JOINT = "Joint regime area: Atlantis / Lemuria"


def test_point_inside_an_eez(synthetic_zones) -> None:
    result = maritime_zone_at(11, 11, conn=synthetic_zones)
    assert result.zone_type == "eez"
    assert (result.name, result.sovereign, result.mrgid) == (ATLANTIS_EEZ, "Atlantis", 1001)
    assert result.source == "TEST:eez"
    assert result.also_in == []


def test_territorial_sea_wins_over_the_eez_around_it(synthetic_zones) -> None:
    result = maritime_zone_at(10.25, 11, conn=synthetic_zones)
    assert (result.zone_type, result.name) == ("territorial_sea", "Atlantis 12 NM")
    assert [z.name for z in result.also_in] == [ATLANTIS_EEZ]


def test_point_on_the_boundary_of_a_territorial_sea_is_inside(synthetic_zones) -> None:
    result = maritime_zone_at(10.5, 11, conn=synthetic_zones)
    assert result.zone_type == "territorial_sea"


def test_point_on_a_shared_boundary_lists_both_zones(synthetic_zones) -> None:
    result = maritime_zone_at(12, 11, conn=synthetic_zones)
    assert (result.zone_type, result.name) == ("eez", ATLANTIS_EEZ)
    assert [(z.name, z.sovereign) for z in result.also_in] == [(JOINT, "Atlantis / Lemuria")]


def test_joint_regime_reports_every_sovereign(synthetic_zones) -> None:
    result = maritime_zone_at(12.5, 10.5, conn=synthetic_zones)
    assert (result.name, result.sovereign) == (JOINT, "Atlantis / Lemuria")


def test_point_just_outside_a_zone_is_high_seas(synthetic_zones) -> None:
    result = maritime_zone_at(13.001, 11, conn=synthetic_zones)
    assert (result.zone_type, result.name, result.sovereign) == ("high_seas", "High seas", None)
    assert result.also_in == []


def test_point_outside_the_loaded_area_is_out_of_coverage(synthetic_zones) -> None:
    result = maritime_zone_at(56.3, 25.3, conn=synthetic_zones)
    assert result.zone_type == "out_of_coverage"
    assert result.name is None


def test_territorial_seas_alone_do_not_prove_high_seas(synthetic_zones) -> None:
    synthetic_zones.execute("DELETE FROM marsad.maritime_zone_coverage WHERE zone_type = 'eez'")
    assert maritime_zone_at(13.5, 11, conn=synthetic_zones).zone_type == "out_of_coverage"


def test_missing_tables_raise_a_clear_error(conn) -> None:
    conn.execute("DROP TABLE IF EXISTS marsad.maritime_zones")
    with pytest.raises(DataNotLoadedError, match="marsad-load-zones"):
        maritime_zone_at(11, 11, conn=conn)


@pytest.fixture
def zones_and_bathymetry(synthetic_zones):
    """The synthetic zones plus a grid over part of the high seas and of Atlantis's EEZ.

    0.5-degree pixels from lon 13, lat 12: land (13-13.5, 11.5-12), sea (13.5-14, 11.5-12),
    nodata (13-13.5, 11-11.5), sea (13.5-14, 11-11.5). A 1-degree land pixel covers lon
    11-12, lat 11-12 inside the EEZ, and another one lies outside the loaded zone area.
    """
    bathymetry.ensure_schema(synthetic_zones)
    synthetic_zones.execute("DELETE FROM marsad.bathymetry")
    grid = [[5, -20], [NODATA, -30]]
    insert_raster(synthetic_zones, "SYNTH_HIGH_SEAS", grid, west=13, north=12, res=0.5)
    insert_raster(synthetic_zones, "SYNTH_EEZ", [[3]], west=11, north=12, res=1.0)
    insert_raster(synthetic_zones, "SYNTH_AWAY", [[8]], west=56, north=26, res=1.0)
    return synthetic_zones


def test_point_on_land_in_no_zone_is_land(zones_and_bathymetry) -> None:
    result = maritime_zone_at(13.25, 11.75, conn=zones_and_bathymetry)
    assert (result.zone_type, result.name, result.source) == ("land", "Land", "SYNTH_HIGH_SEAS")
    assert result.sovereign is None
    assert result.also_in == []


def test_point_at_sea_in_no_zone_stays_high_seas(zones_and_bathymetry) -> None:
    result = maritime_zone_at(13.75, 11.75, conn=zones_and_bathymetry)
    assert (result.zone_type, result.name) == ("high_seas", "High seas")


@pytest.mark.parametrize(
    ("lon", "lat"),
    [(13.25, 11.25), (13.5, 10.5)],
    ids=["nodata pixel", "no grid there"],
)
def test_point_without_bathymetry_stays_high_seas(zones_and_bathymetry, lon, lat) -> None:
    assert maritime_zone_at(lon, lat, conn=zones_and_bathymetry).zone_type == "high_seas"


def test_without_a_bathymetry_table_land_is_reported_as_high_seas(synthetic_zones) -> None:
    synthetic_zones.execute("DROP TABLE IF EXISTS marsad.bathymetry")
    assert maritime_zone_at(13.25, 11.75, conn=synthetic_zones).zone_type == "high_seas"


def test_a_zone_wins_over_a_land_pixel(zones_and_bathymetry) -> None:
    result = maritime_zone_at(11.5, 11.5, conn=zones_and_bathymetry)
    assert (result.zone_type, result.name) == ("eez", ATLANTIS_EEZ)


def test_land_outside_the_loaded_area_is_out_of_coverage(zones_and_bathymetry) -> None:
    assert maritime_zone_at(56.5, 25.5, conn=zones_and_bathymetry).zone_type == "out_of_coverage"
