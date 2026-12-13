import pytest
from shapely.geometry import shape

from marsad.zones import UnknownZoneError, zone_geometry

pytestmark = pytest.mark.integration


def test_zone_geometry_matches_name_ignoring_case(synthetic_zones):
    geometry = zone_geometry("atlantis exclusive economic zone", conn=synthetic_zones)
    assert geometry["type"] == "MultiPolygon"
    assert shape(geometry).bounds == (10.0, 10.0, 12.0, 12.0)


def test_zone_geometry_unknown_name_suggests_close_names(synthetic_zones):
    with pytest.raises(UnknownZoneError, match="did you mean: Atlantis Exclusive Economic Zone"):
        zone_geometry("Atlantis Economic", conn=synthetic_zones)


def test_zone_geometry_unknown_name_without_suggestion(synthetic_zones):
    with pytest.raises(UnknownZoneError, match="no loaded maritime zone is named 'Nowhere'$"):
        zone_geometry("Nowhere", conn=synthetic_zones)
