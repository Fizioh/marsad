"""Download Marine Regions EEZ and territorial seas and load them into PostGIS.

Usage::

    marsad-load-zones                     # both layers over DEMO_BBOX
    marsad-load-zones --layer eez         # one layer

Data comes from the Marine Regions GeoServer WFS (https://geo.vliz.be/geoserver). The layer
names are an assumption based on the Marine Regions catalogue and can be changed with
``--wfs-url`` / the ``LAYERS`` mapping:

- ``MarineRegions:eez``: exclusive economic zones (200 nautical miles), stored as ``eez``;
- ``MarineRegions:eez_12nm``: territorial seas (12 nautical miles), stored as
  ``territorial_sea``.

Features are requested with a bounding box filter (WFS 1.0.0, longitude/latitude order),
clipped to the box in PostGIS, repaired with ``ST_MakeValid`` and stored as multipolygons in
``marsad.maritime_zones``. The GeoJSON responses are cached in ``data/raw``.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import httpx

from marsad import db, zones
from marsad.config import DEMO_BBOX, SRID, BBox, data_dir
from marsad.loaders._http import download, make_client

WFS_URL = "https://geo.vliz.be/geoserver/MarineRegions/wfs"

#: zone type stored in the database -> WFS layer name
LAYERS: dict[str, str] = {
    "eez": "MarineRegions:eez",
    "territorial_sea": "MarineRegions:eez_12nm",
}


class WFSError(RuntimeError):
    """The WFS answered with something that is not a GeoJSON feature collection."""


@dataclass(frozen=True)
class Zone:
    """One zone feature, ready to insert."""

    zone_type: str
    name: str
    sovereign: str | None
    territory: str | None
    mrgid: int | None
    pol_type: str | None
    geometry: dict[str, Any]


def wfs_params(layer: str, bbox: BBox) -> dict[str, str]:
    """Query parameters of a WFS 1.0.0 GetFeature request for ``layer`` over ``bbox``."""
    return {
        "service": "WFS",
        "version": "1.0.0",
        "request": "GetFeature",
        "typeName": layer,
        "outputFormat": "application/json",
        "srsName": f"EPSG:{SRID}",
        # WFS 1.0.0 keeps x/y (longitude, latitude) order for EPSG:4326.
        "bbox": ",".join(str(v) for v in bbox),
    }


def parse_feature_collection(text: str) -> list[dict[str, Any]]:
    """Return the features of a GeoJSON FeatureCollection, or raise :class:`WFSError`."""
    try:
        payload = json.loads(text)
    except json.JSONDecodeError as exc:
        # GeoServer reports errors as XML (ServiceExceptionReport), often with HTTP 200.
        raise WFSError(f"WFS did not return JSON: {text[:200]!r}") from exc
    if not isinstance(payload, dict) or payload.get("type") != "FeatureCollection":
        raise WFSError("WFS response is not a GeoJSON FeatureCollection")
    return list(payload.get("features") or [])


def _first(props: Mapping[str, Any], *keys: str) -> str | None:
    for key in keys:
        value = props.get(key)
        if value not in (None, ""):
            return str(value)
    return None


def _joined(props: Mapping[str, Any], prefix: str) -> str | None:
    values = [str(props[k]) for k in (f"{prefix}1", f"{prefix}2", f"{prefix}3") if props.get(k)]
    return " / ".join(dict.fromkeys(values)) or None


def parse_zone(feature: Mapping[str, Any], zone_type: str) -> Zone | None:
    """Map a Marine Regions feature to a :class:`Zone`; None if it has no geometry.

    Attribute names are matched case-insensitively. Joint regimes and overlapping claims
    list up to three sovereigns, joined with " / ".
    """
    geometry = feature.get("geometry")
    if not geometry:
        return None
    props = {str(k).lower(): v for k, v in (feature.get("properties") or {}).items()}
    mrgid = _first(props, "mrgid")
    return Zone(
        zone_type=zone_type,
        name=_first(props, "geoname", "name") or "unnamed zone",
        sovereign=_joined(props, "sovereign"),
        territory=_joined(props, "territory"),
        mrgid=int(float(mrgid)) if mrgid is not None else None,
        pol_type=_first(props, "pol_type"),
        geometry=geometry,
    )


def fetch_layer(
    client: httpx.Client,
    layer: str,
    bbox: BBox,
    cache: Path,
    *,
    wfs_url: str = WFS_URL,
    force: bool = False,
) -> list[dict[str, Any]]:
    """Download (or reuse the cached copy of) ``layer`` over ``bbox`` and parse it."""
    url = str(httpx.URL(wfs_url, params=wfs_params(layer, bbox)))
    path = download(client, url, cache, force=force)
    try:
        return parse_feature_collection(path.read_text())
    except WFSError:
        path.unlink(missing_ok=True)  # do not keep an error page in the cache
        raise


INSERT_ZONE = """
INSERT INTO marsad.maritime_zones
    (zone_type, name, sovereign, territory, mrgid, pol_type, source, geom)
SELECT %(zone_type)s, %(name)s, %(sovereign)s, %(territory)s, %(mrgid)s, %(pol_type)s,
       %(source)s, clipped.geom
FROM (
    SELECT ST_Multi(ST_CollectionExtract(ST_MakeValid(ST_Intersection(
        ST_MakeValid(ST_SetSRID(ST_GeomFromGeoJSON(%(geometry)s), %(srid)s)),
        ST_MakeEnvelope(%(west)s, %(south)s, %(east)s, %(north)s, %(srid)s)
    )), 3)) AS geom
) AS clipped
WHERE NOT ST_IsEmpty(clipped.geom)
"""

UPSERT_COVERAGE = """
INSERT INTO marsad.maritime_zone_coverage (source, zone_type, extent)
VALUES (%(source)s, %(zone_type)s,
        ST_MakeEnvelope(%(west)s, %(south)s, %(east)s, %(north)s, %(srid)s))
ON CONFLICT (source) DO UPDATE
    SET zone_type = EXCLUDED.zone_type, extent = EXCLUDED.extent, loaded_at = now()
"""


def load_zones(conn, items: Iterable[Zone], source: str, zone_type: str, bbox: BBox) -> int:
    """Replace the zones of ``source`` with ``items`` clipped to ``bbox``.

    Runs in one transaction (a savepoint if one is open). Returns the number of rows kept
    after clipping.
    """
    box = {"west": bbox.west, "south": bbox.south, "east": bbox.east, "north": bbox.north}
    written = 0
    with conn.transaction():
        zones.ensure_schema(conn)
        conn.execute("DELETE FROM marsad.maritime_zones WHERE source = %s", (source,))
        for zone in items:
            cursor = conn.execute(
                INSERT_ZONE,
                {
                    "zone_type": zone.zone_type,
                    "name": zone.name,
                    "sovereign": zone.sovereign,
                    "territory": zone.territory,
                    "mrgid": zone.mrgid,
                    "pol_type": zone.pol_type,
                    "source": source,
                    "geometry": json.dumps(zone.geometry),
                    "srid": SRID,
                    **box,
                },
            )
            written += cursor.rowcount
        conn.execute(
            UPSERT_COVERAGE, {"source": source, "zone_type": zone_type, "srid": SRID, **box}
        )
    return written


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="marsad-load-zones",
        description="Download Marine Regions EEZ and territorial seas into PostGIS.",
    )
    parser.add_argument(
        "--layer",
        choices=sorted(LAYERS),
        action="append",
        help="zone type to load; repeat for several (default: all)",
    )
    parser.add_argument(
        "--bbox",
        type=float,
        nargs=4,
        metavar=("WEST", "SOUTH", "EAST", "NORTH"),
        default=list(DEMO_BBOX),
        help="area to load, in degrees (default: the demonstration area)",
    )
    parser.add_argument("--wfs-url", default=WFS_URL, help="WFS endpoint (%(default)s)")
    parser.add_argument("--data-dir", type=Path, help="download cache (default: data/raw)")
    parser.add_argument("--force-download", action="store_true", help="ignore the cache")
    return parser


def main(argv: Sequence[str] | None = None, *, transport: httpx.BaseTransport | None = None) -> int:
    args = build_parser().parse_args(argv)
    bbox = BBox(*args.bbox)
    cache_dir = (args.data_dir or data_dir()) / "marineregions"
    zone_types = args.layer or list(LAYERS)

    fetched: dict[str, list[Zone]] = {}
    with make_client(transport) as client:
        for zone_type in zone_types:
            layer = LAYERS[zone_type]
            cache = cache_dir / f"{layer.split(':')[-1]}_{'_'.join(f'{v:g}' for v in bbox)}.json"
            print(f"Fetching {layer} from {args.wfs_url}", file=sys.stderr)
            features = fetch_layer(
                client, layer, bbox, cache, wfs_url=args.wfs_url, force=args.force_download
            )
            parsed = (parse_zone(f, zone_type) for f in features)
            fetched[zone_type] = [z for z in parsed if z is not None]

    with db.connect() as conn:
        for zone_type, items in fetched.items():
            source = LAYERS[zone_type]
            count = load_zones(conn, items, source, zone_type, bbox)
            print(f"Loaded {count} {zone_type} zones from {source} into marsad.maritime_zones")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
