# Using Marsad from Python

The functions behind the MCP tools can be called directly.

## Satellite passes

The pass prediction behind the MCP tool is also a Python function.

```python
from datetime import UTC, datetime

from marsad.passes import next_passes

zone = {  # GeoJSON polygon, WGS84 longitude/latitude
    "type": "Polygon",
    "coordinates": [[[54, 22], [60, 22], [60, 27], [54, 27], [54, 22]]],
}
for p in next_passes(
    zone, ["sentinel-1", "sentinel-2"], horizon_days=3, start=datetime(2026, 12, 13, tzinfo=UTC)
):
    print(p.satellite, p.start, p.end, p.max_elevation_deg, p.orbit_direction)
```

Orbital elements are downloaded from CelesTrak and cached in `data/cache/` when a `data/`
directory exists (a clone of this repository), otherwise in `~/.cache/marsad` (set
`MARSAD_DATA_DIR` to choose); they are refreshed at most every few hours. A family such as
`sentinel-2` leaves out satellites whose mission has ended, from their planned end date or
as soon as the CelesTrak satellite catalogue (SATCAT) reports them nonoperational or
decayed; the status is cached for 24 hours, and the built-in end dates are used alone when
SATCAT cannot be reached. Satellites named explicitly (`S2A`, `40697`) are always included.

A pass already in progress at the start of the search, or still in progress at its end, is
returned with its real start and end and `overlaps_window_edge=True`; see
[docs/passes.md](passes.md). See [docs/satellites.md](satellites.md) for the
supported satellites,
[docs/swath-model.md](swath-model.md) for the swath assumptions and
[docs/performance.md](performance.md) for run times.
