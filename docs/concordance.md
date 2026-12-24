# Concordance between predicted passes and published images

Marsad predicts when a Sentinel or Landsat swath *can* see a sea area. The Copernicus Data
Space catalogue (Sentinel) and the USGS LandsatLook catalogue (Landsat) list the images that were *actually* acquired and published. Comparing the two
over a past period checks the predictions against an independent, public reference.

## Method

`marsad-check-concordance` (code in `src/marsad/validation/concordance.py` and
`src/marsad/acquisitions.py`) does the following over the demonstration area
(54-60 E, 22-27 N):

1. Predicts the passes of Sentinel-1, Sentinel-2 and Landsat 8/9 over the last 30 days with
   the current CelesTrak elements, exactly as `next_passes` does (Sentinel-2 and Landsat
   night-time ascending passes are left out, since the optical sensors do not acquire then).
   NISAR is checked too; its frames are published more than a month late, so its passes
   of the last 45 days are counted as too recent. `--satellites` narrows the check, e.g.
   `--satellites landsat`.
2. Searches the catalogues for every Sentinel-1 GRD, Sentinel-2 L2A and Landsat Collection 2
   level 2 image over the area in the same period (one search per catalogue, up to 1,000
   images each).
3. Pairs each pass with the images of the **same satellite** taken during it: from 2 minutes
   before the pass to 2 minutes after it for Sentinel-1 and Landsat, whose items carry the
   scene times;
   from 60 minutes before for Sentinel-2, whose tiles carry the start time of the whole
   datatake (less than one orbit, so another pass of the same satellite cannot match).
4. Counts, the other way round, the catalogue images that no predicted pass accounts for.

The two directions do not mean the same thing:

- **A pass without image** is not necessarily a wrong prediction. Sentinel-1 only acquires
  along its observation plan, and a Sentinel-2 satellite can be switched off or tasked
  elsewhere. Passes of the last 48 hours are counted apart, as their images may not be
  published yet.
- **An image without pass** would be a missed or mistimed prediction. This is the stronger
  test of the orbit and swath models, especially for Sentinel-1, matched within 2 minutes.

Limits: the Sentinel-2 window is wide (60 minutes), so for Sentinel-2 the check confirms the
pass and its day, not its time to the minute; the time accuracy itself is the subject of the
protocol in [validation-protocol.md](validation-protocol.md), against ESA acquisition plans.
The orbital elements are those of the day of the check, used backwards over 30 days.

## Reproduce

```bash
pip install -e .
marsad-check-concordance --days 30 --output concordance.md
```

The Live data check workflow runs the same command every Monday and prints the report in its
summary.

## Results of 21 December 2026

First weekly run with all five families (Live data check, run
[50800851414](https://github.com/Fizioh/marsad/actions/runs/50800851414), commit 8617348).
Period: 2026-11-21 12:30 to 2026-12-21 12:30 UTC, demonstration area.

**256 of 276 predicted passes (93 %) produced at least one image; 16 of 1146 catalogue images
are not accounted for by a predicted pass.** The total is dominated by VIIRS, which records
continuously: read the rates per satellite.

| Satellite | Passes checked | With image | Without image | Rate | Too recent |
| --- | ---: | ---: | ---: | ---: | ---: |
| LANDSAT-8 | 10 | 6 | 4 | 60 % | 1 |
| LANDSAT-9 | 10 | 8 | 2 | 80 % | 1 |
| NISAR | 0 | 0 | 0 | n/a | 21 |
| NOAA-20 | 84 | 82 | 2 | 98 % | 6 |
| NOAA-21 | 87 | 87 | 0 | 100 % | 3 |
| SENTINEL-1C | 25 | 21 | 4 | 84 % | 1 |
| SENTINEL-1D | 24 | 21 | 3 | 88 % | 0 |
| SENTINEL-2A | 12 | 7 | 5 | 58 % | 0 |
| SENTINEL-2B | 12 | 12 | 0 | 100 % | 0 |
| SENTINEL-2C | 12 | 12 | 0 | 100 % | 0 |

- All 16 unexplained images are NOAA-20 granules. The catalogue's VIIRS footprints are
  generous ([swath-model.md](swath-model.md)), which probably explains them; it was not
  checked granule by granule.
- No Sentinel or Landsat image is unexplained.
- The period overlaps the run of 13 December by 22 days, so the two are not independent.

## NISAR, September 2026

NISAR frames are published more than a month late, so the live data check also runs the
concordance over September 2026, with the elements of the day: 22 of 23 predicted passes
over the demonstration area have at least one frame (106 frames in all), and none of the
106 frames is missed by a prediction. The pass without frame (1 September, 15:10 UTC,
descending) is at the edge of the area.

## Landsat, results of 14 December 2026

First run with Landsat 8 and 9 (live data check of the pull request that added them).
Period: 2026-11-14 21:16 to 2026-12-14 21:16 UTC, demonstration area.

| Satellite | Passes checked | With image | Without image | Too recent |
| --- | ---: | ---: | ---: | ---: |
| LANDSAT-8 | 10 | 8 | 2 | 1 |
| LANDSAT-9 | 10 | 8 | 2 | 1 |

- Every one of the 919 catalogue images of the period (Sentinel and Landsat) is accounted
  for by a predicted pass: none is unexplained.
- Each Landsat pass with an image has 5 scenes (WRS-2 rows 41 to 45), matched within
  2 minutes.
- The 4 published-age passes without image all start at about 06:22 UTC with a maximum
  elevation of 53°: the eastern edge of the area, over the open Arabian Sea. Landsat
  acquires land and coastal waters, not the open ocean, so this is the acquisition plan,
  not a prediction error. **Limit:** a Landsat pass over open sea far from any coast usually
  has no image.

## Results of 13 December 2026

Period: 2026-11-13 20:31 to 2026-12-13 20:31 UTC, zone: demonstration area (54-60 E, 22-27 N), checked on 2026-12-13 20:31 UTC.

**71 of 85 predicted passes (84 %) produced at least one image; 0 of 838 catalogue images are not accounted for by a predicted pass.**

| Satellite | Passes checked | With image | Without image | Rate | Too recent |
| --- | ---: | ---: | ---: | ---: | ---: |
| SENTINEL-1C | 24 | 18 | 6 | 75 % | 1 |
| SENTINEL-1D | 25 | 23 | 2 | 92 % | 0 |
| SENTINEL-2A | 12 | 6 | 6 | 50 % | 0 |
| SENTINEL-2B | 12 | 12 | 0 | 100 % | 0 |
| SENTINEL-2C | 12 | 12 | 0 | 100 % | 0 |

| Pass start (UTC) | Satellite | Direction | Max elevation | Status | Images |
| --- | --- | --- | ---: | --- | ---: |
| 2026-11-14 02:14:29 | SENTINEL-1D | descending | 64° | image found | 4 |
| 2026-11-14 13:59:38 | SENTINEL-1C | ascending | 84° | no image | 0 |
| 2026-11-15 02:06:07 | SENTINEL-1C | descending | 50° | image found | 2 |
| 2026-11-15 06:51:51 | SENTINEL-2B | descending | 80° | image found | 26 |
| 2026-11-15 07:01:54 | SENTINEL-2A | descending | 80° | image found | 29 |
| 2026-11-16 01:58:04 | SENTINEL-1D | descending | 39° | image found | 4 |
| 2026-11-16 07:12:00 | SENTINEL-2C | descending | 62° | image found | 20 |
| 2026-11-16 14:31:41 | SENTINEL-1D | ascending | 33° | image found | 4 |
| 2026-11-17 01:50:27 | SENTINEL-1C | descending | 31° | no image | 0 |
| 2026-11-17 06:41:57 | SENTINEL-2C | descending | 62° | image found | 15 |
| 2026-11-17 14:23:18 | SENTINEL-1C | ascending | 42° | image found | 2 |
| 2026-11-18 07:01:56 | SENTINEL-2B | descending | 80° | image found | 29 |
| 2026-11-18 07:12:00 | SENTINEL-2A | descending | 62° | no image | 0 |
| 2026-11-18 14:15:14 | SENTINEL-1D | ascending | 53° | image found | 4 |
| 2026-11-19 02:22:43 | SENTINEL-1D | descending | 81° | image found | 3 |
| 2026-11-19 06:41:58 | SENTINEL-2A | descending | 61° | no image | 0 |
| 2026-11-19 14:06:53 | SENTINEL-1C | ascending | 67° | image found | 2 |
| 2026-11-20 02:14:19 | SENTINEL-1C | descending | 64° | image found | 3 |
| 2026-11-20 06:51:54 | SENTINEL-2C | descending | 80° | image found | 26 |
| 2026-11-20 13:59:48 | SENTINEL-1D | ascending | 84° | image found | 3 |
| 2026-11-21 02:06:15 | SENTINEL-1D | descending | 50° | image found | 3 |
| 2026-11-21 07:12:01 | SENTINEL-2B | descending | 62° | image found | 20 |
| 2026-11-22 01:57:53 | SENTINEL-1C | descending | 39° | image found | 2 |
| 2026-11-22 06:41:59 | SENTINEL-2B | descending | 62° | image found | 15 |
| 2026-11-22 06:51:56 | SENTINEL-2A | descending | 80° | image found | 26 |
| 2026-11-22 14:31:30 | SENTINEL-1C | ascending | 33° | image found | 2 |
| 2026-11-23 01:50:37 | SENTINEL-1D | descending | 31° | no image | 0 |
| 2026-11-23 07:01:57 | SENTINEL-2C | descending | 80° | image found | 29 |
| 2026-11-23 14:23:27 | SENTINEL-1D | ascending | 42° | image found | 4 |
| 2026-11-24 14:15:02 | SENTINEL-1C | ascending | 53° | image found | 3 |
| 2026-11-25 02:22:31 | SENTINEL-1C | descending | 81° | image found | 3 |
| 2026-11-25 06:51:56 | SENTINEL-2B | descending | 80° | image found | 26 |
| 2026-11-25 07:01:59 | SENTINEL-2A | descending | 80° | no image | 0 |
| 2026-11-25 14:07:03 | SENTINEL-1D | ascending | 67° | image found | 4 |
| 2026-11-26 02:14:29 | SENTINEL-1D | descending | 64° | image found | 4 |
| 2026-11-26 07:12:01 | SENTINEL-2C | descending | 62° | image found | 20 |
| 2026-11-26 13:59:35 | SENTINEL-1C | ascending | 84° | no image | 0 |
| 2026-11-27 02:06:03 | SENTINEL-1C | descending | 50° | image found | 2 |
| 2026-11-27 06:41:59 | SENTINEL-2C | descending | 62° | image found | 18 |
| 2026-11-28 01:58:04 | SENTINEL-1D | descending | 39° | image found | 4 |
| 2026-11-28 07:01:59 | SENTINEL-2B | descending | 80° | image found | 29 |
| 2026-11-28 07:12:04 | SENTINEL-2A | descending | 62° | image found | 20 |
| 2026-11-28 14:31:41 | SENTINEL-1D | ascending | 33° | image found | 4 |
| 2026-11-29 01:50:24 | SENTINEL-1C | descending | 31° | no image | 0 |
| 2026-11-29 06:42:02 | SENTINEL-2A | descending | 62° | image found | 15 |
| 2026-11-29 14:23:15 | SENTINEL-1C | ascending | 42° | image found | 2 |
| 2026-11-30 06:51:54 | SENTINEL-2C | descending | 80° | image found | 26 |
| 2026-11-30 14:15:13 | SENTINEL-1D | ascending | 53° | image found | 4 |
| 2026-12-01 02:22:42 | SENTINEL-1D | descending | 81° | image found | 3 |
| 2026-12-01 07:12:04 | SENTINEL-2B | descending | 62° | image found | 26 |
| 2026-12-01 14:06:50 | SENTINEL-1C | ascending | 67° | image found | 2 |
| 2026-12-02 02:14:16 | SENTINEL-1C | descending | 64° | image found | 3 |
| 2026-12-02 06:42:01 | SENTINEL-2B | descending | 62° | image found | 15 |
| 2026-12-02 06:51:58 | SENTINEL-2A | descending | 80° | no image | 0 |
| 2026-12-02 13:59:47 | SENTINEL-1D | ascending | 84° | image found | 3 |
| 2026-12-03 02:06:14 | SENTINEL-1D | descending | 50° | image found | 3 |
| 2026-12-03 07:01:57 | SENTINEL-2C | descending | 80° | image found | 29 |
| 2026-12-04 01:57:50 | SENTINEL-1C | descending | 39° | image found | 2 |
| 2026-12-04 14:31:28 | SENTINEL-1C | ascending | 33° | image found | 2 |
| 2026-12-05 01:50:37 | SENTINEL-1D | descending | 31° | no image | 0 |
| 2026-12-05 06:51:57 | SENTINEL-2B | descending | 80° | image found | 29 |
| 2026-12-05 07:02:00 | SENTINEL-2A | descending | 80° | image found | 29 |
| 2026-12-05 14:23:27 | SENTINEL-1D | ascending | 42° | image found | 4 |
| 2026-12-06 07:12:01 | SENTINEL-2C | descending | 62° | image found | 20 |
| 2026-12-06 14:15:00 | SENTINEL-1C | ascending | 53° | image found | 3 |
| 2026-12-07 02:22:29 | SENTINEL-1C | descending | 81° | image found | 3 |
| 2026-12-07 06:41:58 | SENTINEL-2C | descending | 62° | image found | 15 |
| 2026-12-07 14:07:02 | SENTINEL-1D | ascending | 67° | image found | 4 |
| 2026-12-08 02:14:28 | SENTINEL-1D | descending | 64° | image found | 4 |
| 2026-12-08 07:02:00 | SENTINEL-2B | descending | 80° | image found | 36 |
| 2026-12-08 07:12:04 | SENTINEL-2A | descending | 62° | no image | 0 |
| 2026-12-08 13:59:34 | SENTINEL-1C | ascending | 84° | no image | 0 |
| 2026-12-09 02:06:01 | SENTINEL-1C | descending | 50° | image found | 2 |
| 2026-12-09 06:42:01 | SENTINEL-2A | descending | 62° | no image | 0 |
| 2026-12-10 01:58:03 | SENTINEL-1D | descending | 39° | image found | 4 |
| 2026-12-10 06:51:54 | SENTINEL-2C | descending | 80° | image found | 26 |
| 2026-12-10 14:31:40 | SENTINEL-1D | ascending | 33° | image found | 4 |
| 2026-12-11 01:50:23 | SENTINEL-1C | descending | 31° | no image | 0 |
| 2026-12-11 07:12:04 | SENTINEL-2B | descending | 62° | image found | 23 |
| 2026-12-11 14:23:14 | SENTINEL-1C | ascending | 42° | image found | 2 |
| 2026-12-12 06:42:01 | SENTINEL-2B | descending | 62° | image found | 19 |
| 2026-12-12 06:51:56 | SENTINEL-2A | descending | 80° | image found | 26 |
| 2026-12-12 14:15:13 | SENTINEL-1D | ascending | 53° | image found | 4 |
| 2026-12-13 02:22:41 | SENTINEL-1D | descending | 81° | image found | 3 |
| 2026-12-13 07:01:56 | SENTINEL-2C | descending | 80° | image found | 29 |
| 2026-12-13 14:06:49 | SENTINEL-1C | ascending | 67° | not yet published | 0 |

Reading: **every one of the 838 images published over the area in 30 days falls within a
predicted pass of its satellite**, so no acquisition was missed by the predictions. On the
other side, 84 % of the predicted passes produced at least one image. The passes without
image are mostly Sentinel-1C (6 of 24, consistent with an observation plan that does not
cover every pass) and Sentinel-2A (6 of 12; Sentinel-2A has been acquiring less since
Sentinel-2C took over its place in the constellation in 2025, **not verified** against an
ESA statement).
