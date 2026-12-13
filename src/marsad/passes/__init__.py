"""Satellite passes over a sea area."""

from marsad.passes.api import next_passes
from marsad.passes.schemas import MAX_HORIZON_DAYS, Pass, PassQuery
from marsad.passes.zones import InvalidZoneError

__all__ = ["MAX_HORIZON_DAYS", "InvalidZoneError", "Pass", "PassQuery", "next_passes"]
