"""Typed inputs and outputs of the pass prediction (Pydantic v2)."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, field_validator

#: Longest horizon accepted. SGP4 predictions drift by kilometres per day after
#: the element epoch, so a longer horizon would give misleading pass times.
MAX_HORIZON_DAYS = 16.0


class PassQuery(BaseModel):
    """Parameters of :func:`marsad.passes.next_passes`, validated."""

    model_config = ConfigDict(arbitrary_types_allowed=True, frozen=True)

    satellites: list[str] = Field(min_length=1)
    horizon_days: float = Field(ge=0.0, le=MAX_HORIZON_DAYS)
    start: AwareDatetime | None = None

    @field_validator("satellites", mode="before")
    @classmethod
    def _one_or_many(cls, value: Any) -> Any:
        if isinstance(value, str | int):
            return [str(value)]
        if isinstance(value, list | tuple):
            return [str(v) for v in value]
        return value


class Pass(BaseModel):
    """One pass of a satellite swath over the zone.

    ``start`` and ``end`` are the real start and end of the pass, even for a pass
    already in progress at the start of the search or still in progress at its
    end: such a pass is returned because it overlaps the search window, with
    ``overlaps_window_edge=True`` and a ``start`` before the window or an ``end``
    after it.
    """

    model_config = ConfigDict(frozen=True)

    satellite: str = Field(description="Satellite name, e.g. SENTINEL-2B or LANDSAT-9")
    norad_id: int = Field(description="NORAD catalogue number")
    sensor: str = Field(description="Swath model used: s1-iw, s2-msi or landsat-oli")
    start: AwareDatetime = Field(description="First instant the swath touches the zone (UTC)")
    end: AwareDatetime = Field(description="Last instant the swath touches the zone (UTC)")
    max_elevation_deg: float = Field(
        description=(
            "Highest elevation of the satellite above the horizon during the pass, "
            "seen from the zone centroid at sea level"
        )
    )
    orbit_direction: Literal["ascending", "descending"]
    footprint: dict[str, Any] | None = Field(
        default=None,
        description="GeoJSON geometry of the part of the zone covered (when requested)",
    )
    overlaps_window_edge: bool = Field(
        default=False,
        description=(
            "True when the pass starts before the search window or ends after it; "
            "start and end are still the real times of the whole pass"
        ),
    )

    @property
    def duration_s(self) -> float:
        return (self.end - self.start).total_seconds()
