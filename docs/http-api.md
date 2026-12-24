# HTTP API

The read-only JSON API behind the [map](../web/README.md).

The same lookups are served as a read-only JSON API, for the map and for scripts. It needs
the `api` extra (`pip install -e ".[api]"`), then `marsad-api --host 127.0.0.1 --port 8080`
(or the `api` service of [Docker Compose](docker.md)). The OpenAPI description is at
`/openapi.json`, browsable at `/docs`.

The API has no authentication: keep it on a private network, or behind a proxy that adds
authentication and rate limiting ([ADR-0003](adr/0003-keep-the-open-api-private.md)).

| Endpoint | Answer |
| --- | --- |
| `GET /v1/depth?lon=56.5&lat=25.5` | as `depth_at` |
| `GET /v1/zone?lon=56.5&lat=25.5` | as `maritime_zone_at` |
| `POST /v1/passes` with `{"zone": ..., "satellites": [...], "horizon_days": 3, "start": ...}` | as `next_passes`; `"include_footprint": true` adds the covered part of the zone |
| `POST /v1/images` with `{"zone": ..., "start": ..., "end": ..., "collections": [...]}` | as `available_images` |
| `GET /v1/tracks?satellites=sentinel-1&satellites=sentinel-2&start=...&hours=24` | ground tracks as a GeoJSON FeatureCollection, split at the antimeridian (at most 48 h) |
| `POST /v1/acquisitions` with `{"zone": ..., "start": ..., "end": ..., "satellites": [...]}` | as `past_passes`: past passes (at most 30 days), each with the catalogue images taken during it and a status: `image_found`, `no_image`, or `not_yet_published` within 48 h |
| `GET /health` | `{"status": "ok"}` without touching the database |

It applies the same limits as the MCP tools. Errors are `{"detail": "..."}` with a status
that says where the problem is: 404 for an unknown zone name, 422 for invalid input, 502
when CelesTrak or the catalogue fails, 503 when the database is unreachable or the data is
not loaded, 504 when a query times out. Browsers may call it only from the origins listed
in `MARSAD_CORS_ORIGINS` (comma separated; none by default; the map's development
server, `http://127.0.0.1:5173` and `http://localhost:5173`, in Docker Compose).
