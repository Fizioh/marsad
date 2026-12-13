"""Download the GEBCO grid and load the demonstration area into ``marsad.bathymetry``.

Usage::

    marsad-load-bathymetry                    # download GEBCO, load DEMO_BBOX
    marsad-load-bathymetry --file subset.tif  # load a file you already have

The default download is the global GEBCO GeoTIFF archive (several GB, cached in
``data/raw``). A much smaller alternative is a subset exported for the demonstration area
from https://download.gebco.net, passed with ``--file``. GeoTIFF, netCDF and zip archives
of GeoTIFF tiles are accepted.

Reading and clipping is done in Python with rasterio (GDAL wheels from PyPI), so the loader
needs neither ``raster2pgsql`` nor GDAL on the host. The clipped grid is cut into tiles and
written with ``ST_MakeEmptyRaster`` / ``ST_AddBand`` / ``ST_SetValues``.
"""

from __future__ import annotations

import argparse
import io
import struct
import sys
import time
import zipfile
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING
from urllib.parse import urlparse

import httpx

from marsad import bathymetry, db
from marsad.config import DEMO_BBOX, SRID, BBox, data_dir
from marsad.loaders._http import download, make_client

if TYPE_CHECKING:  # numpy comes with rasterio, from the [load] extra
    import numpy as np

GEBCO_SOURCE = "GEBCO_2026"
#: Global GEBCO_2026 grid (ice surface elevation), GeoTIFF tiles of 90 x 90 degrees in
#: one zip archive of about 4 GB, as linked from
#: https://www.gebco.net/data-products/gridded-bathymetry-data (hosted by CEDA since the
#: 2026 release; the former bodc.ac.uk open_download address answers 404).
GEBCO_URL = (
    "https://dap.ceda.ac.uk/bodc/gebco/global/gebco_2026/ice_surface_elevation/"
    "geotiff/gebco_2026_geotiff.zip?download=1"
)
GEBCO_FILENAME = "gebco_2026_geotiff.zip"
DEFAULT_NODATA = -32768.0
DEFAULT_TILE_SIZE = 256

# numpy dtype name -> PostGIS raster pixel type
PIXEL_TYPES = {
    "int16": "16BSI",
    "int32": "32BSI",
    "float32": "32BF",
    "float64": "64BF",
}


@dataclass(frozen=True)
class Grid:
    """A north-up grid of values with its georeferencing in EPSG:4326."""

    values: np.ndarray  # shape (rows, cols), row 0 is the northern edge
    west: float
    north: float
    res_x: float  # pixel width in degrees, > 0
    res_y: float  # pixel height in degrees, > 0
    nodata: float

    @property
    def pixel_type(self) -> str:
        try:
            return PIXEL_TYPES[str(self.values.dtype)]
        except KeyError:
            raise ValueError(f"unsupported pixel type {self.values.dtype}") from None


def raster_paths(path: Path) -> list[str]:
    """GDAL paths of the rasters in ``path``: the file itself, or each tile in a zip."""
    if zipfile.is_zipfile(path):
        with zipfile.ZipFile(path) as archive:
            members = [
                name
                for name in archive.namelist()
                if name.lower().endswith((".tif", ".tiff", ".nc"))
            ]
        if not members:
            raise ValueError(f"{path} contains no GeoTIFF or netCDF file")
        return [f"/vsizip/{{{path.resolve()}}}/{name}" for name in members]
    return [str(path)]


class HTTPRangeFile(io.RawIOBase):
    """A read-only, seekable view of a remote file, fetched with HTTP range requests.

    Lets :mod:`zipfile` read the central directory of a remote archive (a few kilobytes at
    its end) without downloading the archive.
    """

    def __init__(self, client: httpx.Client, url: str) -> None:
        self._client = client
        self._url = url
        self._pos = 0
        response = client.get(url, headers={"Range": "bytes=0-0"})
        response.raise_for_status()
        content_range = response.headers.get("Content-Range", "")
        if response.status_code != 206 or "/" not in content_range:
            raise ValueError(f"{url} does not support HTTP range requests")
        self.size = int(content_range.rsplit("/", 1)[1])

    def readable(self) -> bool:
        return True

    def seekable(self) -> bool:
        return True

    def tell(self) -> int:
        return self._pos

    def seek(self, offset: int, whence: int = io.SEEK_SET) -> int:
        base = {io.SEEK_SET: 0, io.SEEK_CUR: self._pos, io.SEEK_END: self.size}[whence]
        self._pos = max(0, base + offset)
        return self._pos

    def read(self, size: int = -1) -> bytes:
        if self._pos >= self.size or size == 0:
            return b""
        end = self.size - 1 if size < 0 else min(self.size, self._pos + size) - 1
        response = self._client.get(self._url, headers={"Range": f"bytes={self._pos}-{end}"})
        response.raise_for_status()
        data = response.content
        self._pos += len(data)
        return data


def remote_raster_paths(client: httpx.Client, url: str) -> list[str]:
    """GDAL paths that read the tiles of a remote zip archive in place.

    The member names come from the archive's central directory, read with range requests;
    GDAL then reads only the parts of each tile it needs (``/vsizip/`` over ``/vsicurl/``).
    """
    with zipfile.ZipFile(HTTPRangeFile(client, url)) as archive:
        members = [
            info for info in archive.infolist() if info.filename.lower().endswith((".tif", ".tiff"))
        ]
    if not members:
        raise ValueError(f"{url} contains no GeoTIFF file")
    for info in members:
        method = "stored" if info.compress_type == zipfile.ZIP_STORED else "deflated"
        print(f"  {info.filename}: {info.file_size / 1e9:.2f} GB, {method}", file=sys.stderr)
    return [f"/vsizip/{{/vsicurl/{url}}}/{info.filename}" for info in members]


def save_grid(grid: Grid, path: Path) -> Path:
    """Write ``grid`` as a compressed GeoTIFF, to reload it later with ``--file``."""
    import rasterio
    from rasterio.transform import from_origin

    path.parent.mkdir(parents=True, exist_ok=True)
    rows, cols = grid.values.shape
    with rasterio.open(
        path,
        "w",
        driver="GTiff",
        width=cols,
        height=rows,
        count=1,
        dtype=grid.values.dtype,
        crs=f"EPSG:{SRID}",
        transform=from_origin(grid.west, grid.north, grid.res_x, grid.res_y),
        nodata=grid.nodata,
        compress="deflate",
        predictor=2 if grid.values.dtype.kind in "iu" else 3,
        tiled=True,
    ) as dst:
        dst.write(grid.values, 1)
    return path


def read_grid(paths: Sequence[str], bbox: BBox) -> Grid:
    """Read and mosaic the part of ``paths`` that falls inside ``bbox``."""
    import rasterio
    from rasterio.merge import merge

    datasets = [rasterio.open(p) for p in paths]
    try:
        selected = []
        for ds in datasets:
            if ds.crs is not None and ds.crs.to_epsg() != SRID:
                raise ValueError(f"{ds.name}: expected EPSG:{SRID}, got {ds.crs}")
            b = ds.bounds
            if (
                b.left < bbox.east
                and b.right > bbox.west
                and b.bottom < bbox.north
                and (b.top > bbox.south)
            ):
                selected.append(ds)
        if not selected:
            raise ValueError(f"no raster intersects {tuple(bbox)}")
        nodata = selected[0].nodata
        nodata = DEFAULT_NODATA if nodata is None else float(nodata)
        array, transform = merge(selected, bounds=tuple(bbox), nodata=nodata, indexes=[1])
    finally:
        for ds in datasets:
            ds.close()
    return Grid(
        values=array[0],
        west=transform.c,
        north=transform.f,
        res_x=transform.a,
        res_y=-transform.e,
        nodata=nodata,
    )


def iter_tiles(grid: Grid, size: int) -> Iterator[tuple[int, int, np.ndarray]]:
    """Yield ``(row, col, block)`` tiles of at most ``size`` x ``size`` pixels."""
    rows, cols = grid.values.shape
    for row in range(0, rows, size):
        for col in range(0, cols, size):
            yield row, col, grid.values[row : row + size, col : col + size]


#: PostGIS raster WKB pixel type codes and the matching struct formats.
WKB_PIXEL_TYPES = {"16BSI": (5, "h"), "32BSI": (7, "i"), "32BF": (10, "f"), "64BF": (11, "d")}
_HAS_NODATA = 0x40


def raster_wkb(
    block: np.ndarray,
    *,
    ulx: float,
    uly: float,
    res_x: float,
    res_y: float,
    srid: int,
    pixel_type: str,
    nodata: float,
) -> bytes:
    """One-band PostGIS raster in its well-known binary form (little endian).

    Layout from the PostGIS raster WKB specification (``raster/doc/RFC2-WellKnownBinaryFormat``):
    header (endianness, version, band count, scale, upper-left corner, skew, SRID, size),
    then for the band its pixel type and flags, its nodata value and the pixels row by row.
    """
    code, fmt = WKB_PIXEL_TYPES[pixel_type]
    height, width = block.shape
    header = struct.pack(
        "<BHHddddddiHH", 1, 0, 1, res_x, -res_y, ulx, uly, 0.0, 0.0, srid, width, height
    )
    value = int(nodata) if fmt in "hi" else float(nodata)
    band = struct.pack(f"<B{fmt}", code | _HAS_NODATA, value)
    pixels = block.astype(block.dtype.newbyteorder("<"), copy=False).tobytes(order="C")
    return header + band + pixels


#: Indexes rebuilt once after the tiles are copied, instead of updated tile by tile.
_INDEXES = ("marsad.bathymetry_rast_gist", "marsad.bathymetry_source_idx")


def load_grid(
    conn,
    grid: Grid,
    source: str,
    *,
    tile_size: int = DEFAULT_TILE_SIZE,
) -> int:
    """Replace the tiles of ``source`` in ``marsad.bathymetry`` with ``grid``.

    Tiles are streamed with ``COPY`` as raster WKB, with the indexes dropped during the
    copy and created again at the end. Tiles holding only nodata are skipped. Runs in one
    transaction (a savepoint if one is already open), so a failed load leaves the previous
    data and indexes in place. Returns the number of tiles written.
    """
    pixel_type = grid.pixel_type
    written = 0
    with conn.transaction():
        bathymetry.ensure_schema(conn)
        conn.execute("DELETE FROM marsad.bathymetry WHERE source = %s", (source,))
        for index in _INDEXES:
            conn.execute(f"DROP INDEX IF EXISTS {index}")
        with (
            conn.cursor() as cur,
            cur.copy("COPY marsad.bathymetry (source, rast) FROM STDIN") as copy,
        ):
            for row, col, block in iter_tiles(grid, tile_size):
                if (block == grid.nodata).all():
                    continue
                wkb = raster_wkb(
                    block,
                    ulx=grid.west + col * grid.res_x,
                    uly=grid.north - row * grid.res_y,
                    res_x=grid.res_x,
                    res_y=grid.res_y,
                    srid=SRID,
                    pixel_type=pixel_type,
                    nodata=grid.nodata,
                )
                copy.write_row((source, wkb.hex()))
                written += 1
        bathymetry.ensure_schema(conn)  # creates the dropped indexes again
        conn.execute("ANALYZE marsad.bathymetry")
    return written


def default_filename(url: str, source: str) -> str:
    if url == GEBCO_URL:
        return GEBCO_FILENAME
    return Path(urlparse(url).path).name or f"{source.lower()}_download"


def rasterio_problem() -> str | None:
    """Explain why rasterio cannot be imported, or return ``None`` if it can.

    Two cases: the package is not installed, or its wheel is installed but one of the
    system libraries GDAL links against is missing. The second happens on slim images
    such as ``python:3.13-slim``, which lack ``libexpat.so.1``.
    """
    try:
        import rasterio  # noqa: F401
    except ModuleNotFoundError as exc:
        if exc.name not in (None, "rasterio"):
            # rasterio is there but one of its Python dependencies is not.
            return f'rasterio cannot be imported ({exc}): pip install "marsad[load]"'
        return 'rasterio is missing: pip install "marsad[load]"'
    except ImportError as exc:
        return (
            f"rasterio is installed but cannot be loaded: {exc}\n"
            "A system library needed by its GDAL build is probably missing. On Debian or "
            "Ubuntu (including python:*-slim images), install libexpat1:\n"
            "    sudo apt-get install libexpat1"
        )
    return None


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="marsad-load-bathymetry",
        description="Download the GEBCO grid and load the demonstration area into PostGIS.",
    )
    parser.add_argument("--file", type=Path, help="load this file instead of downloading")
    parser.add_argument("--url", default=GEBCO_URL, help="download URL (default: %(default)s)")
    parser.add_argument(
        "--source-name", default=GEBCO_SOURCE, help="name stored with the tiles (%(default)s)"
    )
    parser.add_argument(
        "--bbox",
        type=float,
        nargs=4,
        metavar=("WEST", "SOUTH", "EAST", "NORTH"),
        default=list(DEMO_BBOX),
        help="area to load, in degrees (default: the demonstration area)",
    )
    parser.add_argument("--data-dir", type=Path, help="download cache (default: data/raw)")
    parser.add_argument("--force-download", action="store_true", help="ignore the cache")
    parser.add_argument(
        "--remote",
        action="store_true",
        help="read the area from the remote archive with range requests instead of "
        "downloading it whole (falls back to the download if the server does not allow it)",
    )
    parser.add_argument(
        "--save-clip",
        type=Path,
        metavar="PATH",
        help="also write the clipped area as a GeoTIFF, to load it later with --file",
    )
    parser.add_argument("--tile-size", type=int, default=DEFAULT_TILE_SIZE)
    return parser


def main(argv: Sequence[str] | None = None, *, transport: httpx.BaseTransport | None = None) -> int:
    args = build_parser().parse_args(argv)
    bbox = BBox(*args.bbox)
    problem = rasterio_problem()
    if problem is not None:
        print(problem, file=sys.stderr)
        return 2

    started = time.perf_counter()
    grid = None
    path = args.file
    if path is None and args.remote:
        print(f"Reading {args.url} in place (range requests)", file=sys.stderr)
        try:
            with make_client(transport) as client:
                paths = remote_raster_paths(client, args.url)
            grid = read_grid(paths, bbox)
            path = args.url
        except Exception as exc:  # noqa: BLE001 - any failure falls back to the download
            print(f"Remote read failed ({exc}); downloading the archive", file=sys.stderr)
            grid = None
    if grid is None:
        if path is None:
            dest = (args.data_dir or data_dir()) / default_filename(args.url, args.source_name)
            print(f"Downloading {args.url} to {dest} (skipped if cached)", file=sys.stderr)
            with make_client(transport) as client:
                path = download(client, args.url, dest, force=args.force_download)
        grid = read_grid(raster_paths(path), bbox)
    rows, cols = grid.values.shape
    read_s = time.perf_counter() - started
    print(f"Read {cols} x {rows} pixels from {path} in {read_s:.1f} s", file=sys.stderr)
    if args.save_clip is not None:
        save_grid(grid, args.save_clip)
        size_mb = args.save_clip.stat().st_size / 1e6
        print(f"Saved the clipped area to {args.save_clip} ({size_mb:.1f} MB)", file=sys.stderr)

    started = time.perf_counter()
    with db.connect() as conn:
        tiles = load_grid(conn, grid, args.source_name, tile_size=args.tile_size)
    print(f"Imported in {time.perf_counter() - started:.1f} s", file=sys.stderr)
    print(f"Loaded {tiles} tiles of {args.source_name} into {bathymetry.TABLE}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
