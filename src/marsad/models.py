"""Pydantic models shared by the lookups."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field


class Point(BaseModel):
    """A WGS84 position. Out-of-range or non-finite coordinates are rejected."""

    model_config = ConfigDict(frozen=True)

    longitude: float = Field(ge=-180, le=180, allow_inf_nan=False, description="degrees east")
    latitude: float = Field(ge=-90, le=90, allow_inf_nan=False, description="degrees north")


class DataNotLoadedError(RuntimeError):
    """The table a lookup needs does not exist: run the matching loader first."""
