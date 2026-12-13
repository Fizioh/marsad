"""Compare ``depth_at`` with independently measured depths (the control points).

Usage::

    marsad-check-depths                          # Markdown report on stdout
    marsad-check-depths --output depth-check.md  # ... or in a file

For each point of ``data/demo/control_points.geojson`` the command calls
:func:`marsad.bathymetry.depth_at` and writes one row of a Markdown table: the reference
depth, the depth Marsad returns, their difference (Marsad minus reference, in metres and
relative to the reference), and the grid that answered. Summary statistics follow the
table, with the date and the Marsad version, so that a report can be kept with a release.

It needs the bathymetry to be loaded (``marsad-load-bathymetry``). See
``data/demo/README.md`` for what the control points can and cannot show.
"""

from __future__ import annotations

import argparse
import json
import math
import statistics
import sys
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

import psycopg

from marsad import __version__, db
from marsad.bathymetry import DepthResult, depth_at
from marsad.models import DataNotLoadedError

DEFAULT_POINTS = Path("data") / "demo" / "control_points.geojson"

DepthLookup = Callable[[float, float], DepthResult]


@dataclass(frozen=True)
class ControlPoint:
    """A point whose water depth was measured independently of the loaded grids."""

    name: str
    longitude: float
    latitude: float
    depth_m: float  # positive down


@dataclass(frozen=True)
class Comparison:
    point: ControlPoint
    result: DepthResult

    @property
    def difference_m(self) -> float | None:
        """Marsad depth minus reference depth, in metres (positive: Marsad is deeper)."""
        if self.result.depth_m is None:
            return None
        return self.result.depth_m - self.point.depth_m

    @property
    def relative_difference(self) -> float | None:
        """``difference_m`` divided by the reference depth (0.1 means 10 % deeper)."""
        if self.difference_m is None or self.point.depth_m == 0:
            return None
        return self.difference_m / self.point.depth_m


@dataclass(frozen=True)
class Summary:
    points: int
    compared: int
    land: int
    out_of_coverage: int
    mean_difference_m: float | None
    mean_abs_difference_m: float | None
    rmse_m: float | None
    max_abs_difference_m: float | None
    median_abs_relative_difference: float | None


def read_control_points(path: Path) -> list[ControlPoint]:
    """Read a GeoJSON FeatureCollection of Points with ``name`` and ``depth_m``."""
    data = json.loads(path.read_text(encoding="utf-8"))
    points = []
    for i, feature in enumerate(data.get("features", [])):
        geometry = feature.get("geometry") or {}
        props = feature.get("properties") or {}
        if geometry.get("type") != "Point":
            raise ValueError(f"{path}: feature {i} is not a Point")
        lon, lat = geometry["coordinates"][:2]
        try:
            depth = float(props["depth_m"])
        except (KeyError, TypeError, ValueError):
            raise ValueError(f"{path}: feature {i} has no numeric depth_m") from None
        points.append(ControlPoint(str(props.get("name", i)), float(lon), float(lat), depth))
    if not points:
        raise ValueError(f"{path} contains no control point")
    return points


def compare(points: Sequence[ControlPoint], lookup: DepthLookup) -> list[Comparison]:
    return [Comparison(p, lookup(p.longitude, p.latitude)) for p in points]


def summarise(rows: Sequence[Comparison]) -> Summary:
    diffs = [r.difference_m for r in rows if r.difference_m is not None]
    relative = [abs(r.relative_difference) for r in rows if r.relative_difference is not None]
    return Summary(
        points=len(rows),
        compared=len(diffs),
        land=sum(r.result.status == "land" for r in rows),
        out_of_coverage=sum(r.result.status == "out_of_coverage" for r in rows),
        mean_difference_m=statistics.fmean(diffs) if diffs else None,
        mean_abs_difference_m=statistics.fmean(abs(d) for d in diffs) if diffs else None,
        rmse_m=math.sqrt(statistics.fmean(d * d for d in diffs)) if diffs else None,
        max_abs_difference_m=max(abs(d) for d in diffs) if diffs else None,
        median_abs_relative_difference=statistics.median(relative) if relative else None,
    )


def _metres(value: float | None, *, signed: bool = False) -> str:
    if value is None:
        return "–"
    return f"{value:+.1f}" if signed else f"{value:.1f}"


def _percent(value: float | None, *, signed: bool = False) -> str:
    if value is None:
        return "–"
    return f"{value * 100:+.1f} %" if signed else f"{value * 100:.1f} %"


def _marsad_depth(result: DepthResult) -> str:
    if result.status == "sea":
        return _metres(result.depth_m)
    if result.status == "land":
        return f"land ({result.elevation_m:+.1f} m elevation)"
    return "out of coverage"


def _grid(result: DepthResult) -> str:
    if result.source is None:
        return "–"
    return f'{result.source}, {result.resolution_arcsec:g}"'


def _cell(text: str) -> str:
    return text.replace("|", "\\|")


def render_markdown(
    rows: Sequence[Comparison],
    *,
    points_file: str,
    generated: datetime,
    version: str = __version__,
) -> str:
    s = summarise(rows)
    lines = [
        "# Depth check against control points",
        "",
        f"Generated on {generated.astimezone(UTC):%Y-%m-%d %H:%M} UTC with Marsad {version}, "
        f"from `{points_file}`.",
        "",
        "Depths in metres, positive down. Difference = Marsad minus reference; relative "
        "difference = difference / reference depth.",
        "",
        "| Point | Longitude | Latitude | Reference depth (m) | Marsad depth (m) "
        "| Difference (m) | Relative difference | Grid (resolution) |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |",
    ]
    for r in rows:
        p = r.point
        cells = [
            _cell(p.name),
            f"{p.longitude:.4f}",
            f"{p.latitude:.4f}",
            _metres(p.depth_m),
            _marsad_depth(r.result),
            _metres(r.difference_m, signed=True),
            _percent(r.relative_difference, signed=True),
            _cell(_grid(r.result)),
        ]
        lines.append("| " + " | ".join(cells) + " |")
    lines += [
        "",
        "## Summary",
        "",
        f"- Control points: {s.points}",
        f"- Compared (sea in the grid): {s.compared}",
        f"- On land in the grid: {s.land}",
        f"- Out of coverage: {s.out_of_coverage}",
        f"- Mean difference (bias): {_metres(s.mean_difference_m, signed=True)} m",
        f"- Mean absolute difference: {_metres(s.mean_abs_difference_m)} m",
        f"- Root mean square difference: {_metres(s.rmse_m)} m",
        f"- Largest absolute difference: {_metres(s.max_abs_difference_m)} m",
        f"- Median absolute relative difference: {_percent(s.median_abs_relative_difference)}",
        "",
    ]
    return "\n".join(lines)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="marsad-check-depths",
        description=(
            "Compare depth_at with the depth control points and write a Markdown report. "
            "Needs the bathymetry loaded with marsad-load-bathymetry."
        ),
    )
    parser.add_argument(
        "--points",
        type=Path,
        default=DEFAULT_POINTS,
        help="GeoJSON control points (default: %(default)s)",
    )
    parser.add_argument("--output", "-o", type=Path, help="write the report here, not stdout")
    return parser


def main(argv: Sequence[str] | None = None, *, now: datetime | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        points = read_control_points(args.points)
    except (OSError, ValueError) as exc:
        print(f"cannot read the control points: {exc}", file=sys.stderr)
        return 2

    try:
        with db.connect(autocommit=True, read_only=True) as conn:
            rows = compare(points, lambda lon, lat: depth_at(lon, lat, conn=conn))
    except DataNotLoadedError as exc:
        print(f"{exc}", file=sys.stderr)
        return 2
    except psycopg.OperationalError as exc:
        print(f"cannot connect to the database: {exc}", file=sys.stderr)
        return 2

    report = render_markdown(
        rows, points_file=args.points.as_posix(), generated=now or datetime.now(UTC)
    )
    if args.output is None:
        sys.stdout.write(report)
    else:
        args.output.write_text(report, encoding="utf-8")
        print(f"Wrote {args.output}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
