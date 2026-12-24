"""Match predicted passes with planned data takes and compute the protocol metrics."""

from __future__ import annotations

import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime

import numpy as np

#: Largest gap between a predicted pass and a data take that still matches (protocol).
MATCH_GAP_S = 120.0

#: A data take that begins (or ends) this close to its first (or last) instant over the
#: zone is cut there: its edge dates the recording, not the arrival of the swath (protocol
#: 2.0, Cut edges).
CUT_EDGE_S = 10.0

#: Acceptance thresholds of docs/validation-protocol.md, unchanged since version 1.0.
MEDIAN_MAX_S = 10.0
P95_MAX_S = 30.0
RECALL_MIN = 0.95
#: Uncut starts, and uncut ends, needed for a verdict (protocol 2.0).
MIN_EDGES = 10


@dataclass(frozen=True)
class Interval:
    """A predicted pass or a planned data take over the zone."""

    satellite: str
    start: datetime
    end: datetime
    label: str = ""  # data take id, or orbit direction for a predicted pass
    recording_start: datetime | None = None  # of the whole data take, for a planned one
    recording_end: datetime | None = None

    @property
    def cut_start(self) -> bool:
        """True when the recording begins inside the zone, or just before it."""
        begin = self.recording_start
        return begin is not None and (self.start - begin).total_seconds() < CUT_EDGE_S

    @property
    def cut_end(self) -> bool:
        """True when the recording ends inside the zone, or just after it."""
        stop = self.recording_end
        return stop is not None and (stop - self.end).total_seconds() < CUT_EDGE_S


@dataclass(frozen=True)
class Row:
    """One line of the results: a matched pair, a missed data take or an unplanned pass."""

    satellite: str
    predicted: Interval | None
    reference: Interval | None

    @property
    def matched(self) -> bool:
        return self.predicted is not None and self.reference is not None

    @property
    def delta_start_s(self) -> float | None:
        if not self.matched:
            return None
        return (self.predicted.start - self.reference.start).total_seconds()  # type: ignore[union-attr]

    @property
    def delta_end_s(self) -> float | None:
        if not self.matched:
            return None
        return (self.predicted.end - self.reference.end).total_seconds()  # type: ignore[union-attr]

    @property
    def sort_key(self) -> tuple[datetime, str]:
        item = self.reference or self.predicted
        assert item is not None
        return (item.start, self.satellite)


def gap_s(a: Interval, b: Interval) -> float:
    """Seconds between two intervals; 0 when they overlap."""
    return max(0.0, (b.start - a.end).total_seconds(), (a.start - b.end).total_seconds())


def match(predicted: Iterable[Interval], reference: Iterable[Interval]) -> list[Row]:
    """Pair passes and data takes of the same satellite less than 120 s apart.

    Each pass matches at most one data take and the reverse; among the possible pairs the
    one with the smallest start-time difference is kept first (protocol, Matching).
    """
    predicted, reference = list(predicted), list(reference)
    candidates = sorted(
        (
            abs((p.start - r.start).total_seconds()),
            i,
            j,
        )
        for i, p in enumerate(predicted)
        for j, r in enumerate(reference)
        if p.satellite == r.satellite and gap_s(p, r) <= MATCH_GAP_S
    )
    used_p: set[int] = set()
    used_r: set[int] = set()
    rows = []
    for _, i, j in candidates:
        if i in used_p or j in used_r:
            continue
        used_p.add(i)
        used_r.add(j)
        rows.append(Row(predicted[i].satellite, predicted[i], reference[j]))
    rows += [Row(p.satellite, p, None) for i, p in enumerate(predicted) if i not in used_p]
    rows += [Row(r.satellite, None, r) for j, r in enumerate(reference) if j not in used_r]
    return sorted(rows, key=lambda row: row.sort_key)


@dataclass(frozen=True)
class Stats:
    """Absolute time differences of matched pairs, and coverage, for one group.

    ``abs_start`` and ``abs_end`` hold the uncut edges, which the verdict uses; the edges
    where the recording begins or ends are in ``abs_cut``.
    """

    name: str
    matched: int
    reference: int
    unplanned: int
    abs_start: Sequence[float] = field(repr=False)
    abs_end: Sequence[float] = field(repr=False)
    abs_cut: Sequence[float] = field(repr=False, default=())

    @property
    def recall(self) -> float | None:
        return self.matched / self.reference if self.reference else None

    @staticmethod
    def _summary(values: Sequence[float]) -> tuple[float, float, float] | None:
        if not values:
            return None
        array = np.asarray(values, dtype=float)
        return (
            float(np.median(array)),
            float(np.percentile(array, 95)),
            float(array.max()),
        )

    @property
    def start_summary(self) -> tuple[float, float, float] | None:
        """Median, 95th percentile and maximum of ``|Δstart|``."""
        return self._summary(self.abs_start)

    @property
    def end_summary(self) -> tuple[float, float, float] | None:
        """Median, 95th percentile and maximum of ``|Δend|``."""
        return self._summary(self.abs_end)

    @property
    def cut_summary(self) -> tuple[float, float, float] | None:
        """Median, 95th percentile and maximum over the cut edges, reported only."""
        return self._summary(self.abs_cut)


def stats(rows: Sequence[Row], name: str) -> Stats:
    pairs = [r for r in rows if r.matched]
    starts = [(r.reference.cut_start, abs(r.delta_start_s)) for r in pairs]  # type: ignore[union-attr, arg-type]
    ends = [(r.reference.cut_end, abs(r.delta_end_s)) for r in pairs]  # type: ignore[union-attr, arg-type]
    return Stats(
        name=name,
        matched=len(pairs),
        reference=sum(1 for r in rows if r.reference is not None),
        unplanned=sum(1 for r in rows if r.reference is None),
        abs_start=[delta for cut, delta in starts if not cut],
        abs_end=[delta for cut, delta in ends if not cut],
        abs_cut=[delta for cut, delta in starts + ends if cut],
    )


#: Sentinel-2 product name: satellite, then the start of the data take (sensing time).
_S2_NAME = re.compile(r"^S2([A-D])_MSI\w+?_(\d{8}T\d{6})_")


def catalogue_offsets(
    reference: Iterable[Interval], image_names: Iterable[str]
) -> dict[str, list[float]]:
    """Real minus planned start of the Sentinel-2 data takes that have an image, by satellite.

    A data take has many images with the same start in their names: it counts once. An image
    more than 120 s from every planned start is left out.
    """
    starts = {
        (f"SENTINEL-2{m[1]}", datetime.strptime(m[2], "%Y%m%dT%H%M%S").replace(tzinfo=UTC))
        for m in map(_S2_NAME.match, image_names)
        if m
    }
    planned = {(r.satellite, r.recording_start) for r in reference if r.recording_start}
    offsets: dict[str, list[float]] = {}
    for satellite, start in sorted(starts):
        deltas = [(start - p).total_seconds() for s, p in planned if s == satellite]
        nearest = min(deltas, key=abs, default=None)
        if nearest is not None and abs(nearest) <= MATCH_GAP_S:
            offsets.setdefault(satellite, []).append(nearest)
    return offsets


def per_satellite(rows: Sequence[Row]) -> list[Stats]:
    names = sorted({r.satellite for r in rows})
    return [stats([r for r in rows if r.satellite == n], n) for n in names]


@dataclass(frozen=True)
class Verdict:
    passed: bool
    reasons: list[str]


def verdict(overall: Stats, satellites: Sequence[Stats]) -> Verdict:
    """Apply the acceptance thresholds; every failed rule is listed."""
    reasons = []
    start, end = overall.start_summary, overall.end_summary
    edges = min(len(overall.abs_start), len(overall.abs_end))
    if edges < MIN_EDGES:
        reasons.append(f"fewer than {MIN_EDGES} uncut starts or ends: timing not measured")
    if start is not None and end is not None:
        if max(start[0], end[0]) > MEDIAN_MAX_S:
            reasons.append(f"median |Δ| above {MEDIAN_MAX_S:g} s")
        if max(start[1], end[1]) > P95_MAX_S:
            reasons.append(f"95th percentile |Δ| above {P95_MAX_S:g} s")
    for sat in satellites:
        if sat.reference == 0:
            reasons.append(f"{sat.name}: no data take in the plans over the zone")
        elif (sat.recall or 0.0) < RECALL_MIN:
            reasons.append(f"{sat.name}: recall below {RECALL_MIN:.0%}")
    return Verdict(passed=not reasons, reasons=reasons)
