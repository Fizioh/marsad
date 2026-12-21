# Performance

## `next_passes`: 10 days over the demonstration area

Measured on 13 December 2026, commit of the `feat/orbits-passes` branch, with the
fixture elements of `tests/fixtures/satellite_tle.txt` (no network access: the time
to download elements is not included).

Zone: the demonstration area, longitude 54° to 60° E, latitude 22° to 27° N.
Start: 2026-12-13T00:00Z, horizon 10 days, default settings (30 s coarse step,
5 s fine step, 0.5 s tolerance on start and end).

| Satellites | Passes found | Run time (median of 5) |
| --- | --- | --- |
| SENTINEL-1C + SENTINEL-2B (2 satellites) | 12 | **0.40 s** |
| `sentinel-1` + `sentinel-2` (5 satellites) | 29 | 0.92 s |

Machine: cloud virtual machine, 4 vCPU Intel Xeon @ 2.10 GHz, 15 GB RAM, Linux 6.18,
Python 3.13.18, Skyfield 1.55, sgp4 2.27, Shapely 2.2.0, NumPy 2.5.5. Single-threaded.

Most of the time goes into coordinate transformations in Skyfield. Using the
IAU 2000B nutation model instead of the full IAU 2000A series (an accuracy loss of
about 1 milliarcsecond, centimetres on the ground) made the search about six times
faster.

## Reproduce

```python
import time
from datetime import UTC, datetime

from marsad.orbits.celestrak import parse_tle
from marsad.passes import next_passes

text = open("tests/fixtures/satellite_tle.txt").read().splitlines()
lines = [line for line in text if line and not line.startswith("#")]
tles = {}
for i in range(0, len(lines), 3):
    tle = parse_tle("\n".join(lines[i : i + 3]))
    tles[tle.norad_id] = tle

zone = {
    "type": "Polygon",
    "coordinates": [[[54, 22], [60, 22], [60, 27], [54, 27], [54, 22]]],
}
start = datetime(2026, 12, 13, tzinfo=UTC)
t0 = time.perf_counter()
passes = next_passes(zone, ["S1C", "S2B"], 10, start, tle_source=tles.__getitem__)
print(len(passes), f"{time.perf_counter() - t0:.2f} s")
```
