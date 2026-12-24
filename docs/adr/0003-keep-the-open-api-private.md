# ADR-0003: Keep the open source API off the public internet

- Status: Accepted
- Date: 2026-12-24
- Deciders: Yassine Benosmane

## Context

`marsad-api` has no authentication of its own. The MCP server can require
OAuth tokens over HTTP, but is open by default. Before anything goes online,
we had to decide how the public reaches Marsad (issue #20).

## Decision

We will keep the open source stack on private networks. The public service is
marsad-cloud, the hosted version, which serves the same lookups behind
accounts, API keys and quotas. `marsad-api` gets no authentication code: whoever
exposes it puts a proxy with authentication and rate limiting in front.

## Alternatives considered

| Option | Why it was not chosen |
| --- | --- |
| OAuth token checks in `marsad-api` | More code, and every self-hosted server would need an OAuth server |
| Open demonstration, limited by IP address | Competes with the hosted service and needs a second domain |

## Consequences

- Positive: nothing to add to the API; self-hosting on a private network
  stays as simple as it is.
- Negative: there is no public demonstration of the open source stack.
  Trying Marsad without an account means running it, in one command for
  passes and images.

## Evidence

- Issue: https://github.com/Fizioh/marsad/issues/20
- Token checks of the MCP server: https://github.com/Fizioh/marsad/pull/63
