# Satellites and orbital elements

Marsad predicts passes of the Copernicus Sentinel-1 and Sentinel-2 satellites from
public orbital elements published by [CelesTrak](https://celestrak.org).

## Supported satellites (checked in December 2026)

| Name | NORAD id | Sensor model | Last day of operations | Status |
| --- | --- | --- | --- | --- |
| SENTINEL-1A | 39634 | `s1-iw` | 2026-06-30 | End of operations on 30 June 2026 |
| SENTINEL-1C | 62261 | `s1-iw` | | Operational (launched December 2024) |
| SENTINEL-1D | 66315 | `s1-iw` | | Operational (launched November 2025) |
| SENTINEL-2A | 40697 | `s2-msi` | 2026-12-31 | Extended campaign, planned until 31 December 2026 |
| SENTINEL-2B | 42063 | `s2-msi` | | Operational |
| SENTINEL-2C | 60989 | `s2-msi` | | Operational (launched September 2024) |

A family (`sentinel-1`, `sentinel-2`, `S1`, `S2`) expands to the satellites in operation
on the start date of the search (in UTC): a satellite is included up to and including its
last day of operations, and left out afterwards. With the dates above, `sentinel-2` means
2A, 2B and 2C for a search starting on 31 December 2026, and 2B and 2C from 1 January 2027.
The start date alone decides: a search that starts on 30 December with a 16-day horizon
still includes Sentinel-2A for the whole period.

Any satellite of the table can still be requested by name (`SENTINEL-2A`, `S2A`) or NORAD
id, before or after its last day of operations, for example to study past acquisitions.

The dates are written in `marsad.orbits.catalog` (`Satellite.operations_end`). A mission
extension or an early end needs a code change for now; reading the operational status from
the CelesTrak satellite catalogue (SATCAT) is tracked in
[#8](https://github.com/Fizioh/marsad/issues/8).

Sources:

- NORAD ids and elements: Space-Track catalogue, as mirrored by
  [keeptrack.space](https://keeptrack.space/satellite/62261) and
  [satcat.com](https://www.satcat.com/sats/60989).
- Sentinel-1A end of operations, Sentinel-1C and 1D operational:
  [Copernicus Data Space Ecosystem](https://dataspace.copernicus.eu/node/4026),
  [ESA](https://www.esa.int/Applications/Observing_the_Earth/Copernicus/Time_to_say_goodbye_to_Sentinel-1A).
- Sentinel-2A extension until the end of 2026:
  [Copernicus Data Space Ecosystem](https://dataspace.copernicus.eu/node/3911).

## Downloading elements

`marsad.orbits.celestrak.fetch_tle(norad_id)` downloads the current GP elements in
TLE format from `https://celestrak.org/NORAD/elements/gp.php?CATNR=<id>&FORMAT=TLE`.

- **Cache.** Each satellite is cached in `<data dir>/cache/celestrak/<id>.json` with
  the time of the download. The data directory is `$MARSAD_DATA_DIR`, or `./data`.
- **Refresh.** A new download happens only when the cached copy is older than the
  maximum age: `$MARSAD_TLE_MAX_AGE_HOURS`, 6 hours by default. Values below 2 hours
  are refused: CelesTrak updates GP data every 2 hours and blocks clients that
  download more often.
- **Errors.** One request per call, never a retry loop. On HTTP 403, 404, 5xx or a
  network error, a stale cached copy is used (with a warning) when there is one;
  otherwise `CelesTrakError` is raised.
- **User-Agent.** `marsad/<version> (+https://github.com/Fizioh/marsad)`, with no
  personal data.

## Accuracy

SGP4 elements are good for a few days around their epoch; errors grow to
kilometres (and pass times to seconds or more) after one to two weeks. This is why
`next_passes` accepts a horizon of at most 16 days and logs a warning when the
requested period is more than 14 days from the element epoch.
