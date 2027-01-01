import asyncio
import json
import time
from datetime import UTC, datetime, timedelta

import httpx
import pytest

from app import mcp_remote
from app.security.auth import decode_token


@pytest.fixture
def remote_config(tmp_path):
    pytest.importorskip("mcp")
    config = mcp_remote.RemoteConfig(
        "https://mcp.example.test/mcp", "https://login.example.test",
        "https://login.example.test/introspect", "resource", "fixture-secret",
        tmp_path / "grants.json", "http://127.0.0.1:8000",
    )
    return config


def _grant(config, user_id=1, site_ids=(1,), scopes=("seo:projects:read", "seo:audit:read")):
    config.grants_file.write_text(json.dumps([{
        "subject": "oauth-user", "client_id": "oauth-client", "user_id": user_id, "site_ids": site_ids,
        "scopes": scopes, "expires_at": (datetime.now(UTC) + timedelta(hours=1)).isoformat(),
    }]), encoding="utf-8")


def _claims(config):
    return {
        "active": True, "iss": config.issuer, "sub": "oauth-user", "client_id": "oauth-client",
        "aud": [config.resource], "scope": "seo:projects:read seo:audit:read seo:performance:read",
        "exp": int(time.time()) + 600,
    }


@pytest.mark.asyncio
@pytest.mark.parametrize("changes", [
    {"active": False}, {"iss": "https://wrong.example.test"}, {"exp": 0}, {"aud": "https://other.example.test/mcp"},
    {"resource": "https://other.example.test/mcp"}, {"token_use": "id"}, {"sub": None}, {"client_id": "unregistered"},
])
async def test_introspection_rejects_untrusted_tokens(remote_config, monkeypatch, changes):
    _grant(remote_config)

    async def introspect(config, token):
        return {**_claims(config), **changes}

    monkeypatch.setattr(mcp_remote, "_introspect", introspect)
    assert await mcp_remote.IntrospectionVerifier(remote_config).verify_token("test-token") is None


def test_remote_is_disabled_by_default(monkeypatch):
    monkeypatch.delenv("SEO_MCP_HTTP_ENABLED", raising=False)
    with pytest.raises(SystemExit, match="disabled"):
        mcp_remote.main()


@pytest.mark.asyncio
async def test_remote_transport_discovers_and_enforces_project_scopes(remote_config, client, auth, crawled, monkeypatch):
    from httpx2 import ASGITransport, AsyncClient
    from mcp import ClientSession
    from mcp.client.streamable_http import streamable_http_client

    user_id = decode_token(auth["Authorization"].split()[1])
    site_id = crawled["site"]["id"]
    ungranted = client.post("/api/sites", headers=auth, json={
        "name": "Unauthorized MCP project", "url": "https://other-project.example/",
    }).json()["id"]
    _grant(remote_config, user_id=user_id, site_ids=(site_id,))

    async def introspect(config, token):
        return _claims(config) if token == "test-token" else None

    monkeypatch.setattr(mcp_remote, "_introspect", introspect)
    real_client = httpx.AsyncClient
    rest_calls = []

    async def local_rest(request):
        rest_calls.append((request.method, request.url.path))
        assert request.headers["Authorization"] != "Bearer test-token"
        return await httpx.ASGITransport(app=client.app).handle_async_request(request)

    monkeypatch.setattr(mcp_remote.mcp_server.httpx, "AsyncClient",
                        lambda *args, **kwargs: real_client(*args, transport=httpx.MockTransport(local_rest), **kwargs))

    app = mcp_remote.build_app(remote_config)
    async with asyncio.timeout(12), app.router.lifespan_context(app):
        async with AsyncClient(transport=ASGITransport(app=app), base_url=remote_config.resource.rsplit("/", 1)[0]) as transport:
            discovery = await transport.get("/.well-known/oauth-protected-resource/mcp")
            assert discovery.json()["resource"] == remote_config.resource
            assert discovery.json()["authorization_servers"] == [remote_config.issuer]
            blocked = await transport.post("/mcp", headers={"Accept": "application/json, text/event-stream"})
            assert blocked.status_code == 401 and "resource_metadata" in blocked.headers["WWW-Authenticate"]
            transport.headers["Authorization"] = "Bearer test-token"
            async with streamable_http_client(remote_config.resource, http_client=transport) as streams:
                async with ClientSession(streams[0], streams[1]) as session:
                    await session.initialize()
                    projects = await session.call_tool("list_granted_projects", {})
                    assert [row["id"] for row in projects.structured_content["items"]] == [site_id]
                    overview = await session.call_tool("get_project_audit_overview", {"site_id": site_id})
                    assert not overview.is_error and "stats" not in overview.structured_content["latest"]
                    cro = await session.call_tool("list_project_cro_runs", {"site_id": site_id})
                    assert not cro.is_error and "items" in cro.structured_content
                    cross_cro = await session.call_tool("list_project_cro_runs", {"site_id": ungranted})
                    assert cross_cro.is_error
                    cross = await session.call_tool("get_project_audit_overview", {"site_id": ungranted})
                    assert cross.is_error
                    no_scope = await session.call_tool("get_project_search_insights", {"site_id": site_id})
                    assert no_scope.is_error
            rejected_origin = await transport.post("/mcp", json={"jsonrpc": "2.0", "id": 9, "method": "tools/list"}, headers={
                "Accept": "application/json, text/event-stream", "Origin": "https://untrusted.example.test",
            })
            assert rejected_origin.status_code == 403
            bad_host = await transport.get("/.well-known/oauth-protected-resource/mcp", headers={"Host": "unexpected.example.test"})
            assert bad_host.status_code == 400
            config = remote_config.grants_file
            config.write_text("[]", encoding="utf-8")
            assert (await transport.post("/mcp")).status_code == 401
    assert rest_calls == [("GET", f"/api/sites/{site_id}/overview"), ("GET", f"/api/sites/{site_id}/cro/runs")]
