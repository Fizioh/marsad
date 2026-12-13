"""Project-wide settings shared by the loaders, the lookups and the MCP tools."""

from __future__ import annotations

import os
from pathlib import Path
from typing import NamedTuple


class BBox(NamedTuple):
    """A longitude/latitude bounding box in WGS84 (EPSG:4326), in degrees."""

    west: float
    south: float
    east: float
    north: float

    def contains(self, lon: float, lat: float) -> bool:
        """Return True if the point is inside the box or on its edge."""
        return self.west <= lon <= self.east and self.south <= lat <= self.north


#: Demonstration area: the coast of Sharjah, the Gulf of Oman and the approach to the
#: Strait of Hormuz. Every loader clips its data to this box by default.
DEMO_BBOX = BBox(west=54.0, south=22.0, east=60.0, north=27.0)

#: WGS84 longitude/latitude, the reference system of every table in the marsad schema.
SRID = 4326


def data_dir() -> Path:
    """Directory where downloaded datasets are cached (ignored by git).

    Defaults to ``data/raw`` under the current directory; override it with
    ``MARSAD_DATA_DIR``.
    """
    return Path(os.getenv("MARSAD_DATA_DIR") or Path("data") / "raw")
