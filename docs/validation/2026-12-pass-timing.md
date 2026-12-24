# Validation report: timing of Sentinel passes against the ESA acquisition plans

- Date run: 2026-12-24
- Commit: `0840cf7a1148` (branch of the pull request that added this report); same rows as the first run, at `f7a8174813ca`
- Author: Benosmane Yassine, run by a coding agent
- Status: Published
- Reproduce with: the command under [Data](#data)

**Result: FAIL.** Every planned data take over the area was predicted, and the median
difference is under the 10 s threshold, but the 95th percentile is 32.8 s for a threshold of
30 s.

## Question

When Marsad says a Sentinel swath covers the demonstration area between two times, how far is
that from what ESA planned?

## Protocol

[validation-protocol.md](../validation-protocol.md), version 1.1, committed before the first
measurement, with the thresholds of version 1.0. Version 1.2 only stops publishing the CSV file.

- Reference: ESA acquisition plans, which come from mission planning and share none of
  Marsad's inputs
- Area: the demonstration area (54 to 60° E, 22 to 27° N)
- Period: 14 to 28 December 2026 (UTC). The plans cover it whole, so the last days are
  compared with what is planned, not with what was done
- Satellites: Sentinel-1C, 1D, 2B and 2C

## Data

| Source | Version or access date | Licence |
| --- | --- | --- |
| Sentinel-1 and Sentinel-2 acquisition plans, ESA | 5 files, downloaded on 2026-12-24; names and checksums in the [raw report](../../validation/passes-2026-12-14.md) | ESA website terms: non-commercial use, no redistribution. Source: European Space Agency - ESA |
| Orbital elements, Space-Track sets from public mirrors | saved on 2026-12-13, epochs 10 to 13 December: [elements-2026-12-14.txt](../../validation/elements-2026-12-14.txt) | see [DATA_LICENSES.md](../../DATA_LICENSES.md) |

The per-pass rows hold planned times, so they are not published: the command writes them.

Download the five files named in the raw report from the
[Sentinel-1](https://sentinels.copernicus.eu/copernicus/sentinel-1/acquisition-plans) and
[Sentinel-2](https://sentinels.copernicus.eu/copernicus/sentinel-2/acquisition-plans) pages
into `plans/`, keep their names, then:

```bash
marsad-validate-passes --start 2026-12-14 --days 14 \
    --tle validation/elements-2026-12-14.txt --plans plans/*.kml
```

## Results

| Metric | Value | Sample size | Threshold | Pass |
| --- | --- | --- | --- | --- |
| Median start difference | 4.6 s | 31 passes | 10 s | yes |
| Median end difference | 7.6 s | 31 passes | 10 s | yes |
| 95th percentile, start | 32.8 s | 31 passes | 30 s | **no** |
| 95th percentile, end | 31.0 s | 31 passes | 30 s | **no** |
| Worst case, start and end | 35.6 s and 32.3 s | 31 passes | none | |
| Recall, each of the four satellites | 100 % | 9, 11, 5 and 6 data takes | 95 % | yes |

Three more predicted passes, all Sentinel-1, have no data take in the plans. The protocol
reports them without counting them as errors.

## Error analysis

Done after the result was known. It explains the differences; **it does not change the
verdict**.

**Sentinel-2C is about 30 s early on every pass** (-26.7 to -32.5 s, median -29.4 s). Two
observations point to the plan rather than to the prediction:

- Sentinel-2B and 2C fly the same tracks five days apart. Of the 873 data takes of the
  Sentinel-2C plan, 707 start within 40 s of a Sentinel-2B one five days before or after, and
  519 of those start exactly 30.000 s later than it.
- In the Copernicus catalogue, the names of the images give the real start of their data take.
  All five Sentinel-2C data takes with an image over the area between 13 and 23 December began
  22 to 28 s *before* their planned start (median 24.7 s). The six Sentinel-2B ones, between 11
  and 22 December, began 3 to 13 s *after* it (median 8.9 s).

So Sentinel-2C really flies ahead of its plan, by about what Marsad predicts. Why the plan would
carry such an offset is unknown. Fresher elements (21 December) move the Sentinel-2C predictions
by only 2 to 4 s, so old elements are not the cause. (Updated on 24 December 2026: the first
version of this report had looked at three images.)

**Sentinel-1 often starts or stops recording inside the area.** The plan then gives the time
the radar is switched on or off, while Marsad gives the time the swath reaches or leaves the
area. Leaving out Sentinel-2C, and calling an edge "cut" when the data take begins or ends less
than 10 s from it:

| Edges, without Sentinel-2C | Count | Median | 95th percentile | Largest |
| --- | ---: | ---: | ---: | ---: |
| Data take continues beyond the area | 28 | 4.0 s | 7.2 s | 7.6 s |
| Data take begins or ends there | 22 | 19.2 s | 33.1 s | 35.6 s |

**What remains** is a small bias: on the 28 uncut edges, Marsad is a median of 4 s late. It is
of the order of the 5 s the method itself adds, and its cause is not established.

## Limitations

- One area, 14 days, four satellites, 31 passes.
- Landsat, NISAR and VIIRS are not covered.
- The planned time over the area is derived from the footprint of the data take, not given by
  ESA.
- The Sentinel-2B plan used from 21 December was published on 16 December, after the start of
  the period.
- The elements come from mirrors, and the Sentinel-2C set was three days old at the start.

## Changes since the previous report

First report. A next version of the protocol should compare only the edges where the data take
continues beyond the area, and use catalogue acquisition times next to the plans. It has to be
written before a new period is measured.
