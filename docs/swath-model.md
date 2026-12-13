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
| Incidence angle range | 29.1° to 46.0° (3 sub-swaths) | same |
| Look direction | right of the direction of flight | [eoPortal, Copernicus Sentinel-1](https://www.eoportal.org/satellite-missions/copernicus-sentinel-1) (nominal attitude: "right side looking geometry") |
| Orbit altitude | 693 km (reference) | [SentiWiki S1 Mission](https://sentiwiki.copernicus.eu/web/s1-mission) |

Model: the swath edges are the ground points seen at 29.1° and 46.0° incidence,
on the right-hand side of the ground track. On a spherical Earth (radius
6371 km), a point seen at incidence θ from altitude *h* is at ground distance
`R · (θ − asin(R sin θ / (R + h)))` from nadir. The altitude is the propagated
altitude at each instant. At 693 km this gives a band from **343 km to 617 km**
to the right of the track, i.e. 274 km wide.

This is slightly wider than the nominal 250 km because 29.1–46.0° is the envelope of
incidence angles over the whole orbit; at a given altitude the near edge is a little
further out (SentiWiki gives 30.86° for the near edge of IW1 at the lowest orbit
altitude, which gives exactly 250 km). The model is therefore slightly generous:
pass start and end times can be early or late by up to about 3 seconds
(24 km ÷ 7 km/s) at the near edge.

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
  its end, is cut at that time.
- Zones must not span more than 180° of longitude. A zone crossing the antimeridian
  is accepted, see [passes.md](passes.md#zones-crossing-the-antimeridian).
