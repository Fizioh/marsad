"""Optional bearer token checks for the MCP server over HTTP (RFC 7662 introspection).

Off by default: ``marsad-mcp`` then serves everyone, as a self-hosted server on a private
network should. Set ``MARSAD_AUTH_INTROSPECTION_URL`` to require an OAuth access token
issued by an authorization server for this MCP server; the server then follows the MCP
authorization specification (401 with a pointer to its protected resource metadata).

Any authorization server with an RFC 7662 introspection endpoint works. The MCP server
authenticates to it with its own client (HTTP Basic, ``MARSAD_AUTH_CLIENT_ID`` and
``MARSAD_AUTH_CLIENT_SECRET``) and caches answers for a short time.

Variables:

- ``MARSAD_AUTH_ISSUER``: URL of the authorization server (advertised to clients).
- ``MARSAD_AUTH_INTROSPECTION_URL``: its introspection endpoint. Turns the checks on.
- ``MARSAD_AUTH_CLIENT_ID`` / ``MARSAD_AUTH_CLIENT_SECRET``: this server's credentials.
- ``MARSAD_AUTH_RESOURCE``: public URL of this MCP server, e.g. https://host/mcp. Tokens
  must have been issued for it (RFC 8707).
- ``MARSAD_AUTH_SCOPES``: space separated scopes every token needs (default ``mcp``).
"""

from __future__ import annotations

import hashlib
import logging
import os
import time
from dataclasses import dataclass, field
from typing import Any

import httpx
from mcp.server.auth.provider import AccessToken
from mcp.server.auth.settings import AuthSettings
from pydantic import AnyHttpUrl

logger = logging.getLogger(__name__)

#: Longest time an introspection answer is reused, in seconds.
CACHE_SECONDS = 60
#: Most cached answers kept (oldest dropped first).
CACHE_SIZE = 10_000


class AuthConfigError(ValueError):
    """The MARSAD_AUTH_* variables are incomplete or invalid."""


@dataclass(frozen=True)
class AuthConfig:
    issuer: str
    introspection_url: str
    client_id: str
    client_secret: str
    resource: str
    scopes: tuple[str, ...] = ("mcp",)

    @classmethod
    def from_env(cls, env: dict[str, str] | None = None) -> AuthConfig | None:
        """The configuration, or ``None`` when token checks are off."""
        env = dict(os.environ if env is None else env)
        url = env.get("MARSAD_AUTH_INTROSPECTION_URL", "").strip()
        if not url:
            return None
        names = ("MARSAD_AUTH_ISSUER", "MARSAD_AUTH_CLIENT_ID", "MARSAD_AUTH_CLIENT_SECRET")
        missing = [n for n in (*names, "MARSAD_AUTH_RESOURCE") if not env.get(n, "").strip()]
        if missing:
            raise AuthConfigError(
                "MARSAD_AUTH_INTROSPECTION_URL is set, so these are needed too: "
                + ", ".join(missing)
            )
        scopes = tuple(env.get("MARSAD_AUTH_SCOPES", "mcp").split())
        return cls(
            issuer=env["MARSAD_AUTH_ISSUER"].strip().rstrip("/"),
            introspection_url=url,
            client_id=env["MARSAD_AUTH_CLIENT_ID"].strip(),
            client_secret=env["MARSAD_AUTH_CLIENT_SECRET"].strip(),
            resource=env["MARSAD_AUTH_RESOURCE"].strip().rstrip("/"),
            scopes=scopes,
        )

    def settings(self) -> AuthSettings:
        return AuthSettings(
            issuer_url=AnyHttpUrl(self.issuer),
            resource_server_url=AnyHttpUrl(self.resource),
            required_scopes=list(self.scopes) or None,
            validate_token_resource=True,
        )


def _token_resource(answer: dict[str, Any], expected: str) -> str | None:
    """The resource the token is bound to: ``aud`` or ``resource``, string or list."""
    for key in ("aud", "resource"):
        value = answer.get(key)
        values = value if isinstance(value, list) else [value] if value else []
        cleaned = [str(v).rstrip("/") for v in values]
        if expected in cleaned:
            return expected
        if cleaned:
            return cleaned[0]
    return None


@dataclass
class IntrospectionTokenVerifier:
    """MCP ``TokenVerifier`` asking the authorization server about each new token."""

    config: AuthConfig
    transport: httpx.AsyncBaseTransport | None = None
    clock: Any = time.time
    _cache: dict[str, tuple[float, AccessToken | None]] = field(default_factory=dict)

    async def verify_token(self, token: str) -> AccessToken | None:
        key = hashlib.sha256(token.encode()).hexdigest()
        now = self.clock()
        cached = self._cache.get(key)
        if cached is not None and cached[0] > now:
            return cached[1]
        answer = await self._introspect(token)
        result = self._access_token(token, answer) if answer else None
        if answer is not None:  # do not cache failures to reach the server
            until = now + CACHE_SECONDS
            if result is not None and result.expires_at:
                until = min(until, result.expires_at)
            if len(self._cache) >= CACHE_SIZE:
                self._cache.pop(next(iter(self._cache)))
            self._cache[key] = (until, result)
        return result

    async def _introspect(self, token: str) -> dict[str, Any] | None:
        try:
            async with httpx.AsyncClient(transport=self.transport, timeout=5) as client:
                response = await client.post(
                    self.config.introspection_url,
                    data={"token": token},
                    auth=(self.config.client_id, self.config.client_secret),
                )
                response.raise_for_status()
                answer = response.json()
        except (httpx.HTTPError, ValueError) as exc:
            logger.warning("token introspection failed: %s", exc)
            return None
        return answer if isinstance(answer, dict) else None

    def _access_token(self, token: str, answer: dict[str, Any]) -> AccessToken | None:
        if answer.get("active") is not True:
            return None
        expires_at = answer.get("exp")
        if isinstance(expires_at, int | float) and expires_at <= self.clock():
            return None
        return AccessToken(
            token=token,
            client_id=str(answer.get("client_id", "")),
            scopes=str(answer.get("scope", "")).split(),
            expires_at=int(expires_at) if isinstance(expires_at, int | float) else None,
            resource=_token_resource(answer, self.config.resource),
            subject=answer.get("sub") or answer.get("username"),
        )
