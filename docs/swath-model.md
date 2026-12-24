# Swath model

Marsad predicts *geometry*: when the area a sensor can image crosses a zone. It does
not know the acquisition plans, so a predicted pass is not a guarantee that an image
was taken. The swath of each sensor is modelled as a band on the ground,
perpendicular to the ground track, between a near and a far cross-track distance
from nadir.

## Sentinel-1 C-SAR, Interferometric Wide swath (IW) mode: `s1-iw`

| Parameter | Value | Source |
| --- | --- | --- |
| Swath width | 250 km | [ESA, IW mode](https://sentinel.esa.int/web/sentinel/user-guides/sentinel-1-sar/acquisition-modes/interferometric-wide-swath), [SentiWiki S1 Mission](https://sentiwiki.copernicus.eu/web/s1-mission) |
| Incidence angle range | 29.1° to 46.0° over the orbit (3 sub-swaths) | same |
| Incidence at the swath edges (model) | 30.86° (near edge of IW1) and 46.00° (far edge of IW3), at the minimum orbit altitude | [SentiWiki S1 Mission](https://sentiwiki.copernicus.eu/web/s1-mission), table 6 "IW Swath characteristics" |
| Look direction | right of the direction of flight | [eoPortal, Copernicus Sentinel-1](https://www.eoportal.org/satellite-missions/copernicus-sentinel-1) (nominal attitude: "right side looking geometry") |
| Orbit altitude | 693 km (reference) | [SentiWiki S1 Mission](https://sentiwiki.copernicus.eu/web/s1-mission) |

SentiWiki gives the incidence angles of each IW sub-swath at the minimum and at the
maximum orbit altitude: IW1 30.86°–36.59° (29.16°–34.89° at the maximum altitude), IW2
36.47°–41.85° (34.77°–40.15°), IW3 41.75°–46.00° (40.04°–44.28°). The overall 29.1°–46.0°
range is the envelope of these values over the orbit, not the swath seen at one instant.

Model: the swath edges are the ground points seen at 30.86° and 46.00° incidence (the
near edge of IW1 and the far edge of IW3 at the minimum altitude), on the right-hand side
of the ground track, as one band (the sub-swaths overlap slightly and are not modelled
separately). On a spherical Earth (radius 6371 km), a point seen at incidence θ from
altitude *h* is at ground distance `R · (θ − asin(R sin θ / (R + h)))` from nadir. The
altitude is the propagated altitude at each instant. At 693 km this gives a band from
**367 km to 617 km** to the right of the track, i.e. **250 km** wide, the nominal IW swath.

The incidence angles are kept fixed while the altitude changes, so the modelled width goes
from about 248 km at 686 km altitude to 255 km at 710 km. The real instrument keeps its
look angles instead, which lowers the incidence angles at high altitude (see the table
above); the difference is a few km, under a second of flight time at the swath edges.
An earlier version of the model used the 29.1°–46.0° envelope, which gave a 274 km swath
and pass start and end times up to about 3 seconds too generous at the near edge.

Sentinel-1 acquires on both ascending and descending passes.

## Sentinel-2 MSI: `s2-msi`

| Parameter | Value | Source |
| --- | --- | --- |
| Swath width | 290 km | [Copernicus, resolution and swath](https://sentinels.copernicus.eu/web/sentinel/missions/sentinel-2/instrument-payload/resolution-and-swath), [ESA facts and figures](https://esa.int/Applications/Observing_the_Earth/Copernicus/Sentinel-2/Facts_and_figures) |
| Pointing | nadir, centred on the ground track | same |
| Orbit | sun-synchronous, 786 km, descending node at 10:30 local time | [ESA facts and figures](https://esa.int/Applications/Observing_the_Earth/Copernicus/Sentinel-2/Facts_and_figures) |

Model: a band from 145 km left to 145 km right of the ground track.

Sentinel-2 is an optical instrument: it images on the daytime, descending part of
the orbit. By default `next_passes` therefore returns only descending Sentinel-2
passes; pass `all_orbit_directions=True` to get the ascending (night-time) ones too.

## Landsat 8 and 9 OLI: `landsat-oli`

| Parameter | Value | Source |
| --- | --- | --- |
| Swath width | 185 km (the WRS-2 scene width) | [USGS, Landsat 8](https://www.usgs.gov/landsat-missions/landsat-8), [eoPortal, Landsat 9](https://www.eoportal.org/satellite-missions/landsat-9) |
| Pointing | nadir, centred on the ground track; TIRS covers the same swath | same |
| Orbit | sun-synchronous, 705 km, 16-day repeat, descending node at about 10:00 to 10:15 local time; Landsat 9 flies 8 days apart from Landsat 8 | [USGS, Landsat 9](https://www.usgs.gov/landsat-missions/landsat-9) |

Model: a band from 92.5 km left to 92.5 km right of the ground track.

Landsat images on the daytime, descending part of the orbit (WRS-2 rows 1 to 122), so
`next_passes` returns only descending Landsat passes by default, as for Sentinel-2. The
catalogue items carry no orbit direction: Marsad derives it from the WRS-2 row (rows 123
to 248 are on the ascending, night-time half).

Checked against the catalogue: the Landsat 9 scenes of path 161 over the demonstration
area on 12 December 2026 (rows 41 to 45, 06:52:10 to 06:53:46 UTC) fall within the pass
predicted from the fixture elements (unit test
`test_landsat_9_pass_matches_a_published_scene`). Landsat acquires land and coastal
waters: a pass over open sea far from any coast usually has no image (see
[concordance.md](concordance.md)).

## NISAR L-SAR: `nisar-lsar`

| Parameter | Value | Source |
| --- | --- | --- |
| Swath width | 242 km | [NASA Earthdata, L-SAR](https://www.earthdata.nasa.gov/data/instruments/l-sar) |
| Incidence angle range | 33° to 47° | [eoPortal, NISAR](https://www.eoportal.org/satellite-missions/nisar), table 3 |
| Look direction | **left** of the direction of flight | published frames, see below |
| Orbit | sun-synchronous dawn-dusk, 747 km, 12-day repeat | [eoPortal, NISAR](https://www.eoportal.org/satellite-missions/nisar) |

Model: the ground points seen at 33° and 47° incidence on the left of the track, which at
747 km is a band from 425 km to 679 km, 254 km wide. NISAR acquires on both ascending and
descending passes.

Look direction: eoPortal describes the radar as "primarily right looking". The frames
published by NASA say otherwise. Over the demonstration area, the frames of 1, 3 and 4
September 2026 (relative orbits 99, 128 and 150) fall within the passes predicted with a
left-looking swath, about 1.5 minutes early with elements 100 days younger; a right-looking
swath predicts passes about 45 minutes later, on other orbits, that no frame matches
(unit test `test_nisar_pass_matches_published_frames`). Over the whole of September 2026,
22 of the 23 predicted passes have at least one frame, and none of the 106 frames is missed
by a prediction (live data check, December elements used three months back).

The observation plan favours land, ice and coasts: a pass over the open ocean usually has no
frame. Frames appear in the catalogue more than a month after acquisition, so the
concordance check treats NISAR passes of the last 45 days as not yet published.

## VIIRS on NOAA-20 and NOAA-21: `viirs`

| Parameter | Value | Source |
| --- | --- | --- |
| Swath width | 3040 km, centred on nadir | [NOAA, About VIIRS](https://ncc.nesdis.noaa.gov/VIIRS/aboutVIIRS.php) |
| Orbit | sun-synchronous, about 830 km, ascending node at 13:30 local time; NOAA-21 flies half an orbit from NOAA-20 | [NOAA, JPSS](https://www.nesdis.noaa.gov/our-satellites/currently-flying/joint-polar-satellite-system) |

Model: a band from 1520 km left to 1520 km right of the ground track. The day/night band
images by day and by night (at night it sees the lights of ships, such as fishing fleets),
so both orbit directions count: each satellite sees a mid-latitude area about twice a day.

Checked against the catalogue: the NOAA-20 and NOAA-21 day/night band granules over the
demonstration area on 12 December 2026 contain the predicted passes (unit test
`test_viirs_passes_fall_in_published_granules`). Granule footprints in the catalogue are
generous, so a granule can list the area when the swath only comes near it.

## Assumptions and limits

- Spherical Earth for the swath edges (errors of a few km, well below the model
  uncertainty). Satellite positions themselves use SGP4 and WGS84.
- The swath is perpendicular to the ground track. The real footprint is slightly
  skewed by Earth rotation and yaw steering; the effect is a few km.
- No terrain, no attitude manoeuvres, no acquisition plan, no sun-glint or cloud
  considerations.
- Start and end of a pass are the first and last instants at which the
  instantaneous footprint (the cross-track segment) touches the zone, found to
  within 0.5 seconds.
- **Maximum elevation** is the highest elevation of the satellite above the local
  horizon, seen from the zone centroid at sea level, between the start and the end
  of the pass. For Sentinel-1, which looks to the side, it is not the incidence
  angle of the radar.
- A pass already in progress at the start of the search, or still in progress at
  its end, keeps its real start and end and is flagged with
  `overlaps_window_edge`, see [passes.md](passes.md).
- Zones must not span more than 180° of longitude. A zone crossing the antimeridian
  is accepted, see [passes.md](passes.md#zones-crossing-the-antimeridian).
