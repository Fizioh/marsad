"""Optional bearer token checks of the MCP server (introspection, RFC 7662)."""

from __future__ import annotations

import asyncio

import httpx
import pytest
from mcp.server.auth.provider import AccessToken

from marsad.auth import AuthConfig, AuthConfigError, IntrospectionTokenVerifier
from marsad.server import create_server

ENV = {
    "MARSAD_AUTH_ISSUER": "https://auth.test/",
    "MARSAD_AUTH_INTROSPECTION_URL": "https://auth.test/o/introspect/",
    "MARSAD_AUTH_CLIENT_ID": "mcp-server",
    "MARSAD_AUTH_CLIENT_SECRET": "not-a-real-secret",
    "MARSAD_AUTH_RESOURCE": "https://mcp.test/mcp",
}
CONFIG = AuthConfig.from_env(ENV)
NOW = 1_800_000_000


def test_checks_are_off_by_default():
    assert AuthConfig.from_env({}) is None


def test_incomplete_settings_are_refused():
    env = {k: v for k, v in ENV.items() if k != "MARSAD_AUTH_RESOURCE"}
    with pytest.raises(AuthConfigError, match="MARSAD_AUTH_RESOURCE"):
        AuthConfig.from_env(env)


def test_settings_are_normalised():
    assert CONFIG.issuer == "https://auth.test"
    assert CONFIG.scopes == ("mcp",)
    settings = CONFIG.settings()
    assert settings.validate_token_resource is True
    assert settings.required_scopes == ["mcp"]


def introspection(answers: dict[str, dict], calls: list):
    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        token = dict(httpx.QueryParams(request.content.decode()))["token"]
        return httpx.Response(200, json=answers.get(token, {"active": False}))

    return httpx.MockTransport(handler)


ACTIVE = {
    "active": True,
    "scope": "mcp",
    "client_id": "claude",
    "username": "ana@example.org",
    "exp": NOW + 3600,
    "aud": "https://mcp.test/mcp",
}


def verify(verifier, token):
    return asyncio.run(verifier.verify_token(token))


def test_active_tokens_are_accepted_and_cached():
    calls: list = []
    verifier = IntrospectionTokenVerifier(
        CONFIG, transport=introspection({"good": ACTIVE}, calls), clock=lambda: NOW
    )
    token = verify(verifier, "good")
    assert isinstance(token, AccessToken)
    assert token.scopes == ["mcp"] and token.subject == "ana@example.org"
    assert token.resource == "https://mcp.test/mcp"
    assert calls[0].headers["Authorization"].startswith("Basic ")
    assert verify(verifier, "good") == token
    assert len(calls) == 1  # cached


@pytest.mark.parametrize(
    "answer",
    [{"active": False}, {**ACTIVE, "exp": NOW - 1}, {"active": "yes"}],
)
def test_inactive_or_expired_tokens_are_refused(answer):
    verifier = IntrospectionTokenVerifier(
        CONFIG, transport=introspection({"t": answer}, []), clock=lambda: NOW
    )
    assert verify(verifier, "t") is None


def test_tokens_for_another_resource_report_it():
    answer = {**ACTIVE, "aud": ["https://other.test/mcp"]}
    verifier = IntrospectionTokenVerifier(
        CONFIG, transport=introspection({"t": answer}, []), clock=lambda: NOW
    )
    assert verify(verifier, "t").resource == "https://other.test/mcp"


def test_unreachable_authorization_server_refuses_and_retries():
    calls: list = []

    def down(request):
        calls.append(request)
        raise httpx.ConnectError("down")

    verifier = IntrospectionTokenVerifier(
        CONFIG, transport=httpx.MockTransport(down), clock=lambda: NOW
    )
    assert verify(verifier, "t") is None
    assert verify(verifier, "t") is None
    assert len(calls) == 2  # failures are not cached


class FakeVerifier:
    async def verify_token(self, token):
        if token != "good":
            return None
        return AccessToken(
            token=token,
            client_id="claude",
            scopes=["mcp"],
            expires_at=None,
            resource="https://mcp.test/mcp",
        )


INITIALIZE = {
    "jsonrpc": "2.0",
    "id": 1,
    "method": "initialize",
    "params": {
        "protocolVersion": "2025-06-18",
        "capabilities": {},
        "clientInfo": {"name": "test", "version": "0"},
    },
}
HEADERS = {"Accept": "application/json, text/event-stream"}


def test_http_transport_requires_a_token(tle_source):
    from starlette.testclient import TestClient

    server = create_server(tle_source=tle_source, auth=CONFIG, token_verifier=FakeVerifier())
    with TestClient(server.streamable_http_app(), base_url="http://127.0.0.1:8000") as client:
        refused = client.post("/mcp", json=INITIALIZE, headers=HEADERS)
        assert refused.status_code == 401
        challenge = refused.headers["www-authenticate"]
        assert "resource_metadata=" in challenge
        assert "/.well-known/oauth-protected-resource/mcp" in challenge

        metadata = client.get("/.well-known/oauth-protected-resource/mcp").json()
        assert metadata["resource"] == "https://mcp.test/mcp"
        assert [s.rstrip("/") for s in metadata["authorization_servers"]] == ["https://auth.test"]

        accepted = client.post(
            "/mcp", json=INITIALIZE, headers={**HEADERS, "Authorization": "Bearer good"}
        )
        assert accepted.status_code == 200, accepted.text
        assert "serverInfo" in accepted.text
