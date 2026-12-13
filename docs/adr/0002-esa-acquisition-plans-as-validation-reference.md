# ADR-0002: Validate pass predictions against ESA acquisition plans

- Status: Accepted
- Date: 2026-12-13
- Deciders: Yassine Benosmane

## Context

`next_passes` predicts when Sentinel-1 and Sentinel-2 will be able to image a
given area. Until these predictions are checked against an independent source,
the README has to say that results are unverified.

Marsad computes passes from public orbital elements with an SGP4 propagator.
The reference must be public, machine-readable and independent of that
computation.

## Decision

We will use the acquisition plans published by ESA for Sentinel-1 and
Sentinel-2 as the reference for predicted passes, for two reasons:

- Independence. Another pass predictor would start from the same orbital
  elements and the same propagation model as Marsad: it would validate our
  code, not our result. The acquisition plans come from mission planning,
  not from our computation.
- Public and replayable. The plans are published as KML files that show the
  footprint of the planned data takes. Past plans stay available (Sentinel-2
  back to November 2015, Sentinel-1 as yearly archives), so a validation can
  be re-run on a past period by anyone.

## Alternatives considered

| Option | Why it was not chosen |
| --- | --- |
| Another SGP4-based pass predictor | Same orbital elements and same model as Marsad: it checks the code, not the result |

## Consequences

- Positive: the validation can be reproduced by anyone from public data.
- Negative: limited to the Sentinel missions. Plans are revised after
  publication and each file covers a limited period (about 20 days for
  Sentinel-1, 10 to 15 days of planning for Sentinel-2), so every validation
  report must record the plan files used and their retrieval date.

## Evidence

- Validation against ESA acquisition plans:
  https://github.com/Fizioh/marsad/pull/28
- Sentinel-1 acquisition plans:
  https://sentinels.copernicus.eu/copernicus/sentinel-1/acquisition-plans
- Sentinel-1 acquisition plans archive:
  https://sentinels.copernicus.eu/copernicus/sentinel-1/acquisition-plans-archive
- Sentinel-2 acquisition plans:
  https://sentinels.copernicus.eu/copernicus/sentinel-2/acquisition-plans
- Sentinel-2 acquisition plans archive:
  https://sentinels.copernicus.eu/copernicus/sentinel-2/acquisition-plans/archive
