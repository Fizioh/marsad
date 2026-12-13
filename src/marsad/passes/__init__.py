"""Satellite passes over a sea area."""

from marsad.passes.api import next_passes
from marsad.passes.schemas import MAX_HORIZON_DAYS, Pass, PassQuery
from marsad.passes.tracks import MAX_TRACK_HOURS, ground_tracks
from marsad.passes.zones import InvalidZoneError

__all__ = [
    "MAX_HORIZON_DAYS",
    "MAX_TRACK_HOURS",
    "InvalidZoneError",
    "Pass",
    "PassQuery",
    "ground_tracks",
    "next_passes",
]
