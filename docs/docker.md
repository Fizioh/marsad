# Running with Docker

The database, the MCP server and the HTTP API, on one machine.

`docker compose up -d --wait` starts three services: `db` (PostGIS), `mcp`, the MCP server
built from the [Dockerfile](../Dockerfile), and `api`, the [HTTP API](http-api.md) from the same
image, once the database is healthy. MCP is then served over streamable HTTP at
`http://127.0.0.1:8000/mcp` and the API at `http://127.0.0.1:8080` (set `MARSAD_MCP_PORT`
and `MARSAD_API_PORT` in `.env` to change the ports; both are published on the loopback
interface only).

```bash
cp .env.example .env               # set POSTGRES_PASSWORD and MARSAD_READER_PASSWORD
docker compose up -d --wait        # builds the image on the first run
docker compose logs mcp            # "Uvicorn running on http://0.0.0.0:8000"
docker compose down                # add -v to delete the database and the cache
```

The image is based on `python:3.13-slim`, runs as an unprivileged user (uid 10001) on a
read-only root file system, and contains no secret: the container receives only the
read-only database account, never `POSTGRES_PASSWORD`. Orbital elements are cached in the
`mcp-cache` volume. Load the data from the host as described in
[loading the data](data-loading.md); the server sees it at once. Rebuild the image after
changing the code with `docker compose up -d --wait --build`. Behind a proxy that
intercepts TLS, give pip its CA bundle as a build secret:
`docker build --secret id=pip_cert,src=/path/to/ca.pem -t marsad-mcp:local .`

To deploy the demonstration on a server (Caddy with HTTPS, published images, deployment by
hand), see [docs/deploy.md](deploy.md).

To back up and restore the database (`db/backup.sh`, `db/restore.sh`, daily timer), see
[docs/backup.md](backup.md).
