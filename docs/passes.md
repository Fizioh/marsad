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
