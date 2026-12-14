# Satellites and orbital elements

Marsad predicts passes of the Copernicus Sentinel-1 and Sentinel-2 satellites , of
Landsat 8 and 9 (NASA and USGS), of NISAR (NASA and ISRO) and of
the VIIRS instrument on NOAA-20 and NOAA-21 from public orbital elements published by [CelesTrak](https://celestrak.org).

## Supported satellites (checked in December 2026)

| Name | NORAD id | Sensor model | Last day of operations | Status |
| --- | --- | --- | --- | --- |
| SENTINEL-1A | 39634 | `s1-iw` | 2026-06-30 | End of operations on 30 June 2026 |
| SENTINEL-1C | 62261 | `s1-iw` | | Operational (launched December 2024) |
| SENTINEL-1D | 66315 | `s1-iw` | | Operational (launched November 2025) |
| SENTINEL-2A | 40697 | `s2-msi` | 2026-12-31 | Extended campaign, planned until 31 December 2026 |
| SENTINEL-2B | 42063 | `s2-msi` | | Operational |
| SENTINEL-2C | 60989 | `s2-msi` | | Operational (launched September 2024) |
| LANDSAT-8 | 39084 | `landsat-oli` | | Operational (launched February 2013) |
| LANDSAT-9 | 49260 | `landsat-oli` | | Operational (launched September 2021) |
| NISAR | 65053 | `nisar-lsar` | | Operational (launched July 2025; L-band data public since July 2026) |
| NOAA-20 | 43013 | `viirs` | | Operational (JPSS-1, launched November 2017) |
| NOAA-21 | 54234 | `viirs` | | Operational (JPSS-2, launched November 2022), primary JPSS satellite |

A family (`sentinel-1`, `sentinel-2`, `S1`, `S2`, `landsat`, `nisar`, `viirs`) expands to the satellites in operation
on the start date of the search (in UTC): a satellite is included up to and including its
last day of operations, and left out afterwards. It is also left out when the CelesTrak
satellite catalogue reports it nonoperational or decayed (see
[operational status](#operational-status-from-satcat) below). With the dates above, `sentinel-2` means
2A, 2B and 2C for a search starting on 31 December 2026, and 2B and 2C from 1 January 2027.
The start date alone decides: a search that starts on 30 December with a 16-day horizon
still includes Sentinel-2A for the whole period.

Any satellite of the table can still be requested by name (`SENTINEL-2A`, `S2A`,
`LANDSAT-9`, `Landsat 9`, `L9`, `NOAA-21`, `N21`) or NORAD id, before or after its last day of operations, for example to study past acquisitions.

The dates are written in `marsad.orbits.catalog` (`Satellite.operations_end`). They are
the planned ends known when the catalogue was checked; an early end is picked up from
SATCAT without a code change, a mission extension still needs one.

Sources:

- NORAD ids and elements: Space-Track catalogue, as mirrored by
  [keeptrack.space](https://keeptrack.space/satellite/62261) and
  [satcat.com](https://www.satcat.com/sats/60989).
- Sentinel-1A end of operations, Sentinel-1C and 1D operational:
  [Copernicus Data Space Ecosystem](https://dataspace.copernicus.eu/node/4026),
  [ESA](https://www.esa.int/Applications/Observing_the_Earth/Copernicus/Time_to_say_goodbye_to_Sentinel-1A).
- Landsat 8 and 9 orbits (705 km, 16-day cycle, 8 days apart):
  [USGS, Landsat 9](https://www.usgs.gov/landsat-missions/landsat-9). Landsat 7 was
  decommissioned in June 2025 and is not supported.
- NISAR: [NASA Earthdata, NISAR L-band data now public](https://www.earthdata.nasa.gov/data/alerts-outages/nisar-l-band-data-now-publicly-available)
  (20 July 2026).
- Suomi NPP, the third VIIRS satellite, is not supported: NOAA began deorbiting it on
  1 December 2026 ([NOAA](https://www.nesdis.noaa.gov/news/noaa-deorbit-the-suomi-npp-satellite-after-more-15-years-service)).
- Sentinel-2A extension until the end of 2026:
  [Copernicus Data Space Ecosystem](https://dataspace.copernicus.eu/node/3911).

## Operational status from SATCAT

When a family is requested, `next_passes` (and so the MCP tool) reads the operational
status of the catalogue satellites from the CelesTrak satellite catalogue (SATCAT), with
`marsad.orbits.satcat.load_status`:

- **Query.** `https://celestrak.org/satcat/records.php?CATNR=<id>&FORMAT=JSON`, one request
  per satellite. The fields used are `OPS_STATUS_CODE` and `DECAY_DATE`.
- **Status codes** ([CelesTrak status codes](https://celestrak.org/satcat/status.php)):

  | Code | Meaning | Effect on the family |
  | --- | --- | --- |
  | `+` | Operational | kept |
  | `P` | Partially operational | kept |
  | `B` | Backup/standby | kept |
  | `S` | Spare | kept |
  | `X` | Extended mission | kept |
  | `?` | Unknown | kept (the end date decides) |
  | `-` | Nonoperational | left out |
  | `D` | Decayed/deorbited | left out |

  A satellite with a `DECAY_DATE` is left out from that date. A `-` or `D` code describes
  the status on the day of the download, so it applies to searches starting on or after
  that day; earlier searches rely on the end dates of the table above.
- **Combination.** A satellite is left out of its family when SATCAT says it is
  nonoperational or decayed, **or** when its last day of operations has passed. A
  satellite requested by name or NORAD id is always included, and no SATCAT request is
  made when no family is requested.
- **Cache.** Each satellite is cached in `<data dir>/cache/celestrak-satcat/<id>.json`
  with the time of the download. SATCAT changes rarely: a new download happens only when
  the cached copy is older than `$MARSAD_SATCAT_MAX_AGE_HOURS`, 24 hours by default
  (values below 2 hours are refused).
- **Errors and fallback.** One request per satellite, never a retry loop. After the first
  HTTP error (403, 404, 5xx...) or network error, no other SATCAT request is made in the
  same call. A stale cached copy is used when there is one; otherwise the satellite is
  judged on its hard-coded end date alone, and a warning is logged. SATCAT problems never
  make `next_passes` fail.
- **Tests.** No test reaches CelesTrak: SATCAT responses are mocked with
  `httpx.MockTransport`, and `next_passes(status_source=...)` and
  `create_server(status_source=...)` accept a replacement source.

Sources: [SATCAT overview](https://celestrak.org/satcat/),
[SATCAT format and fields](https://celestrak.org/satcat/satcat-format.php),
[operational status codes](https://celestrak.org/satcat/status.php),
[usage policy](https://celestrak.org/usage-policy.php). The CelesTrak SATCAT pages do
not describe the `records.php` query itself; its form
(`records.php?{CATNR|INTDES|GROUP|NAME|SPECIAL}=<value>&FORMAT=JSON|JSON-PRETTY|CSV`) is
taken from a [third-party guide](https://casrai.org/guides/celestrak) and mirrors the
[GP query interface](https://celestrak.org/NORAD/documentation/gp-data-formats.php). The
JSON field names are those of the CSV format documented by CelesTrak.

## Downloading elements

`marsad.orbits.celestrak.fetch_tle(norad_id)` downloads the current GP elements in
TLE format from `https://celestrak.org/NORAD/elements/gp.php?CATNR=<id>&FORMAT=TLE`.

- **Cache.** Each satellite is cached in `<data dir>/cache/celestrak/<id>.json` with
  the time of the download. The data directory is `$MARSAD_DATA_DIR`; otherwise `./data` if it exists,
  otherwise `$XDG_CACHE_HOME/marsad` (`~/.cache/marsad` by default).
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
