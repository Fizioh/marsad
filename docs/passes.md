# Passes

A pass is the interval during which the instantaneous footprint of a satellite swath
(see [swath-model.md](swath-model.md)) touches the zone. `next_passes` returns, for each
pass, its start and end (UTC), the orbit direction and the maximum elevation of the
satellite seen from the zone centroid. The algorithm is described at the top of
`src/marsad/passes/compute.py`.

## Passes at the edges of the search window

The search window runs from `start` to `start + horizon_days`. A pass that overlaps the
window is always returned whole:

- a pass already in progress at `start` is returned with its real `start`, which is
  before the window, so it comes first in the list;
- a pass still in progress at the end of the window is returned with its real `end`,
  after the window;
- both have `overlaps_window_edge: true`. Every other pass has `false`.

The maximum elevation, orbit direction and footprint are those of the whole pass. The list
stays sorted by `start`, then by satellite name.

To find the real times, the search is widened on both sides by more than the longest
possible pass over the zone: the time the satellite takes to cross the disc where its
swath can reach the zone (zone radius plus swath reach), at a conservative ground speed
of 6 km/s, plus two coarse steps. For the demonstration area this is 4 to 8 minutes on
each side, which adds little to the run time. Passes found in the widened interval
that do not overlap the window are dropped.

## Zones crossing the antimeridian

A zone that crosses the antimeridian (±180° longitude) can be given in two ways:

- split at ±180° into a MultiPolygon, as [RFC 7946](https://www.rfc-editor.org/rfc/rfc7946#section-3.1.9)
  recommends, for example 175° E to 180° and -180° to 175° W;
- as one polygon whose longitudes go past 180°, for example 175° to 185° (or -185° to
  -175°). Longitudes from -360° to 360° are accepted.

Both forms give the same passes, and the image search accepts them too. Internally, the parts of the zone are shifted by 360° so
that the zone is continuous (here 175° to 185°), and parts that touch along the
antimeridian are merged; the satellite tracks are expressed around the zone centroid in
the same frame. The `footprint` of a pass is returned with longitudes in [-180°, 180°],
split at the antimeridian when it crosses it.

Each polygon is taken literally: a single polygon going from -170° to 170° spans 340°,
not 20°. A zone, however its parts are shifted, must not span more than 180° of
longitude.
