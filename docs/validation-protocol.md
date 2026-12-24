# Validation protocol for satellite passes

- **Version:** 2.0
- **Written:** 2026-12-13, before any measurement (OP-37). The measurement itself is OP-38.
- **Changed:** 2026-12-24, version 1.1 before any measurement, once the real plans could be
  read, then 1.2 after the first one, about publication only. Version 2.0, the same day, is for
  the next period. See [Changes](#changes).
- **Rule:** this protocol is fixed before the first run. Any change after a run is a new
  version of this file, with its date and the reason, and results are published for every
  version, including disappointing ones.

## Question

When Marsad says a Sentinel swath covers the demonstration area between `start` and `end`,
how far is that from what the satellite operator planned?

Marsad predicts **geometry** (where the sensor could look), not **acquisition** (what the
operator decided to record). The protocol measures the timing of the geometry, and reports
coverage of the plans separately, so the two are never mixed.

## Reference

The independent reference is the **acquisition plans published by ESA** for Sentinel-1 and
Sentinel-2: KML files listing, for each planned data take, the satellite, the start and stop
times and the ground footprint.

- Sentinel-1: <https://sentinels.copernicus.eu/copernicus/sentinel-1/acquisition-plans>
- Sentinel-2: <https://sentinels.copernicus.eu/copernicus/sentinel-2/acquisition-plans>
- Archives of past plans are published next to them, so the measurement can be replayed.

Why this reference: it comes from the operator's mission planning, not from public orbital
elements, so it does not share Marsad's inputs (CelesTrak GP elements, SGP4) or its swath
model. The plans are published before the acquisitions and can change; the protocol uses
the **last plan published before the start of the period**, and records its file name. When
that plan ends before the period does, the next published plan is used from the end of the
first one. Each moment is read from one plan only.

A secondary check, reported but not used for the pass/fail decision: the names of the
Sentinel-2 images published in the Copernicus catalogue give the real start of their data
take, which is compared with the planned start. It tells whether a difference comes from the
plan or from the prediction.

## Scope

| Item | Value |
| --- | --- |
| Zone | `data/demo/demo_area.geojson` (lon 54 to 60 E, lat 22 to 27 N) |
| Satellites | Sentinel-1C, Sentinel-1D (IW mode); Sentinel-2B, Sentinel-2C (MSI). Sentinel-2A is left out: its extended campaign ends on 2026-12-31 |
| Period | 14 days, starting on the first Monday 00:00 UTC after this version is merged |
| Marsad version | the commit the measurement runs on, recorded with the results |
| Orbital elements | Public GP elements (CelesTrak, or a mirror of the same Space-Track sets) saved once, at most 24 h before the start of the period, and stored with the results |
| Marsad call | `next_passes(zone, satellites, 14, start)` with default options (Sentinel-2 descending passes only) |

## Matching

1. Clip each reference data take footprint to the zone. Keep data takes that intersect it.
   Their time interval over the zone is the time span of the footprint part inside the zone
   (interpolated along the data take, or from the KML segments when they are finer).
2. A predicted pass and a reference data take **match** when they are for the same
   satellite and their time intervals overlap or are less than 120 s apart.
3. Each pass matches at most one data take and the reverse: when several are possible, keep
   the pair with the smallest start-time difference.

### Cut edges

An operator can switch the instrument on or off while the swath is over the zone. The plan
then dates the switch, and Marsad dates the arrival or departure of the swath: the difference
measures the operator's choice, not the prediction.

An edge is **cut** when the data take begins less than 10 s before its first instant over the
zone, or ends less than 10 s after its last one. This reads the plan alone, never the
prediction, so a bad prediction cannot remove itself from the measurement. Cut edges are left
out of the timing metrics and reported in their own table. The pass still counts for recall.

## Metrics

For matched pairs, on the edges that are not cut:

- `Δstart = predicted start - reference start`, `Δend = predicted end - reference end`, in
  seconds, signed.
- Report count, median, 95th percentile and maximum of `|Δstart|` and `|Δend|`, per
  satellite and overall.

For coverage:

- **Recall** = matched reference data takes / all reference data takes over the zone.
  A missed data take means Marsad failed to predict a real opportunity.
- **Unplanned passes** = predicted passes with no reference data take. These are expected
  (the operator does not record every pass, especially Sentinel-1 over open sea) and are
  reported, not counted as errors.

## Acceptance thresholds

The validation passes when all of these hold:

| Metric | Threshold |
| --- | --- |
| Median `|Δstart|` and median `|Δend|`, overall | ≤ 10 s |
| 95th percentile of `|Δstart|` and `|Δend|`, overall | ≤ 30 s |
| Recall, per satellite | ≥ 95 % |
| Uncut starts, and uncut ends, overall | ≥ 10 each, otherwise the timing is not measured and the validation fails |

Why these values: Sentinel ground speed is about 7 km/s, so 10 s is about 70 km along
track, which is still well inside one swath crossing of the area; SGP4 with fresh elements
is expected to be much better than that, and the swath model (`docs/swath-model.md`) adds a
known bias of a few seconds at the Sentinel-1 near edge (issue #9).

## Inputs to save in time

Elements are only published for now, not for a past date. The `Validation inputs` workflow
prints them every Sunday evening, with the Sentinel-2 image names of the 14 days before: copy
the elements to `validation/elements-<period start>.txt` the evening before the period, and the
names to a file for `--images` once it is over.

## Output

`validation/passes-<period start>.csv` with one row per pass or data take (satellite,
predicted start and end, reference start and end, match, deltas), and
`validation/passes-<period start>.md` with the metrics table, the thresholds, pass/fail,
the reference file names, the element epochs, the Marsad commit and the machine. Both are
produced by one command (OP-38); the Markdown report is committed, the CSV file is not.

## Known limits

- Plans can change after publication; the last plan before the period may differ from what
  was recorded. The STAC check shows how often that happened.
- The reference footprint is the operator's, the predicted one is Marsad's simplified
  swath; footprint shape is not compared, only timing over the zone.
- Results hold for this zone and period only.

## Changes

**2.0, 24 December 2026, after the first measurement and before the next period.** The first
measurement failed on the 95th percentile, and its
[error analysis](validation/2026-12-pass-timing.md#error-analysis) gave the reasons for these
changes. They were chosen knowing that result, so version 2.0 only counts for periods that
start after it is merged: the period of 14 to 28 December keeps its verdict, FAIL. Read again
with version 2.0 it would still fail, because of Sentinel-2C.

- **Cut edges** are measured apart.
- **Catalogue check.** The comparison with real Sentinel-2 acquisition times, announced since
  version 1.0, is defined and done by the command (`--images`).
- **Minimum sample** of 10 uncut starts and 10 uncut ends.
- **Unchanged:** the time and recall thresholds, the zone, the satellites and the matching.
  Sentinel-2C stays in, although it was 30 s away from its plan: if that happens again, the
  validation can fail again.

**1.2, 24 December 2026, after the first measurement.** The measurement is unchanged. The CSV
file is no longer committed: ESA's
[terms](https://sentinels.copernicus.eu/web/sentinel/terms-conditions) do not allow material
from its website to be redistributed, and the rows hold planned times. Anyone can produce the
file again with the command of the report.

**1.1, 24 December 2026, before any measurement.** No threshold, metric, zone, satellite or
period changed.

- **Plans that end early.** The last Sentinel-2B plan published before 14 December 2026 stops on
  21 December at 15:00 UTC, so no single plan covers the period. The next plan takes over from
  there. It was published on 16 December, after the start of the period.
- **Source of the elements.** The sets saved in the 24 hours before the period come from public
  mirrors of the Space-Track catalogue (`evals/elements.tle`), not from CelesTrak directly.
- **Reading the plans.** Sentinel-1 plans give footprints as bare rings, which the reader did not
  accept, and footprints that cross the antimeridian were read as covering every longitude. Both
  are fixed in the code.
