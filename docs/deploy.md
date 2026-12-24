# Deploying the stack on a server

A deployment is the Docker Compose stack of the repository on one server, with
`docker-compose.prod.yml` on top:

- `db`: PostGIS, reached only from the Compose network;
- `mcp` and `api`: the published server image `ghcr.io/fizioh/marsad-mcp:<version>`,
  not published on the host;
- `web`: `ghcr.io/fizioh/marsad-web:<version>`, Caddy with the built map. It is the only
  service open to the internet (ports 80 and 443). It gets and renews the HTTPS
  certificate, serves the map at `/`, and proxies `/v1/`, `/health`, `/docs` and
  `/openapi.json` to the API and `/mcp` to the MCP server.

The map calls the API on the same origin, so no cross-origin access is allowed.

> **Private networks only.** As it stands, anyone who reaches this server can call the API
> and the MCP server. Keep it behind a VPN or a firewall, or put a proxy with authentication
> and rate limiting in front. The public service is the hosted version, not this stack
> ([ADR-0003](adr/0003-keep-the-open-api-private.md)).

## Deploy a version

Pushing a version tag (`vX.Y.Z`, see [releasing.md](releasing.md)) starts the **Deploy**
workflow (`.github/workflows/deploy.yml`), which builds the two images from the tag and
pushes them to GHCR. It does not touch the server.

To update the server, run the same workflow by hand (Actions tab, **Deploy**, "Run
workflow") with the version:

1. it builds and pushes the images again from the tag;
2. it copies the Compose files and the database scripts to the server;
3. on the server, it pulls the images of that version and runs
   `docker compose -f docker-compose.yml -f docker-compose.prod.yml up -d --wait`;
4. it waits until `https://<domain>/health` reports the new version.

To roll back, run it with the previous version. The database is not touched
by a deployment; back it up first if a version changes its schema ([backup.md](backup.md)).

## One-time setup

### Server

A Linux server with Docker Engine and the Compose plugin (2.24 or later, for `!reset`),
and a DNS record pointing the chosen domain at it. Then:

```bash
sudo useradd --create-home --groups docker deploy     # the account the workflow uses
sudo install -d -o deploy -g deploy /opt/marsad
sudo -u deploy cp .env.example /opt/marsad/.env       # from a clone of the repository
```

In `/opt/marsad/.env`, set `POSTGRES_PASSWORD`, `MARSAD_READER_PASSWORD` (two different
random values) and `MARSAD_DOMAIN` (the domain name). Add the public half of a new SSH key
to `~deploy/.ssh/authorized_keys`. If the GHCR packages are private, log in once on the
server as `deploy` with a token that can read them (`docker login ghcr.io`).

The first deployment starts with an empty database. Load the data once with the loaders
([data-loading.md](data-loading.md)), or restore a dump with `db/restore.sh`, and enable the daily backup
timer ([backup.md](backup.md)).

### GitHub

1. *Settings > Actions > General > Workflow permissions*: "Read and write", so the
   workflow can push to GHCR.
   The first push of a new image name is refused (`error from registry: denied`): GHCR
   creates the package but not the tag. Re-run the failed job, once per new image. Seen
   for both images of v0.1.0.
2. *Settings > Environments*: create `production` (optionally with a required reviewer,
   so that each deployment waits for an approval), with:

| Kind | Name | Value |
| --- | --- | --- |
| Secret | `DEPLOY_HOST` | Host name or IP address of the server |
| Secret | `DEPLOY_USER` | `deploy` |
| Secret | `DEPLOY_SSH_KEY` | Private half of the SSH key above |
| Secret | `DEPLOY_KNOWN_HOSTS` | Output of `ssh-keyscan <host>`, checked against the server's own key |
| Variable | `MARSAD_DOMAIN` | The domain name, e.g. `marsad.example.org` |
| Variable | `DEPLOY_DIR` | Optional, default `/opt/marsad` |

Nothing about the server is stored in the repository.

## Tested in CI

The `production-stack` job of `ci.yml` builds both images, starts the stack with
`docker-compose.prod.yml` (Caddy on plain HTTP), and checks through Caddy that the map,
the API and the MCP server answer, and that the database and the services are not
published on the host.
