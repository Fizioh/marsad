"""Synthetic data for the integration tests.

Every fixture writes inside the rolled back transaction of the ``conn`` fixture
(tests/conftest.py), after clearing the table, so the tests see only their own data and
leave whatever a developer has loaded untouched.
"""

import pytest

from marsad import bathymetry

NODATA = -32768

# A 4 x 3 grid of 1-degree pixels, west edge 100 E, north edge 10 S (values in metres,
# positive up, like GEBCO).
COARSE = [
    [-100, -200, -300, 5],
    [-50, 0, NODATA, 10],
    [-1, -2, -3, -4],
]
# A 2 x 2 grid of 0.5-degree pixels over the north-west coarse pixel.
FINE = [
    [-110, NODATA],
    [-120, -130],
]

INSERT_RASTER = """
INSERT INTO marsad.bathymetry (source, rast)
SELECT %(source)s, ST_SetValues(
    ST_AddBand(
        ST_MakeEmptyRaster(%(width)s, %(height)s, %(west)s, %(north)s, %(res)s, -%(res)s,
                           0, 0, 4326),
        '16BSI'::text, %(nodata)s::double precision, %(nodata)s::double precision
    ),
    1, 1, 1, %(values)s::double precision[][]
)
"""


def insert_raster(conn, source, values, *, west, north, res):
    conn.execute(
        INSERT_RASTER,
        {
            "source": source,
            "width": len(values[0]),
            "height": len(values),
            "west": west,
            "north": north,
            "res": res,
            "nodata": NODATA,
            "values": [[float(v) for v in row] for row in values],
        },
    )


@pytest.fixture
def synthetic_bathymetry(conn):
    bathymetry.ensure_schema(conn)
    conn.execute("DELETE FROM marsad.bathymetry")
    insert_raster(conn, "SYNTH_COARSE", COARSE, west=100, north=-10, res=1.0)
    insert_raster(conn, "SYNTH_FINE", FINE, west=100, north=-10, res=0.5)
    return conn


@pytest.fixture
def synthetic_zones(conn):
    """EEZ A (lon 10-12), a joint EEZ (12-13) and A's territorial sea (10-10.5), lat 10-12.

    Both layers are recorded as loaded over lon 9-14, lat 9-13, so lon 13-14 is high seas.
    """
    from marsad import zones
    from marsad.config import BBox
    from marsad.loaders.zones import load_zones, parse_zone
    from zone_samples import EEZ_A, EEZ_JOINT, TS_A

    zones.ensure_schema(conn)
    conn.execute("DELETE FROM marsad.maritime_zones")
    conn.execute("DELETE FROM marsad.maritime_zone_coverage")
    area = BBox(9, 9, 14, 13)
    eez = [parse_zone(EEZ_A, "eez"), parse_zone(EEZ_JOINT, "eez")]
    load_zones(conn, eez, "TEST:eez", "eez", area)
    load_zones(conn, [parse_zone(TS_A, "territorial_sea")], "TEST:12nm", "territorial_sea", area)
    return conn
