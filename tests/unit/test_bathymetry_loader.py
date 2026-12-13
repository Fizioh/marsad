"""Bathymetry loader: download (mocked HTTP), archive handling and clipping."""

import builtins
import sys
import zipfile

import httpx
import numpy as np
import pytest

# exc_type: rasterio can be installed yet fail to load (missing libexpat1), which
# raises ImportError rather than ModuleNotFoundError. Skip in both cases (#19).
pytest.importorskip("rasterio", exc_type=ImportError)

from marsad.config import BBox  # noqa: E402
from marsad.loaders import bathymetry as loader  # noqa: E402
from marsad.loaders._http import download, make_client  # noqa: E402


def _grid_values() -> np.ndarray:
    # 4 x 6 pixels of 1 degree, west=10, north=4: row r, col c holds -(10 * r + c).
    return -(10 * np.arange(4)[:, None] + np.arange(6)[None, :]).astype("int16")


def test_download_streams_to_file_and_uses_cache(tmp_path) -> None:
    calls = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        return httpx.Response(200, content=b"payload")

    dest = tmp_path / "sub" / "file.bin"
    with make_client(httpx.MockTransport(handler)) as client:
        assert download(client, "https://example.test/f", dest) == dest
        download(client, "https://example.test/f", dest)  # cached
    assert dest.read_bytes() == b"payload"
    assert len(calls) == 1
    assert "marsad" in calls[0].headers["user-agent"]
    assert not (tmp_path / "sub" / "file.bin.part").exists()


def test_download_raises_on_http_error(tmp_path) -> None:
    transport = httpx.MockTransport(lambda request: httpx.Response(404))
    dest = tmp_path / "file.bin"
    with make_client(transport) as client, pytest.raises(httpx.HTTPStatusError):
        download(client, "https://example.test/missing", dest)
    assert not dest.exists()


def test_read_grid_clips_to_bbox(make_geotiff) -> None:
    path = make_geotiff(_grid_values(), west=10, north=4, res=1.0)
    grid = loader.read_grid(loader.raster_paths(path), BBox(11, 1, 14, 3))
    assert grid.values.shape == (2, 3)
    assert (grid.west, grid.north, grid.res_x, grid.res_y) == (11, 3, 1, 1)
    np.testing.assert_array_equal(grid.values, [[-11, -12, -13], [-21, -22, -23]])
    assert grid.pixel_type == "16BSI"


def test_read_grid_mosaics_tiles_from_a_zip(make_geotiff, tmp_path) -> None:
    values = _grid_values()
    west = make_geotiff(values[:, :3], west=10, north=4, res=1.0, name="w.tif")
    east = make_geotiff(values[:, 3:], west=13, north=4, res=1.0, name="e.tif")
    archive = tmp_path / "tiles.zip"
    with zipfile.ZipFile(archive, "w") as zf:
        zf.write(west, "gebco/w.tif")
        zf.write(east, "gebco/e.tif")
        zf.writestr("README.txt", "not a raster")
    paths = loader.raster_paths(archive)
    assert len(paths) == 2
    grid = loader.read_grid(paths, BBox(10, 0, 16, 4))
    np.testing.assert_array_equal(grid.values, values)


def test_read_grid_pads_with_nodata_outside_the_source(make_geotiff) -> None:
    path = make_geotiff(_grid_values(), west=10, north=4, res=1.0)
    grid = loader.read_grid([str(path)], BBox(15, 3, 17, 4))
    np.testing.assert_array_equal(grid.values, [[-5, -32768]])


def test_read_grid_rejects_a_bbox_outside_every_raster(make_geotiff) -> None:
    path = make_geotiff(_grid_values(), west=10, north=4, res=1.0)
    with pytest.raises(ValueError, match="no raster intersects"):
        loader.read_grid([str(path)], BBox(50, 20, 51, 21))


def test_raster_paths_rejects_zip_without_raster(tmp_path) -> None:
    archive = tmp_path / "empty.zip"
    with zipfile.ZipFile(archive, "w") as zf:
        zf.writestr("README.txt", "nothing")
    with pytest.raises(ValueError, match="no GeoTIFF"):
        loader.raster_paths(archive)


def test_iter_tiles_covers_every_pixel_once() -> None:
    grid = loader.Grid(np.zeros((5, 7), dtype="int16"), 0, 0, 1, 1, -32768)
    tiles = list(loader.iter_tiles(grid, 3))
    assert [(r, c) for r, c, _ in tiles] == [(0, 0), (0, 3), (0, 6), (3, 0), (3, 3), (3, 6)]
    assert sum(block.size for _, _, block in tiles) == 35


def test_default_filename() -> None:
    assert loader.default_filename(loader.GEBCO_URL, "GEBCO_2026") == "gebco_2026_geotiff.zip"
    assert loader.default_filename("https://x.test/a/b.tif", "S") == "b.tif"
    assert loader.default_filename("https://x.test/", "S") == "s_download"


def test_main_downloads_reads_and_loads(monkeypatch, make_geotiff, tmp_path) -> None:
    tif = make_geotiff(_grid_values(), west=10, north=4, res=1.0)
    archive = tmp_path / "remote.zip"
    with zipfile.ZipFile(archive, "w") as zf:
        zf.write(tif, "gebco.tif")
    payload = archive.read_bytes()
    requested = []

    def handler(request: httpx.Request) -> httpx.Response:
        requested.append(str(request.url))
        return httpx.Response(200, content=payload)

    loaded = {}

    class FakeConn:
        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

    def fake_load_grid(conn, grid, source, *, tile_size):
        loaded.update(shape=grid.values.shape, source=source, tile_size=tile_size)
        return 1

    monkeypatch.setattr(loader.db, "connect", lambda: FakeConn())
    monkeypatch.setattr(loader, "load_grid", fake_load_grid)

    code = loader.main(
        ["--data-dir", str(tmp_path / "cache"), "--bbox", "10", "0", "16", "4"],
        transport=httpx.MockTransport(handler),
    )
    assert code == 0
    assert requested == [loader.GEBCO_URL]
    assert (tmp_path / "cache" / loader.GEBCO_FILENAME).is_file()
    assert loaded == {"shape": (4, 6), "source": "GEBCO_2026", "tile_size": 256}


def test_main_explains_how_to_install_rasterio(monkeypatch, capsys) -> None:
    monkeypatch.setitem(sys.modules, "rasterio", None)  # import fails
    assert loader.main(["--file", "unused.tif"]) == 2
    assert 'pip install "marsad[load]"' in capsys.readouterr().err


def _fail_rasterio_import(monkeypatch, error: ImportError) -> None:
    real_import = builtins.__import__

    def fake_import(name, *args, **kwargs):
        if name == "rasterio" or name.startswith("rasterio."):
            raise error
        return real_import(name, *args, **kwargs)

    monkeypatch.delitem(sys.modules, "rasterio", raising=False)
    monkeypatch.setattr(builtins, "__import__", fake_import)


def test_main_names_the_missing_system_library(monkeypatch, capsys) -> None:
    # What a slim Debian image without libexpat1 raises when rasterio loads GDAL.
    error = ImportError("libexpat.so.1: cannot open shared object file: No such file")
    _fail_rasterio_import(monkeypatch, error)

    assert loader.main(["--file", "unused.tif"]) == 2

    err = capsys.readouterr().err
    assert "libexpat.so.1: cannot open shared object file" in err
    assert "apt-get install libexpat1" in err
    assert "Traceback" not in err


def test_main_names_a_missing_python_dependency_of_rasterio(monkeypatch, capsys) -> None:
    _fail_rasterio_import(
        monkeypatch, ModuleNotFoundError("No module named 'affine'", name="affine")
    )

    assert loader.main(["--file", "unused.tif"]) == 2

    err = capsys.readouterr().err
    assert "No module named 'affine'" in err
    assert 'pip install "marsad[load]"' in err
    assert "libexpat1" not in err
