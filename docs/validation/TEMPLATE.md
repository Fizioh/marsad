# Validation report: <what was measured>

- Date run: YYYY-MM-DD
- Commit: <full commit SHA>
- Author: <name>
- Status: Draft | Published
- Reproduce with: `<single command>`

## Question

One sentence: which claim does this report test?

## Protocol

Written and committed before any measurement.

- Reference: <independent source> and why it is independent from Marsad
- Area: <bounding box or named zone>
- Period: <start> to <end>
- Satellites / sensors: <list>
- Metric: <definition, unit>
- Acceptance threshold: <value, fixed in advance>

## Data

| Source | Version or access date | Licence |
| --- | --- | --- |
| <source> | <version> | <licence> |

## Results

| Metric | Value | Sample size | Threshold | Pass |
| --- | --- | --- | --- | --- |
| <metric> | TBD | TBD | <threshold> | TBD |

Report the distribution, not only the mean: median, 95th percentile, worst case.

## Error analysis

The largest discrepancies, their cause when known, and the issue opened for
each one. Unexplained cases are listed as unexplained.

## Limitations

What this report does not show (area, period, sensors or conditions not covered).

## Changes since the previous report

<what changed in code, data or protocol, with links>

---

Conventions:
- File name: YYYY-MM-<short-subject>.md
- A disappointing result is published as is.
- Every number comes from a run that the command above reproduces.
- Agents may run the scripts. A human maintainer writes the protocol, reads
  the results and sets the status to Published.
