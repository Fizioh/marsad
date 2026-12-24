# Loading the data

Depths and maritime zones come from PostGIS. Set up the database first
([development setup](../README.md#development-setup)).

The loaders download open datasets into `data/raw/` (never committed), clip them to the
demonstration area (`DEMO_BBOX` in `src/marsad/config.py`: longitude 54 to 60 E, latitude
22 to 27 N) and load them into the `marsad` schema. Each one is a single command and can be
run again to refresh the data.

```bash
pip install -e ".[load]"     # rasterio, needed by the bathymetry loader (included in [dev])

# GEBCO_2026 grid (15 arc-second) into marsad.bathymetry, as PostGIS raster tiles.
# The default download is the global GeoTIFF archive (several GB). To start faster, export
# the demonstration area from https://download.gebco.net and pass the file instead.
marsad-load-bathymetry
marsad-load-bathymetry --file data/raw/gebco_subset.tif
# Read only the demonstration area from the remote archive (HTTP range requests, falls
# back to the full download if the server refuses), and keep the clipped grid (a few MB)
# to reload it later with --file.
marsad-load-bathymetry --remote --save-clip data/raw/gebco_2026_demo.tif

# Marine Regions EEZ (MarineRegions:eez) and territorial seas (MarineRegions:eez_12nm),
# from the WFS at geo.vliz.be, into marsad.maritime_zones (GIST index on geom).
marsad-load-zones
```

Rasters are read and clipped with rasterio, encoded as PostGIS raster WKB in 256 x 256
tiles and streamed with `COPY`, with the indexes created again after the import, so
neither `raster2pgsql` nor a system GDAL is needed.

**Skip the bathymetry download.** The image `ghcr.io/fizioh/marsad-db:demo` is PostGIS with
the GEBCO bathymetry of the demonstration area already loaded (rebuilt every Monday by the
Live data check workflow). On an empty volume it restores the data in a few seconds. The
maritime zones are not included, since Marine Regions asks that its data is not offered for
download elsewhere; load them with `marsad-load-zones` (a few seconds):

```bash
docker compose down -v   # the data is restored on an empty volume only
docker compose -f docker-compose.yml -f docker-compose.demo.yml up -d --wait
marsad-load-zones
```

Run any loader with `--help` for its options.

Once loaded, the lookups can be called from Python (they return Pydantic models):

```python
from marsad.bathymetry import depth_at

depth_at(56.5, 25.0)
# DepthResult(status='sea', depth_m=..., elevation_m=..., source='GEBCO_2026',
#             resolution_arcsec=15.0, ...)
```

`depth_m` is a depth: metres below mean sea level, **positive down**. `elevation_m` is the
raw grid value, positive up as in GEBCO. Points where the grid is at or above 0 m have
`status='land'` and no depth; points with no loaded data have `status='out_of_coverage'`.
A point on the edge between two pixels takes the pixel to its east or south, and the outer
edges of a grid are inside it, so the answer never depends on rounding.

```python
from marsad.zones import maritime_zone_at

maritime_zone_at(56.5, 25.0)
# ZoneResult(zone_type='eez', name='...', sovereign='...', source='MarineRegions:eez', ...)
```

`zone_type` is `territorial_sea`, `eez`, `land`, `high_seas` or `out_of_coverage` (no EEZ
data loaded there). Zone polygons exclude land, so for a point inside the loaded area but in
no zone the lookup reads the bathymetry grid: `land` if the grid is at or above 0 m there
(`source` names the grid), `high_seas` otherwise. Without a loaded bathymetry grid covering
the point, land cannot be detected and is reported as `high_seas`, so load the bathymetry
too. A point on a boundary counts as inside; `also_in` lists every other zone that contains
the point.
