# The MCP server

How to run `marsad-mcp` with the database behind it, protect it over HTTP, and what it
refuses. To try it without a database, see the [README](../README.md#try-it-in-one-command).

## With a desktop client

After the [development setup](../README.md#development-setup) and [loading the data](data-loading.md),
start the server over stdio with `marsad-mcp`. For a desktop client that reads a JSON
configuration (for example `claude_desktop_config.json`), point it at the command in your
virtual environment:

```json
{
  "mcpServers": {
    "marsad": {
      "command": "/path/to/marsad/.venv/bin/marsad-mcp",
      "env": { "MARSAD_READER_PASSWORD": "the value from your .env" }
    }
  }
}
```

For remote clients, `marsad-mcp --transport streamable-http --host 127.0.0.1 --port 8000`
serves MCP over HTTP at `/mcp` (or use the [Docker image](docker.md)).

## Requiring a token (optional)

Over HTTP the server is open by default, which suits a private network. To require OAuth
access tokens, as the [MCP authorization specification](https://modelcontextprotocol.io/specification/latest/basic/authorization)
describes, point it at any authorization server with an RFC 7662 introspection endpoint:

| Variable | Meaning |
| --- | --- |
| `MARSAD_AUTH_INTROSPECTION_URL` | introspection endpoint; setting it turns the checks on |
| `MARSAD_AUTH_ISSUER` | the authorization server, advertised to clients |
| `MARSAD_AUTH_CLIENT_ID`, `MARSAD_AUTH_CLIENT_SECRET` | this server's client at the authorization server (HTTP Basic) |
| `MARSAD_AUTH_RESOURCE` | public URL of this server, e.g. `https://marsad.example/mcp`; tokens must be issued for it (RFC 8707) |
| `MARSAD_AUTH_SCOPES` | scopes every token needs, space separated (default `mcp`) |

Calls without a valid token get `401` with a `WWW-Authenticate` header pointing to
`/.well-known/oauth-protected-resource/mcp`, from which clients find the authorization
server. Answers are cached for up to a minute. stdio is never checked.

## Read-only access and request limits

The server cannot change the database, by construction:

- It connects as a dedicated account, `marsad_reader` (`MARSAD_READER_USER` and
  `MARSAD_READER_PASSWORD` in `.env`), that may only connect and `SELECT` from the `marsad`
  schema, including tables the loaders create later. The loaders keep using the owner
  account (`POSTGRES_USER`). The account is created by
  [`db/create-reader.sh`](../db/create-reader.sh) when the database starts on an empty volume;
  to add it to a database created before, run
  `docker compose exec db bash /docker-entrypoint-initdb.d/30_marsad_reader.sh`.
- Its sessions are read-only (`default_transaction_read_only`), and every query is
  cancelled after `MARSAD_STATEMENT_TIMEOUT_MS` milliseconds (default 5000).

Requests are bounded too: coordinates must be WGS84 (longitude -180 to 180, latitude -90 to
90; zone longitudes may go from -360 to 360 so that a zone can cross the antimeridian, see
[docs/passes.md](passes.md)); `next_passes` accepts zones of up to 100 square degrees,
180 degrees of longitude and 10,000 vertices, zone names
of up to 200 characters, up to 10 satellites and horizons of up to 16 days. Invalid input,
and queries that time out, return a tool error that explains what to change.
