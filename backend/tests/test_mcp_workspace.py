from types import SimpleNamespace

from app.api import mcp_tokens


def _token(client, headers, site_id, *, allow=False):
    response = client.post("/api/mcp/tokens", headers=headers, json={
        "name": "Workspace fixture", "site_id": site_id, "allow_action_requests": allow,
    })
    assert response.status_code == 201
    data = response.json()
    return data["id"], {"Authorization": f"Bearer {data['token']}"}


def test_workspace_tools_use_scoped_known_views(client, auth, crawled):
    site = crawled["site"]["id"]
    token_id, headers = _token(client, auth, site)
    route = "/api/mcp/read/"
    reports = client.post(route + "get_mcp_workspace_help", headers=headers, json={}).json()
    assert "ranktracker" in reports["project_views"] and "international_seo" in reports["crawl_views"]
    path = route + "get_project_module"
    tracking = client.post(path, headers=headers, json={"site_id": site, "view": "tracking_rendering"})
    assert tracking.status_code == 200 and set(tracking.json()["data"]["conversion_links"]) == {"tel_count", "mailto_count"}
    assert client.post(path, headers=headers, json={"site_id": site, "view": "../settings"}).status_code == 422
    sitemap = client.post(route + "get_crawl_module", headers=headers,
                          json={"crawl_id": crawled["crawl_id"], "view": "sitemaps"})
    assert sitemap.status_code == 200 and "indexable_pages" in sitemap.json()["data"]
    assert client.post(route + "get_mcp_app_status", headers=headers, json={}).json()["data"]["status"] == "ok"
    analysis = client.post(route + "analyze_supplied_content", headers=headers,
                           json={"content": "Eine SEO-Analyse mit eigenen Texten.", "keyword": "SEO"})
    assert analysis.status_code == 200
    compare = client.post(route + "compare_supplied_wdf_idf", headers=headers,
                          json={"content": "Küche und Lichtplanung", "samples": ["Küche mit Lichtplanung"]})
    assert compare.status_code == 200
    assert client.delete(f"/api/mcp/tokens/{token_id}", headers=auth).status_code == 204


def test_crawl_requires_owner_confirmation_and_token_permission(client, auth, crawled, monkeypatch):
    site = crawled["site"]["id"]
    route = "/api/mcp/action-requests"
    body = {"site_id": site, "action": "crawl"}
    _, read_only = _token(client, auth, site)
    token_id, restricted = _token(client, auth, site, allow=True)
    starts = []

    def started(db, selected, user, config):
        starts.append(selected.id)
        return SimpleNamespace(id=314)

    monkeypatch.setattr(mcp_tokens, "start_crawl", started)
    assert client.post(route, headers=read_only, json=body).status_code == 403
    assert client.post(route, headers=restricted, json={**body, "site_id": site + 10_000}).status_code == 404
    assert client.post(route, headers=restricted, json={**body, "confirmed": True}).status_code == 422
    created = client.post(route, headers=restricted, json=body)
    assert created.status_code == 200 and created.json()["status"] == "pending_approval" and not starts
    request_id = created.json()["id"]
    assert client.post(route, headers=restricted, json=body).json()["id"] == request_id
    approval = f"{route}/{request_id}/approve"
    assert client.post(approval, headers=restricted).status_code == 401
    assert request_id in [row["id"] for row in client.get(route, headers=auth).json()]
    response = client.post(approval, headers=auth)
    assert response.status_code == 200 and response.json()["crawl_id"] == 314 and starts == [site]
    assert client.post(approval, headers=auth).status_code == 404
    report_request = client.post(route, headers=restricted, json={**body, "action": "report_snapshot"}).json()["id"]
    status_body = {"request_id": report_request}
    status_route = "/api/mcp/action-status"
    assert client.post(status_route, headers=read_only, json=status_body).status_code == 404
    assert client.post(status_route, headers=restricted, json=status_body).json()["status"] == "pending_approval"
    snapshots = f"/api/sites/{site}/reports/snapshots"
    previous = client.get(snapshots, headers=auth).json()["items"]
    report = client.post(f"{route}/{report_request}/approve", headers=auth)
    assert report.status_code == 200 and report.json()["report_id"]
    assert client.post(status_route, headers=restricted, json=status_body).json()["report_id"] == report.json()["report_id"]
    reports = client.get(snapshots, headers=auth).json()["items"]
    assert [row["id"] for row in reports] == [report.json()["report_id"], *[row["id"] for row in previous]]
    second = client.post(route, headers=restricted, json=body).json()["id"]
    assert client.delete(f"/api/mcp/tokens/{token_id}", headers=auth).status_code == 204
    assert client.post(f"{route}/{second}/approve", headers=auth).status_code == 409
    replacement_id, replacement = _token(client, auth, site, allow=True)
    assert replacement_id == token_id  # SQLite reuses the latest deleted numeric ID.
    assert client.post(status_route, headers=replacement, json={"request_id": second}).status_code == 404
    assert all(row["id"] != second for row in client.get(route, headers=auth).json())
    assert client.post(f"{route}/{second}/approve", headers=auth).status_code == 409
    assert starts == [site]
