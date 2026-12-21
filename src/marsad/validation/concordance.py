"""Concordance between predicted passes and the images actually published.

``marsad-check-concordance`` predicts the passes of the last ``--days`` days over the
demonstration area, searches the catalogues (Copernicus Data Space for Sentinel, USGS
LandsatLook for Landsat) for the images taken over it in the same period, and writes a
Markdown report:

- per satellite, how many predicted passes produced at least one image;
- how many catalogue images no predicted pass accounts for (missed predictions).

A pass without image is not necessarily a wrong prediction: Sentinel-1 acquires along an
observation plan, and Sentinel-2 and Landsat can skip acquisitions. An image without pass
is a missed prediction. See docs/concordance.md.
"""

from __future__ import annotations

import argparse
import sys
from collections import Counter
from datetime import UTC, datetime, timedelta
from pathlib import Path

from shapely.geometry import box, mapping

from marsad.acquisitions import MAX_CHECK_DAYS, Concordance, concordance
from marsad.config import DEMO_BBOX


def _rate(found: int, total: int) -> str:
    return f"{100 * found / total:.0f} %" if total else "n/a"


def summary(result: Concordance) -> list[tuple[str, int, int, int, int]]:
    """Per satellite: (name, passes checked, with image, without image, too recent)."""
    rows: dict[str, Counter[str]] = {}
    for entry in result.passes:
        rows.setdefault(entry.passage.satellite, Counter())[entry.status] += 1
    return [
        (
            name,
            counts["image_found"] + counts["no_image"],
            counts["image_found"],
            counts["no_image"],
            counts["not_yet_published"],
        )
        for name, counts in sorted(rows.items())
    ]


def totals(result: Concordance) -> tuple[int, int]:
    """(passes checked, passes with an image), leaving out the too recent ones."""
    rows = summary(result)
    return sum(r[1] for r in rows), sum(r[2] for r in rows)


def render_markdown(result: Concordance) -> str:
    """The report, as Markdown."""
    checked, found = totals(result)
    by_satellite = Counter(
        image.satellite for image in result.images if image.id in set(result.unexplained_image_ids)
    )
    lines = [
        f"Period: {result.start:%Y-%m-%d %H:%M} to {result.end:%Y-%m-%d %H:%M} UTC, "
        f"zone: {result.zone}, checked on {result.checked_at:%Y-%m-%d %H:%M} UTC.",
        "",
        f"**{found} of {checked} predicted passes ({_rate(found, checked)}) produced at least "
        f"one image; {len(result.unexplained_image_ids)} of {len(result.images)} catalogue "
        "images are not accounted for by a predicted pass.**",
        "",
        "| Satellite | Passes checked | With image | Without image | Rate | Too recent |",
        "| --- | ---: | ---: | ---: | ---: | ---: |",
    ]
    for name, total, with_image, without, recent in summary(result):
        lines.append(
            f"| {name} | {total} | {with_image} | {without} | "
            f"{_rate(with_image, total)} | {recent} |"
        )
    if by_satellite:
        lines += [
            "",
            "Images not accounted for: "
            + ", ".join(f"{name} {n}" for name, n in sorted(by_satellite.items()))
            + ".",
        ]
    lines += [
        "",
        "| Pass start (UTC) | Satellite | Direction | Max elevation | Status | Images |",
        "| --- | --- | --- | ---: | --- | ---: |",
    ]
    for entry in result.passes:
        p = entry.passage
        lines.append(
            f"| {p.start:%Y-%m-%d %H:%M:%S} | {p.satellite} | {p.orbit_direction} | "
            f"{p.max_elevation_deg:.0f}° | {entry.status.replace('_', ' ')} | "
            f"{len(entry.image_ids)} |"
        )
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="marsad-check-concordance", description=__doc__.splitlines()[0]
    )
    parser.add_argument(
        "--days", type=float, default=MAX_CHECK_DAYS, help="length of the past period checked"
    )
    parser.add_argument(
        "--satellites",
        nargs="+",
        default=["sentinel-1", "sentinel-2", "landsat", "nisar", "viirs"],
        help="satellites",
    )
    parser.add_argument("--output", type=Path, help="write the report here (default: stdout)")
    args = parser.parse_args(argv)
    if not 0 < args.days <= MAX_CHECK_DAYS:
        parser.error(f"--days must be more than 0 and at most {MAX_CHECK_DAYS}")

    end = datetime.now(UTC).replace(second=0, microsecond=0)
    result = concordance(
        mapping(box(*DEMO_BBOX)), end - timedelta(days=args.days), end, args.satellites
    )
    result = result.model_copy(update={"zone": "demonstration area (54-60 E, 22-27 N)"})
    report = render_markdown(result)
    if args.output:
        args.output.write_text(report, encoding="utf-8")
    else:
        sys.stdout.write(report)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
