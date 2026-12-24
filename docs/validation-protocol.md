# Validation protocol for satellite passes

- **Version:** 1.2
- **Written:** 2026-12-13, before any measurement (OP-37). The measurement itself is OP-38.
- **Changed:** 2026-12-24, version 1.1 before any measurement, once the real plans could be
  read, then 1.2 after the first one, about publication only. See [Changes](#changes).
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

A secondary check, reported but not used for the pass/fail decision: acquisition times of
images actually published in the Copernicus catalogue over the same period (STAC, OP-51).

## Scope

| Item | Value |
| --- | --- |
| Zone | `data/demo/demo_area.geojson` (lon 54 to 60 E, lat 22 to 27 N) |
| Satellites | Sentinel-1C, Sentinel-1D (IW mode); Sentinel-2B, Sentinel-2C (MSI). Sentinel-2A is left out: its extended campaign ends on 2026-12-31 |
| Period | 14 days, starting on the first Monday 00:00 UTC after the measurement script is merged |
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

## Metrics

For matched pairs:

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

Why these values: Sentinel ground speed is about 7 km/s, so 10 s is about 70 km along
track, which is still well inside one swath crossing of the area; SGP4 with fresh elements
is expected to be much better than that, and the swath model (`docs/swath-model.md`) adds a
known bias of a few seconds at the Sentinel-1 near edge (issue #9).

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
