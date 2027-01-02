from types import SimpleNamespace

from sqlalchemy import select

from app.api import mcp_tokens
from app.db import session_scope
from app.models import Alert, Crawl, CroPageResult, CroRun, Job, Page, PageSpeedResult, Site
from app.services import cro_runs
from tests.conftest import wait_for_job


def _token(client, headers, site_id, *, allow=False):
    response = client.post("/api/mcp/tokens", headers=headers, json={
        "name": "Workspace fixture", "site_id": site_id, "allow_action_requests": allow,
    })
    assert response.status_code == 201
    data = response.json()
    return data["id"], {"Authorization": f"Bearer {data['token']}"}


def test_link_context_mcp_returns_crawl_evidence_and_scopes_project(client, auth):
    base = "https://mcp-link-context.example/"
    site_id = client.post("/api/sites", headers=auth, json={"name": "Link context", "url": base}).json()["id"]
    other_id = client.post("/api/sites", headers=auth, json={"name": "Other context", "url": "https://other-context.example/"}).json()["id"]
    with session_scope() as db:
        crawl = Crawl(site_id=site_id, start_url=base, status="completed")
        other = Crawl(site_id=other_id, start_url="https://other-context.example/", status="completed")
        db.add_all([crawl, other])
        db.flush()
        db.add_all([
            Page(crawl_id=crawl.id, url=base + "a", title="Notes", text="Good kitchen storage makes daily cooking easier.",
                 is_html=True, status_code=200, indexable=True, pagerank=2),
            Page(crawl_id=crawl.id, url=base + "b", title="Kitchen storage", text="Storage options.",
                 is_html=True, status_code=200, indexable=True, pagerank=1, inlinks=0),
        ])
        crawl_id, other_crawl_id = crawl.id, other.id
    _, headers = _token(client, auth, site_id)
    path = "/api/mcp/read/get_crawl_module"
    result = client.post(path, headers=headers, json={"crawl_id": crawl_id, "view": "link_context", "limit": 1})
    assert result.status_code == 200, result.text
    data = result.json()["data"]
    assert "kitchen storage" in data["items"][0]["context_snippet"].lower()
    assert "inspected" in data and "truncated" in data and "method" in data
    assert client.post(path, headers=headers, json={"crawl_id": other_crawl_id, "view": "link_context"}).status_code == 404
    client.delete(f"/api/sites/{site_id}", headers=auth)
    client.delete(f"/api/sites/{other_id}", headers=auth)


def test_cro_mcp_reads_are_scoped_and_do_not_reconcile_jobs(client, auth, crawled):
    site = crawled["site"]["id"]
    _, headers = _token(client, auth, site)
    other_site = client.post("/api/sites", headers=auth, json={"name": "Other CRO", "url": "https://other-cro.example/"}).json()["id"]
    with session_scope() as db:
        run = CroRun(site_id=site, crawl_id=crawled["crawl_id"], status="queued", summary={"source": "none"})
        other_run = CroRun(site_id=other_site, status="completed")
        db.add_all([run, other_run])
        db.flush()
        run_id, other_run_id = run.id, other_run.id
        db.add(CroPageResult(run_id=run_id, url="https://example.test/", title="Test", page_text="PRIVATE TEXT",
                             findings={"mobile": [{"title": "CTA fehlt", "status": "issue"}]}))
    reads = "/api/mcp/read/"
    listing = client.post(reads + "list_cro_runs", headers=headers, json={"site_id": site})
    assert listing.status_code == 200 and any(row["id"] == run_id for row in listing.json()["items"])
    detail = client.post(reads + "get_cro_run", headers=headers, json={"site_id": site, "run_id": run_id})
    assert detail.status_code == 200 and detail.json()["data"]["items"][0]["findings"]["mobile"][0]["title"] == "CTA fehlt"
    assert "PRIVATE TEXT" not in detail.text
    assert client.post(reads + "get_cro_run", headers=headers, json={"site_id": site + 10000, "run_id": run_id}).status_code == 404
    assert client.post(reads + "get_cro_run", headers=headers, json={"site_id": site, "run_id": other_run_id}).status_code == 422
    with session_scope() as db:
        assert db.get(CroRun, run_id).status == "queued"
        db.delete(db.scalar(select(CroPageResult).where(CroPageResult.run_id == run_id)))
        db.delete(db.get(CroRun, run_id))
        db.delete(db.get(CroRun, other_run_id))


def test_cro_request_requires_approval_and_displays_selection(client, auth, crawled, monkeypatch):
    site = crawled["site"]["id"]
    _, read_only = _token(client, auth, site)
    _, allowed = _token(client, auth, site, allow=True)
    body = {"site_id": site, "action": "cro_check", "cro_urls": ["https://example.test/page"], "cro_source": "gsc"}
    route = "/api/mcp/action-requests"
    calls = []

    async def create(site_id, request, user, db):
        calls.append((site_id, request.urls, request.source))
        return {"id": 71, "job_id": 72}

    monkeypatch.setattr(mcp_tokens, "create_cro_run", create)
    assert client.post(route, headers=read_only, json=body).status_code == 403
    assert client.post(route, headers=allowed, json={**body, "cro_urls": []}).status_code == 422
    assert client.post(route, headers=allowed, json={**body, "cro_urls": ["x"] * 26}).status_code == 422
    created = client.post(route, headers=allowed, json=body).json()
    assert not calls and client.post(route, headers=allowed, json=body).json()["id"] == created["id"]
    visible = next(row for row in client.get(route, headers=auth).json() if row["id"] == created["id"])
    assert visible["cro_urls"] == body["cro_urls"] and visible["cro_source"] == "gsc"
    response = client.post(f"{route}/{created['id']}/approve", headers=auth)
    assert response.status_code == 200 and response.json()["cro_run_id"] == 71
    assert calls == [(site, body["cro_urls"], "gsc")]
    status = client.post("/api/mcp/action-status", headers=allowed, json={"request_id": created["id"]})
    assert status.json()["cro_job_id"] == 72
    assert client.post(f"{route}/{created['id']}/approve", headers=auth).status_code == 404
    rejected = client.post(route, headers=allowed, json={**body, "cro_urls": ["https://example.test/other"]}).json()
    assert client.post(f"{route}/{rejected['id']}/reject", headers=auth).json()["status"] == "rejected"
    assert len(calls) == 1


def test_cro_approved_action_reuses_real_validation_and_starts_run(client, auth, crawled, monkeypatch):
    site = crawled["site"]["id"]
    _, allowed = _token(client, auth, site, allow=True)
    monkeypatch.setattr(cro_runs, "playwright_available", lambda: True)

    async def execute(run_id, owner_id, ctx):
        return {"run_id": run_id}

    monkeypatch.setattr(cro_runs, "execute_run", execute)
    with session_scope() as db:
        url = db.scalar(select(Page.url).where(Page.crawl_id == crawled["crawl_id"], Page.indexable.is_(True)).limit(1))
    route = "/api/mcp/action-requests"
    invalid = client.post(route, headers=allowed, json={"site_id": site, "action": "cro_check",
                                                        "cro_urls": ["https://outside.example/test"]}).json()
    assert client.post(f"{route}/{invalid['id']}/approve", headers=auth).status_code == 422
    requested = client.post(route, headers=allowed, json={"site_id": site, "action": "cro_check", "cro_urls": [url]}).json()
    response = client.post(f"{route}/{requested['id']}/approve", headers=auth)
    assert response.status_code == 200 and response.json()["cro_run_id"]
    wait_for_job(client, auth, response.json()["cro_job_id"])
    with session_scope() as db:
        run = db.get(CroRun, response.json()["cro_run_id"])
        assert run.site_id == site and run.config["urls"] == [url]
        db.delete(run)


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
    german = client.post(route + "analyze_supplied_content", headers=headers,
                         json={"content": "Eine SEO-Analyse mit eigenen Texten.", "keyword": "SEO", "language": "de"})
    assert german.status_code == 200 and german.json()["readability"]["language"] == "de"
    assert german.json()["readability"]["flesch_kincaid_grade"] is None
    assert client.post(route + "analyze_supplied_content", headers=headers,
                       json={"content": "Texte", "keyword": "SEO", "language": "fr"}).status_code == 422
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


def test_backlink_mcp_read_and_approved_actions(client, auth, crawled):
    site = client.post("/api/sites", headers=auth, json={
        "name": "MCP Backlink Fixture", "url": "https://mcp-backlinks.example.org",
    }).json()["id"]
    _, read_only = _token(client, auth, site)
    _, allowed = _token(client, auth, site, allow=True)
    actions = "/api/mcp/action-requests"
    reads = "/api/mcp/read/"
    path = f"/api/sites/{site}/backlinks"

    check = client.post(actions, headers=allowed, json={"site_id": site, "action": "backlink_verify"}).json()
    started = client.post(f"{actions}/{check['id']}/approve", headers=auth).json()
    wait_for_job(client, auth, started["verification_job_id"])
    status = client.post("/api/mcp/action-status", headers=allowed, json={"request_id": check["id"]}).json()
    assert status["verification"]["status"] == "completed" and status["verification"]["counts"]["checked"] == 0

    backlink = {"source_url": "https://example.net/article", "target_url": "/ratgeber",
                "assessment": {"category": "editorial", "editorial": True}}
    body = {"site_id": site, "action": "backlink_save", "backlink": backlink}
    assert client.post(actions, headers=read_only, json=body).status_code == 403
    requested = client.post(actions, headers=allowed, json=body).json()
    assert client.post(actions, headers=allowed, json=body).json()["id"] == requested["id"]
    assert client.get(path, headers=auth).json()["total"] == 0
    approval = f"{actions}/{requested['id']}/approve"
    assert client.post(approval, headers=allowed).status_code == 401
    review = next(row for row in client.get(actions, headers=auth).json() if row["id"] == requested["id"])
    assert review["backlink"]["source_url"] == backlink["source_url"]
    backlink_id = client.post(approval, headers=auth).json()["backlink_id"]
    records = client.post(reads + "get_backlinks", headers=read_only, json={"site_id": site, "category": "editorial"}).json()
    assert records["items"][0]["id"] == backlink_id
    args = {"site_id": site, "backlink_id": backlink_id}
    details = client.post(reads + "get_backlink_evidence", headers=read_only, json=args).json()
    assert details["assessment"]["editorial"] is True and details["occurrences"]["total"] == 0
    assert details["profiles"]["editorial"]["coverage"] == 30 and details["profiles"]["editorial"]["score"] is None
    assert client.post(reads + "get_backlink_history", headers=read_only, json=args).json()["items"] == []
    assert client.post(reads + "get_backlink_intelligence", headers=read_only, json={"site_id": site}).json()["pending"] == 1
    assert client.post(reads + "get_backlink_evidence", headers=read_only,
                       json={**args, "site_id": crawled["site"]["id"]}).status_code == 404

    edit = {**body, "backlink_id": backlink_id, "backlink": {**backlink, "anchor": "Neue Fassung"}}
    request_id = client.post(actions, headers=allowed, json=edit).json()["id"]
    assert client.put(f"{path}/{backlink_id}", headers=auth,
                      json={**backlink, "anchor": "Zwischenzeitlich bearbeitet"}).status_code == 200
    assert client.post(f"{actions}/{request_id}/approve", headers=auth).status_code == 409
    fresh_id = client.post(actions, headers=allowed, json=edit).json()["id"]
    assert client.post(f"{actions}/{fresh_id}/approve", headers=auth).json()["backlink_id"] == backlink_id
    assert client.get(f"{path}/{backlink_id}", headers=auth).json()["anchor"] == "Neue Fassung"


def test_measure_and_priority_mcp_workflow(client, auth, crawled):
    site = crawled["site"]["id"]
    _, readonly = _token(client, auth, site)
    _, allowed = _token(client, auth, site, allow=True)
    reads = "/api/mcp/read/"
    actions = "/api/mcp/action-requests"
    priority = client.post(reads + "get_project_priorities", headers=readonly, json={"site_id": site, "limit": 2})
    assert priority.status_code == 200 and "queue" in priority.json()["data"]
    private = client.post(f"/api/sites/{site}/seo-work", headers=auth, json={
        "kind": "technical", "title": "Planung", "priority": 1,
        "estimated_minutes": 20, "dependency_notes": "private-planungsnotiz"})
    assert private.status_code == 201
    priority = client.post(reads + "get_project_priorities", headers=readonly, json={"site_id": site, "limit": 25})
    work = next(row for row in priority.json()["data"]["active_work"] if row["id"] == private.json()["id"])
    assert work["estimated_minutes"] == 20 and "dependency_notes" not in work
    assert "private-planungsnotiz" not in priority.text
    assert "private-planungsnotiz" in client.get(f"/api/sites/{site}/priorities", headers=auth).text
    assert client.post(reads + "get_project_priorities", headers=readonly, json={"site_id": site + 10000}).status_code == 404
    proposal = {"site_id": site, "action": "measure_create", "measure": {"kind": "technical", "title": "MCP Maßnahme", "priority": 2}}
    assert client.post(actions, headers=readonly, json=proposal).status_code == 403
    request = client.post(actions, headers=allowed, json=proposal).json()
    assert client.post(actions, headers=allowed, json=proposal).json()["id"] == request["id"]
    assert any(row.get("measure", {}).get("title") == "MCP Maßnahme" for row in client.get(actions, headers=auth).json())
    result = client.post(f"{actions}/{request['id']}/approve", headers=auth)
    assert result.status_code == 200
    item_id = result.json()["work_item_id"]
    listing = client.post(reads + "list_seo_measures", headers=readonly, json={"site_id": site}).json()
    assert any(row["id"] == item_id and row["priority"] == 2 for row in listing["items"])
    snapshots = client.post(reads + "get_measure_snapshots", headers=readonly, json={"site_id": site, "work_item_id": item_id})
    assert snapshots.json()["items"] == []
    change = {"site_id": site, "action": "measure_status", "work_item_id": item_id, "status": "completed"}
    requested = client.post(actions, headers=allowed, json=change).json()
    assert client.post(f"{actions}/{requested['id']}/approve", headers=auth).status_code == 200
    assert client.post(reads + "list_seo_measures", headers=readonly, json={"site_id": site}).json()["items"][0]["status"] == "completed"
    deletion = {"site_id": site, "action": "measure_delete", "work_item_id": item_id}
    stale = client.post(actions, headers=allowed, json=deletion).json()
    assert client.patch(f"/api/sites/{site}/seo-work/{item_id}", headers=auth, json={"title": "Geändert"}).status_code == 200
    assert client.post(f"{actions}/{stale['id']}/approve", headers=auth).status_code == 409
    fresh = client.post(actions, headers=allowed, json=deletion).json()
    assert client.post(f"{actions}/{fresh['id']}/approve", headers=auth).status_code == 200
    assert all(row["id"] != item_id for row in client.post(reads + "list_seo_measures", headers=readonly, json={"site_id": site}).json()["items"])
    assert client.post(reads + "list_url_portfolio_runs", headers=readonly, json={"site_id": site}).status_code == 200
    assert client.delete(f"/api/sites/{site}/seo-work/{private.json()['id']}", headers=auth).status_code == 204


def test_extended_read_views_are_project_scoped(client, auth, crawled):
    site = crawled["site"]["id"]
    _, headers = _token(client, auth, site)
    project_views = {
        "research_topic_coverage": "items", "research_questions": "topics", "research_journeys": "items",
        "research_comparisons": "items", "research_asset_briefs": "items", "research_indexing": "items",
        "link_recovery": "items", "image_diagnostics": "pages", "schema_pages": "pages",
        "directory_evidence": "items", "ai_source_stability": "items", "experiments": "items",
        "index_candidates": "items", "search_coverage": "google",
    }
    for view, field in project_views.items():
        path = "/api/mcp/read/get_project_module"
        response = client.post(path, headers=headers, json={"site_id": site, "view": view, "limit": 2})
        assert response.status_code == 200, (view, response.text)
        assert field in response.json()["data"], view
        if view == "research_topic_coverage":
            assert {"sampled_pages", "pages_truncated", "topics_truncated"} <= set(response.json()["data"])
        assert client.post(path, headers=headers, json={"site_id": site + 10000, "view": view}).status_code == 404
    assert client.post("/api/mcp/read/list_schema_templates", headers=headers, json={"site_id": site}).json()["items"] == []
    assert client.post("/api/mcp/read/list_schema_templates", headers=headers, json={"site_id": site + 10000}).status_code == 404
    for view in ("duplicates", "link_opportunities", "link_topics"):
        response = client.post("/api/mcp/read/get_crawl_module", headers=headers,
                               json={"crawl_id": crawled["crawl_id"], "view": view, "limit": 2})
        assert response.status_code == 200, (view, response.text)
        assert response.json()["data"]
        if view == "link_topics":
            assert response.json()["data"]["crawl_id"] == crawled["crawl_id"]
            assert "truncated" in response.json()["data"]
            assert client.post("/api/mcp/read/get_crawl_module", headers=headers,
                               json={"crawl_id": crawled["crawl_id"] + 100000, "view": view}).status_code == 404


def test_project_activity_is_scoped_and_excludes_sensitive_payloads(client, auth, crawled):
    site = crawled["site"]["id"]
    _, headers = _token(client, auth, site)
    other = client.post("/api/sites", headers=auth, json={"name": "Other", "url": "https://other-mcp.example.org"}).json()["id"]
    with session_scope() as db:
        owner_id = db.get(Site, site).owner_id
        for selected in (site, other):
            db.add(Alert(site_id=selected, title=f"alert-{selected}", message="secret-message", data={"secret": "hidden"}))
            db.add(Job(site_id=selected, owner_id=owner_id, kind="fixture", status="completed", result={"secret": "hidden"}))
            db.add(PageSpeedResult(site_id=selected, owner_id=owner_id, url=f"https://site-{selected}.example/",
                                   strategy="mobile", source="psi_api", data={"scores": {"performance": 90}, "secret": "hidden"}))
    path = "/api/mcp/read/list_project_activity"
    for kind in ("jobs", "alerts", "pagespeed"):
        response = client.post(path, headers=headers, json={"site_id": site, "kind": kind, "limit": 1})
        assert response.status_code == 200 and len(response.json()["items"]) <= 1
        assert client.post(path, headers=headers, json={"site_id": other, "kind": kind}).status_code == 404
        assert all("result" not in item and "data" not in item for item in response.json()["items"])
        assert "secret" not in response.text and f"site-{other}.example" not in response.text
        if kind == "alerts":
            assert response.json()["items"][0]["title"] == f"alert-{site}"
        if kind == "pagespeed":
            assert response.json()["items"][0]["scores"]["performance"] == 90
    assert client.post(path, headers=headers, json={"site_id": site, "kind": "other"}).status_code == 422
    assert client.post(path, headers=headers, json={"site_id": site, "kind": "jobs", "limit": 101}).status_code == 422


def test_catalog_views_on_empty_project_are_readable(client, auth):
    from app.mcp_workspace import PROJECT_VIEWS

    site = client.post("/api/sites", headers=auth, json={"name": "MCP catalog", "url": "https://catalog-mcp.example.org"}).json()["id"]
    _, headers = _token(client, auth, site)
    failures = []
    for view in PROJECT_VIEWS:
        response = client.post("/api/mcp/read/get_project_module", headers=headers,
                               json={"site_id": site, "view": view, "limit": 2})
        if view == "geo_draft" and response.status_code == 422:
            continue  # The underlying draft requires a completed crawl.
        if response.status_code != 200 or response.json().get("view") != view:
            failures.append((view, response.status_code, response.text))
    assert not failures
