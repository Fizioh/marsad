"""maritime_zone_at against synthetic polygons (see conftest.py)."""

import pytest

from marsad.models import DataNotLoadedError
from marsad.zones import maritime_zone_at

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
