"""Predicted passes checked against the images actually published in the catalogue.

A pass is a geometric prediction: the sensor *could* image the zone. Sentinel-1 only
acquires along its observation plan, and Sentinel-2 and Landsat can skip acquisitions, so a
past pass may have no image. This module pairs each past pass with the catalogue images taken by the
same satellite during the pass, and flags the passes without one.
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import UTC, datetime, timedelta
from typing import Any, Literal

from pydantic import BaseModel, Field

from marsad.images import Image, search_images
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
#: Longer delays per family: NISAR frames appear in the NASA catalogue more than a month
#: after acquisition (none after mid-November 2026 as of 14 December 2026).
PUBLICATION_DELAYS = {"nisar": timedelta(days=45)}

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


def family(sensor: str) -> str:
    """Catalogue collection name (Marsad name) of the images taken by a sensor."""
    if sensor.startswith("s1"):
        return "sentinel-1"
    if sensor.startswith("landsat"):
        return "landsat"
    if sensor.startswith("nisar"):
        return "nisar"
    if sensor.startswith("viirs"):
        return "viirs"
    return "sentinel-2"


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
        elif now - p.end < PUBLICATION_DELAYS.get(family(p.sensor), PUBLICATION_DELAY):
            status = "not_yet_published"
        else:
            status = "no_image"
        results.append(PassAcquisition(passage=p, status=status, image_ids=found))
    return results


class Concordance(BaseModel):
    """Passes of a past period checked against the catalogue, both ways."""

    zone: str = Field(description="zone name, or 'custom polygon'")
    start: datetime
    end: datetime
    checked_at: datetime
    passes: list[PassAcquisition]
    images: list[Image] = Field(description="catalogue images over the zone in the period")
    unexplained_image_ids: list[str] = Field(
        description="images taken in the period that no predicted pass accounts for"
    )


def _predicted_passes(zone, start, end, satellites, tle_source, status_source) -> list[Pass]:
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
    return passes


def _search_all(source: ImageSource) -> ImageSource:
    """``source`` without its limit: a full answer is continued before its oldest image.

    A search returns the newest images up to its limit. Without the older ones, passes at
    the beginning of the period would wrongly be said to have no image.
    """

    def search(
        bbox: Sequence[float],
        start: datetime,
        end: datetime,
        collections: Sequence[str],
        *,
        limit: int,
        max_cloud_cover: float | None = None,
    ) -> list[Image]:
        found: dict[str, Image] = {}
        while True:
            page = source(
                bbox, start, end, collections, limit=limit, max_cloud_cover=max_cloud_cover
            )
            known = len(found)
            found.update((image.id, image) for image in page)
            if len(page) < limit or len(found) == known:
                break
            # Images of the same instant can be on both sides of the cut: search it again.
            oldest = min(image.acquired for image in page)
            if not start < oldest:
                break
            end = oldest
        return list(found.values())

    return search


def _check_period(start: datetime, end: datetime, now: datetime) -> None:
    if end <= start:
        raise InvalidZoneError("end must be after start")
    if end > now:
        raise InvalidZoneError("the period must be in the past")
    if end - start > timedelta(days=MAX_CHECK_DAYS):
        raise InvalidZoneError(f"the period is longer than {MAX_CHECK_DAYS} days; split it")


def concordance(
    zone: dict[str, Any] | str,
    start: datetime,
    end: datetime,
    satellites: Sequence[str] = ("sentinel-1", "sentinel-2"),
    *,
    now: datetime | None = None,
    tle_source: TLESource | None = None,
    status_source: StatusSource | None = None,
    image_source: ImageSource | None = None,
) -> Concordance:
    """Check the passes of a past period against the catalogue, both ways.

    Each predicted pass is paired with the images of its satellite taken during it (see
    :func:`match`), and each catalogue image of the period that no pass accounts for is
    listed: a pass with no image may only mean the satellite did not acquire, but an image
    with no pass means a prediction was missed.

    Raises:
        InvalidZoneError: invalid zone, or a period that is empty, in the future or longer
            than ``MAX_CHECK_DAYS``.
    """
    now = now or datetime.now(UTC)
    _check_period(start, end, now)
    passes = _predicted_passes(zone, start, end, satellites, tle_source, status_source)
    families = sorted({family(p.sensor) for p in passes})
    # One search per family, so that a family with many images (VIIRS granules) cannot
    # push the images of another out of the result.
    search = _search_all(image_source or search_images)
    images = [
        image
        for name in families
        for image in images_over(
            zone,
            start - S2_DATATAKE_LOOKBACK,
            end + MATCH_TOLERANCE,
            [name],
            limit=None,
            image_source=search,
            search_limit=PAGE_SIZE * MAX_PAGES,
        )
    ]
    images.sort(key=lambda i: i.acquired, reverse=True)
    results = match(passes, images, now)
    satellites_seen = {p.satellite for p in passes}
    matched = {i for r in results for i in r.image_ids}
    # Only images of the checked satellites, acquired inside the period, can be missed
    # predictions; the extra hour searched before the period is for Sentinel-2 datatakes.
    unexplained = [
        image.id
        for image in images
        if image.id not in matched
        and image.satellite in satellites_seen
        and start <= image.acquired <= end
    ]
    return Concordance(
        zone=zone if isinstance(zone, str) else "custom polygon",
        start=start,
        end=end,
        checked_at=now,
        passes=results,
        images=images,
        unexplained_image_ids=unexplained,
    )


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

    Only the passes the sensors normally acquire are checked (Sentinel-2 and Landsat
    daytime passes),
    as returned by :func:`marsad.passes.next_passes`. See :func:`concordance` for the check
    the other way round.

    Raises:
        InvalidZoneError: invalid zone, or a period that is empty, in the future or longer
            than ``MAX_CHECK_DAYS``.
    """
    return concordance(
        zone,
        start,
        end,
        satellites,
        now=now,
        tle_source=tle_source,
        status_source=status_source,
        image_source=image_source,
    ).passes
