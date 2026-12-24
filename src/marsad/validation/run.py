"""``marsad-validate-passes``: measure predicted passes against ESA acquisition plans.

Runs docs/validation-protocol.md in one command and writes
``validation/passes-<start>.csv`` and ``validation/passes-<start>.md``::

    marsad-validate-passes --start 2026-12-14 --tle validation/elements-2026-12-14.txt \
        --plans plans/S1C_*.kml plans/S1D_*.kml plans/S2B_*.kml plans/S2C_*.kml

Nothing is downloaded: the plans and the element sets are files, kept with the results so
the measurement can be replayed.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import platform
import subprocess
import sys
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from pathlib import Path
from statistics import median

from shapely.geometry import shape

import marsad
from marsad.orbits.catalog import resolve_satellites
from marsad.orbits.celestrak import TLE, parse_tle
from marsad.orbits.propagation import to_satellite
from marsad.passes import next_passes
from marsad.validation import compare
from marsad.validation.plans import read_plans
from marsad.validation.timing import interval_over_zone

DEFAULT_SATELLITES = ("SENTINEL-1C", "SENTINEL-1D", "SENTINEL-2B", "SENTINEL-2C")
DEFAULT_ZONE = Path("data/demo/demo_area.geojson")
#: Modes kept from the plans: Sentinel-1 Interferometric Wide swath, Sentinel-2 nominal
#: observation. Other modes are counted in the report, not compared.
DEFAULT_MODES = ("IW", "NOBS")


def read_elements(path: Path) -> dict[int, TLE]:
    """Element sets from a file of three-line (name, line 1, line 2) entries."""
    lines = [
        line for line in path.read_text().splitlines() if line.strip() and not line.startswith("#")
    ]
    if len(lines) % 3:
        raise ValueError(f"{path}: expected name, line 1, line 2 for each satellite")
    tles = {}
    for i in range(0, len(lines), 3):
        tle = parse_tle("\n".join(lines[i : i + 3]))
        tles[tle.norad_id] = tle
    return tles


def read_zone(path: Path):
    data = json.loads(path.read_text())
    if data.get("type") == "FeatureCollection":
        data = data["features"][0]
    if data.get("type") == "Feature":
        data = data["geometry"]
    return shape(data)


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _commit() -> str:
    try:
        out = subprocess.run(
            ["git", "describe", "--always", "--dirty", "--abbrev=12"],
            capture_output=True,
            text=True,
            check=True,
            timeout=10,
        )
        return out.stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return "unknown"


@dataclass(frozen=True)
class Measurement:
    start: datetime
    end: datetime
    rows: list[compare.Row]
    overall: compare.Stats
    satellites: list[compare.Stats]
    verdict: compare.Verdict
    plan_files: list[Path]
    elements_file: Path
    epochs: dict[str, datetime]
    takes_by_mode: dict[str, int]
    skipped_takes: int
    catalogue: dict[str, list[float]]


def measure(
    *,
    start: datetime,
    days: float,
    plan_files: Sequence[Path],
    elements_file: Path,
    zone_file: Path = DEFAULT_ZONE,
    satellites: Sequence[str] = DEFAULT_SATELLITES,
    modes: Sequence[str] = DEFAULT_MODES,
    image_names: Sequence[str] = (),
) -> Measurement:
    end = start + timedelta(days=days)
    zone = read_zone(zone_file)
    tles = read_elements(elements_file)
    sats = resolve_satellites(list(satellites), on=start, status_source=None)
    names = {s.name for s in sats}

    takes = read_plans(plan_files)
    takes_by_mode: dict[str, int] = {}
    reference: list[compare.Interval] = []
    skipped = 0
    for take in takes:
        if take.satellite not in names:
            continue
        if take.mode and take.mode not in modes:
            takes_by_mode[take.mode] = takes_by_mode.get(take.mode, 0) + 1
            continue
        if take.stop <= start or take.start >= end:
            continue
        try:
            interval = interval_over_zone(take, zone)
        except ValueError:
            skipped += 1
            continue
        if interval is None or interval[1] <= start or interval[0] >= end:
            continue
        reference.append(
            compare.Interval(
                take.satellite,
                *interval,
                label=take.datatake_id,
                recording_start=take.start,
                recording_end=take.stop,
            )
        )

    passes = next_passes(
        zone,
        [s.name for s in sats],
        days,
        start,
        tle_source=lambda norad_id: tles[norad_id],
        status_source=None,
    )
    predicted = [
        compare.Interval(p.satellite, p.start, p.end, label=p.orbit_direction) for p in passes
    ]
    rows = compare.match(predicted, reference)
    overall = compare.stats(rows, "all")
    by_sat = [compare.stats([r for r in rows if r.satellite == n], n) for n in sorted(names)]
    epochs = {s.name: to_satellite(tles[s.norad_id]).epoch.utc_datetime() for s in sats}
    return Measurement(
        start=start,
        end=end,
        rows=rows,
        overall=overall,
        satellites=by_sat,
        verdict=compare.verdict(overall, by_sat),
        plan_files=list(plan_files),
        elements_file=elements_file,
        epochs=epochs,
        takes_by_mode=takes_by_mode,
        skipped_takes=skipped,
        catalogue=compare.catalogue_offsets(reference, image_names),
    )


def _iso(value: datetime | None) -> str:
    return (
        value.astimezone(UTC).isoformat(timespec="seconds").replace("+00:00", "Z") if value else ""
    )


def _seconds(value: float | None) -> str:
    return "" if value is None else f"{value:.1f}"


def write_csv(m: Measurement, path: Path) -> None:
    with path.open("w", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(
            [
                "satellite",
                "predicted_start",
                "predicted_end",
                "orbit_direction",
                "reference_start",
                "reference_end",
                "datatake_id",
                "match",
                "delta_start_s",
                "delta_end_s",
                "cut_start",
                "cut_end",
            ]
        )
        for row in m.rows:
            p, r = row.predicted, row.reference
            writer.writerow(
                [
                    row.satellite,
                    _iso(p.start if p else None),
                    _iso(p.end if p else None),
                    p.label if p else "",
                    _iso(r.start if r else None),
                    _iso(r.end if r else None),
                    r.label if r else "",
                    "matched" if row.matched else ("unplanned" if r is None else "missed"),
                    _seconds(row.delta_start_s),
                    _seconds(row.delta_end_s),
                    r.cut_start if r else "",
                    r.cut_end if r else "",
                ]
            )


def _summary_cells(summary: tuple[float, float, float] | None) -> list[str]:
    return ["n/a"] * 3 if summary is None else [f"{v:.1f}" for v in summary]


def render_markdown(m: Measurement, csv_name: str) -> str:
    v = m.verdict
    lines = [
        f"# Pass validation, {m.start.date().isoformat()} to {m.end.date().isoformat()}",
        "",
        "Measured with [docs/validation-protocol.md](../docs/validation-protocol.md), "
        f"version 2.0. Rows: `{csv_name}`, written next to this file but not published: it "
        "holds times taken from the ESA plans.",
        "",
        f"**Result: {'PASS' if v.passed else 'FAIL'}**"
        + ("" if v.passed else " (" + "; ".join(v.reasons) + ")"),
        "",
        "## Timing of matched passes (seconds)",
        "",
        "Edges where the recording begins or ends over the area are left out here and given "
        "in the next table.",
        "",
        "| Group | Matched | Planned over zone | Recall | Unplanned passes | Starts | Ends "
        "| Median abs Δstart | P95 abs Δstart | Max abs Δstart "
        "| Median abs Δend | P95 abs Δend | Max abs Δend |",
        "| --- |" + " ---: |" * 12,
    ]
    for s in [*m.satellites, m.overall]:
        recall = "n/a" if s.recall is None else f"{s.recall:.0%}"
        cells = [
            s.name,
            str(s.matched),
            str(s.reference),
            recall,
            str(s.unplanned),
            str(len(s.abs_start)),
            str(len(s.abs_end)),
            *_summary_cells(s.start_summary),
            *_summary_cells(s.end_summary),
        ]
        lines.append("| " + " | ".join(cells) + " |")
    lines += [
        "",
        "## Edges where the recording begins or ends (seconds, not in the verdict)",
        "",
        "| Group | Edges | Median abs Δ | P95 abs Δ | Max abs Δ |",
        "| --- | ---: | ---: | ---: | ---: |",
    ]
    for s in [*m.satellites, m.overall]:
        lines.append(
            "| " + " | ".join([s.name, str(len(s.abs_cut)), *_summary_cells(s.cut_summary)]) + " |"
        )
    if m.catalogue:
        lines += [
            "",
            "## Planned recording start against the catalogue (not in the verdict)",
            "",
            "Sentinel-2 image names give the start of their data take. Positive: later than "
            "planned.",
            "",
            "| Satellite | Data takes with an image | Median Δ | Smallest | Largest |",
            "| --- | ---: | ---: | ---: | ---: |",
        ]
        for name, deltas in sorted(m.catalogue.items()):
            lines.append(
                f"| {name} | {len(deltas)} | {median(deltas):.1f} "
                f"| {min(deltas):.1f} | {max(deltas):.1f} |"
            )
    lines += [
        "",
        "## Thresholds",
        "",
        "| Metric | Threshold |",
        "| --- | --- |",
        f"| Median abs Δstart and abs Δend, overall | ≤ {compare.MEDIAN_MAX_S:g} s |",
        f"| 95th percentile abs Δstart and abs Δend, overall | ≤ {compare.P95_MAX_S:g} s |",
        f"| Recall, per satellite | ≥ {compare.RECALL_MIN:.0%} |",
        f"| Uncut starts, and uncut ends | ≥ {compare.MIN_EDGES} |",
        "",
        "## Configuration",
        "",
        f"- Period: {_iso(m.start)} to {_iso(m.end)}",
        f"- Marsad: {marsad.__version__}, commit `{_commit()}`",
        f"- Machine: {platform.platform()}, Python {platform.python_version()}",
        f"- Elements: `{m.elements_file.name}` (sha256 `{_sha256(m.elements_file)[:16]}`)",
    ]
    for name, epoch in sorted(m.epochs.items()):
        lines.append(f"  - {name}: epoch {_iso(epoch)}")
    lines.append("- Plans:")
    for path in m.plan_files:
        lines.append(f"  - `{path.name}` (sha256 `{_sha256(path)[:16]}`)")
    if m.takes_by_mode:
        other = ", ".join(f"{k}: {n}" for k, n in sorted(m.takes_by_mode.items()))
        lines.append(f"- Data takes in other modes, not compared: {other}")
    if m.skipped_takes:
        lines.append(f"- Data takes skipped (unreadable footprint): {m.skipped_takes}")
    lines += [
        "",
        "The reference time over the zone is derived from each data take's footprint "
        "(see `marsad.validation.timing`); on synthetic data takes the method agrees "
        "with the pass search within 5 s.",
        "",
    ]
    return "\n".join(lines)


def _start(value: str) -> datetime:
    day = date.fromisoformat(value)
    return datetime.combine(day, time(0, 0), tzinfo=UTC)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="marsad-validate-passes",
        description="Compare predicted passes with ESA acquisition plans (KML).",
    )
    parser.add_argument("--start", required=True, type=_start, help="first day, UTC (YYYY-MM-DD)")
    parser.add_argument("--days", type=float, default=14.0, help="length of the period")
    parser.add_argument("--plans", required=True, nargs="+", type=Path, help="KML plan files")
    parser.add_argument("--tle", required=True, type=Path, help="three-line element sets file")
    parser.add_argument("--zone", type=Path, default=DEFAULT_ZONE, help="GeoJSON zone")
    parser.add_argument(
        "--satellites", nargs="+", default=list(DEFAULT_SATELLITES), help="satellite names"
    )
    parser.add_argument(
        "--images", type=Path, help="Sentinel-2 image names of the period, one per line"
    )
    parser.add_argument("--out", type=Path, default=Path("validation"), help="output folder")
    args = parser.parse_args(argv)

    result = measure(
        start=args.start,
        days=args.days,
        plan_files=args.plans,
        elements_file=args.tle,
        zone_file=args.zone,
        satellites=args.satellites,
        image_names=args.images.read_text().split() if args.images else (),
    )
    args.out.mkdir(parents=True, exist_ok=True)
    stem = f"passes-{args.start.date().isoformat()}"
    csv_path = args.out / f"{stem}.csv"
    md_path = args.out / f"{stem}.md"
    write_csv(result, csv_path)
    md_path.write_text(render_markdown(result, csv_path.name))
    print(f"{'PASS' if result.verdict.passed else 'FAIL'}: wrote {csv_path} and {md_path}")
    for reason in result.verdict.reasons:
        print(f"  {reason}", file=sys.stderr)
    return 0 if result.verdict.passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
