import math

import pytest
from pydantic import ValidationError

from marsad.bathymetry import DepthResult, depth_at
from marsad.models import Point


@pytest.mark.parametrize(
    ("lon", "lat"), [(181, 0), (-180.5, 0), (0, 91), (0, -90.1), (math.nan, 0), (0, math.inf)]
)
def test_invalid_coordinates_are_rejected_before_any_query(lon, lat) -> None:
    with pytest.raises(ValidationError):
        Point(longitude=lon, latitude=lat)
    with pytest.raises(ValueError):
        depth_at(lon, lat)  # no database needed: validation comes first


def test_edges_of_the_valid_range_are_accepted() -> None:
    assert Point(longitude=-180, latitude=90).longitude == -180


def test_depth_result_serialises_to_json() -> None:
    result = DepthResult(longitude=56.3, latitude=25.3, status="out_of_coverage")
    assert result.model_dump()["status"] == "out_of_coverage"
    assert '"depth_m":null' in result.model_dump_json()


def test_maritime_zone_at_validates_coordinates_first() -> None:
    from marsad.zones import maritime_zone_at

    with pytest.raises(ValueError):
        maritime_zone_at(0, 95)
