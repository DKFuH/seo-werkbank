from datetime import timedelta

from app.db import session_scope
from app.models import McpToken, utcnow


def test_managed_mcp_token_is_project_scoped_and_can_be_revoked(client, auth, crawled):
    site_id = crawled["site"]["id"]
    other_site = client.post("/api/sites", headers=auth, json={
        "name": "Separate MCP project", "url": "https://example.net/",
    }).json()["id"]
    foreign = client.post("/api/auth/register", json={
        "email": "mcp-token-other@example.com", "password": "unrelated strong password",
    })
    foreign_auth = {"Authorization": f"Bearer {foreign.json()['access_token']}"}
    request = {"site_id": site_id, "name": "Desktop", "expires_in_days": 7}
    assert client.post("/api/mcp/tokens", json=request, headers=foreign_auth).status_code == 404
    response = client.post("/api/mcp/tokens", json=request, headers=auth)
    assert response.status_code == 201 and response.headers["cache-control"] == "no-store"
    issued = response.json()
    credential = {"Authorization": f"Bearer {issued['token']}"}
    with session_scope() as db:
        row = db.get(McpToken, issued["id"])
        assert len(row.digest) == 64 and row.digest != issued["token"]
    listed = client.get("/api/mcp/tokens", headers=auth)
    assert issued["token"] not in listed.text
    assert any(item["id"] == issued["id"] and item["scope"] == "project:read" for item in listed.json())
    assert client.get("/api/mcp/tokens", headers=foreign_auth).json() == []
    assert client.get("/api/sites", headers=credential).status_code == 401
    assert client.post("/api/mcp/tokens", headers=credential, json=request).status_code == 401
    assert client.post("/api/mcp/read/list_owned_sites", headers=auth, json={}).status_code == 401
    sites = client.post("/api/mcp/read/list_owned_sites", headers=credential, json={})
    assert sites.status_code == 200 and [site["id"] for site in sites.json()["items"]] == [site_id]
    assert client.post("/api/mcp/read/get_site_overview", headers=credential, json={"site_id": other_site}).status_code == 404
    assert client.post("/api/mcp/read/unknown_tool", headers=credential, json={}).status_code == 404
    assert client.post("/api/mcp/read/get_crawled_page_metadata", headers=credential, json={"crawl_id": 0}).status_code == 422
    expected_history = client.get(f"/api/sites/{site_id}/crawls", headers=auth).json()
    crawl = client.post("/api/mcp/read/list_crawl_history", headers=credential, json={"site_id": site_id, "limit": 1})
    assert crawl.status_code == 200 and crawl.json()["items"] == expected_history[:1]
    assert client.delete(f"/api/mcp/tokens/{issued['id']}", headers=foreign_auth).status_code == 404
    assert client.delete(f"/api/mcp/tokens/{issued['id']}", headers=auth).status_code == 204
    assert client.post("/api/mcp/read/list_owned_sites", headers=credential, json={}).status_code == 401


def test_managed_mcp_checks_expiration_and_password_revision(client, auth, crawled):
    response = client.post("/api/mcp/tokens", headers=auth, json={"site_id": crawled["site"]["id"], "name": "Expiry fixture"})
    assert response.status_code == 201
    issued = response.json()
    credential = {"Authorization": f"Bearer {issued['token']}"}
    with session_scope() as db:
        db.get(McpToken, issued["id"]).expires_at = utcnow() - timedelta(seconds=1)
    assert client.post("/api/mcp/read/list_owned_sites", headers=credential, json={}).status_code == 401
    with session_scope() as db:
        row = db.get(McpToken, issued["id"])
        row.expires_at = utcnow() + timedelta(days=1)
        row.password_version = "invalid"
    assert client.post("/api/mcp/read/list_owned_sites", headers=credential, json={}).status_code == 401
