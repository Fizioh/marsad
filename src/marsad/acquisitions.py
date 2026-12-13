"""Predicted passes checked against the images actually published in the catalogue.

A pass is a geometric prediction: the sensor *could* image the zone. Sentinel-1 only
acquires along its observation plan and Sentinel-2 can skip acquisitions, so a past pass
may have no image. This module pairs each past pass with the catalogue images taken by the
same satellite during the pass, and flags the passes without one.
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import UTC, datetime, timedelta
from typing import Any, Literal

from pydantic import BaseModel, Field

from marsad.images import Image
from marsad.images.stac import MAX_PAGES, PAGE_SIZE
from marsad.orbits.satcat import StatusSource
from marsad.passes import MAX_HORIZON_DAYS, InvalidZoneError, Pass
from marsad.passes.api import TLESource
from marsad.queries import ImageSource, images_over, passes_over

#: Longest period checked at once (the catalogue search, with its margins, to 31 days).
MAX_CHECK_DAYS = 30
#: Slack around a pass when matching acquisition times: catalogue times are those of a
#: scene or tile, which can start a little before the swath reaches the zone.
MATCH_TOLERANCE = timedelta(minutes=2)
#: Sentinel-2 tiles carry the start time of the whole datatake, which can begin long
#: before the satellite reaches the zone. The same satellite passes again only one orbit
#: (about 100 minutes) later, so looking this far back cannot pick another pass.
S2_DATATAKE_LOOKBACK = timedelta(minutes=60)
#: Images can take this long to appear in the catalogue after acquisition.
PUBLICATION_DELAY = timedelta(hours=48)

Status = Literal["image_found", "no_image", "not_yet_published"]


class PassAcquisition(BaseModel):
    """A predicted pass and the catalogue images acquired during it."""

    passage: Pass = Field(serialization_alias="pass", validation_alias="pass")
    status: Status = Field(
        description=(
            "image_found: at least one image; no_image: none although the pass is older "
            "than the publication delay; not_yet_published: none yet, the pass is recent"
        )
    )
    image_ids: list[str] = Field(default_factory=list)

    model_config = {"populate_by_name": True}


def _times(image: Image) -> tuple[datetime, datetime]:
    return (image.start or image.acquired, image.end or image.acquired)


def match(
    passes: Sequence[Pass], images: Sequence[Image], now: datetime | None = None
) -> list[PassAcquisition]:
    """Pair each pass with the images of the same satellite taken during it."""
    now = now or datetime.now(UTC)
    results = []
    for p in passes:
        lookback = S2_DATATAKE_LOOKBACK if p.sensor.startswith("s2") else MATCH_TOLERANCE
        begin, end = p.start - lookback, p.end + MATCH_TOLERANCE
        found = [
            image.id
            for image in images
            if image.satellite == p.satellite
            and _times(image)[0] <= end
            and _times(image)[1] >= begin
        ]
        if found:
            status: Status = "image_found"
        elif now - p.end < PUBLICATION_DELAY:
            status = "not_yet_published"
        else:
            status = "no_image"
        results.append(PassAcquisition(passage=p, status=status, image_ids=found))
    return results


def check_passes(
    zone: dict[str, Any] | str,
    start: datetime,
    end: datetime,
    satellites: Sequence[str] = ("sentinel-1", "sentinel-2"),
    *,
    now: datetime | None = None,
    tle_source: TLESource | None = None,
    status_source: StatusSource | None = None,
    image_source: ImageSource | None = None,
) -> list[PassAcquisition]:
    """Past passes over ``zone`` between ``start`` and ``end``, each with its images.

    Only the passes the sensors normally acquire are checked (Sentinel-2 daytime passes),
    as returned by :func:`marsad.passes.next_passes`.

    Raises:
        InvalidZoneError: invalid zone, or a period that is empty, in the future or longer
            than ``MAX_CHECK_DAYS``.
    """
    now = now or datetime.now(UTC)
    if end <= start:
        raise InvalidZoneError("end must be after start")
    if end > now:
        raise InvalidZoneError("the period must be in the past")
    if end - start > timedelta(days=MAX_CHECK_DAYS):
        raise InvalidZoneError(f"the period is longer than {MAX_CHECK_DAYS} days; split it")

    passes: list[Pass] = []
    chunk = timedelta(days=MAX_HORIZON_DAYS)
    cursor = start
    while cursor < end:
        days = min(chunk, end - cursor).total_seconds() / 86400
        for p in passes_over(
            zone, satellites, days, cursor, tle_source=tle_source, status_source=status_source
        ):
            # A pass across a chunk boundary is returned by both chunks.
            if not any(q.norad_id == p.norad_id and q.start == p.start for q in passes):
                passes.append(p)
        cursor += chunk
    passes = [p for p in passes if p.end > start and p.start < end]
    passes.sort(key=lambda p: (p.start, p.satellite))

    families = sorted({"sentinel-1" if p.sensor.startswith("s1") else "sentinel-2" for p in passes})
    images = (
        images_over(
            zone,
            start - S2_DATATAKE_LOOKBACK,
            end + MATCH_TOLERANCE,
            families,
            limit=PAGE_SIZE * MAX_PAGES,
            image_source=image_source,
            search_limit=PAGE_SIZE * MAX_PAGES,
        )
        if families
        else []
    )
    return match(passes, images, now)
