"""The MCP entrypoint is strictly read-only and cannot leak credentials on redirects."""
from __future__ import annotations

import asyncio
import os
import socket
import sys
from datetime import date
from pathlib import Path
from threading import Thread

import httpx
import pytest
import uvicorn

from app import mcp_server as m
from app.db import session_scope
from app.models import GscRow, SearchProviderSnapshot


@pytest.mark.asyncio
async def test_managed_client_analyzes_supplied_text_without_contacting_api(monkeypatch):
    monkeypatch.setenv("SEO_MCP_API_TOKEN", m.TOKEN_PREFIX + "a" * 43)
    monkeypatch.setenv("SEO_MCP_API_URL", "https://example.invalid")

    def unexpected_http(*args, **kwargs):
        pytest.fail("A local text analysis attempted an HTTP call")

    monkeypatch.setattr(m.httpx, "AsyncClient", unexpected_http)
    result = await m._bridge(m.compare_supplied_wdf_idf)("Küchenplanung und Licht", ["Küchenplanung und Beratung"])
    assert result["terms"]
    optimized = await m._bridge(m.analyze_supplied_content)("Küchenplanung und Licht", "Küchenplanung")
    assert optimized


@pytest.mark.parametrize("url", [
    "https://127.0.0.1:8000", "http://example.com:8000", "http://127.0.0.1",
    "http://127.0.0.1:8000/path", "http://127.0.0.1:8000?q=1",
    "http://user:pass@127.0.0.1:8000", "http://127.0.0.1:8000#fragment",
    "http://169.254.169.254:8000",
])
def test_reject_nonlocal_or_ambiguous_api(url):
    with pytest.raises(ValueError):
        m.local_api_origin(url)


def test_local_origins():
    assert m.local_api_origin("http://127.0.0.1:8000") == "http://127.0.0.1:8000"
    assert m.local_api_origin("http://[::1]:8080") == "http://[::1]:8080"


def test_token_required(monkeypatch):
    monkeypatch.delenv("SEO_MCP_API_TOKEN", raising=False)
    with pytest.raises(ValueError):
        m.api_config()


@pytest.mark.asyncio
async def test_readonly_paths_auth_and_redirect(monkeypatch):
    seen = []

    async def handler(request):
        seen.append(request)
        if request.url.path.endswith("/redirect"):
            return httpx.Response(302, headers={"location": "https://evil.example/steal"})
        return httpx.Response(200, json={"items": [{"id": 2}]})

    transport = httpx.MockTransport(handler)
    original = httpx.AsyncClient

    def client_factory(*args, **kwargs):
        assert kwargs["follow_redirects"] is False and kwargs["trust_env"] is False
        return original(*args, transport=transport, **kwargs)

    monkeypatch.setenv("SEO_MCP_API_TOKEN", "test-local-user-token")
    monkeypatch.setenv("SEO_MCP_API_URL", "http://127.0.0.1:8000")
    monkeypatch.setattr(m.httpx, "AsyncClient", client_factory)
    assert await m.get_backlinks(2) == {"items": [{"id": 2}]}
    assert seen[0].method == "GET"
    assert seen[0].headers["authorization"] == "Bearer test-local-user-token"
    assert seen[0].url.path == "/api/sites/2/backlinks"
    assert await m.get_bing_snapshots(2, limit=10) == {"items": [{"id": 2}]}
    assert seen[1].url.path == "/api/sites/2/bing/snapshots"
    assert seen[1].url.params["limit"] == "10"
    assert await m.get_bing_snapshot(2, 7) == {"items": [{"id": 2}]}
    assert seen[2].url.path == "/api/sites/2/bing/snapshots/7"
    with pytest.raises(ValueError):
        await m.api_get("/api/redirect")
    assert len(seen) == 4
    with pytest.raises(ValueError):
        await m.api_get("/api/sites/../settings")
    assert len(seen) == 4


@pytest.mark.asyncio
async def test_wrong_type_and_limits_without_http(monkeypatch):
    monkeypatch.setenv("SEO_MCP_API_TOKEN", "token")
    with pytest.raises(ValueError):
        await m.get_crawl_pages(1, limit=101)
    with pytest.raises(ValueError):
        await m.get_crawl_issues(-1)
    with pytest.raises(ValueError):
        await m.get_gsc_insights(1, days=181)
    with pytest.raises(ValueError):
        await m.get_crawl_rule(1, "../sites")
    with pytest.raises(ValueError):
        await m.get_crawl_rule(1, "geo_snippet_limited", page=0)
    with pytest.raises(ValueError):
        await m.get_crawl_links(1, kind="live")
    with pytest.raises(ValueError):
        await m.compare_crawl_history(1, 2, url_limit=101)


@pytest.mark.asyncio
async def test_content_topics_mcp_reads_bounded_saved_evidence(monkeypatch):
    calls = []

    async def fake_get(path, params=None):
        calls.append((path, params))
        return {"has_data": True, "crawl_id": 9, "eligible_rows": 20, "truncated": True,
                "groups": [{"term": "kitchen", "examples": [{"url": str(i)} for i in range(3)]}],
                "questions": [{"text": "How?"}, {"text": "Why?"}], "total_questions": 2,
                "similar_title_pairs": [{"url": "a", "other_url": "b"}], "total_similar_title_pairs": 1}

    monkeypatch.setattr(m, "api_get", fake_get)
    result = await m.get_project_module(4, m.ProjectView.CONTENT_TOPICS, limit=1)
    assert calls == [("/api/sites/4/content-intelligence/topics", {"limit": 25})]
    assert result["truncated"] is True
    assert result["data"]["truncated"] is True
    assert len(result["data"]["groups"][0]["examples"]) == 1
    assert len(result["data"]["questions"]) == 1
    assert result["data"]["similar_title_pairs"][0]["other_url"] == "b"


@pytest.mark.asyncio
async def test_crawl_tools_use_saved_data_and_enforce_rest_ownership(client, auth, crawled, monkeypatch):
    seen = []
    real_client = httpx.AsyncClient
    app_transport = httpx.ASGITransport(app=client.app)

    async def record(request):
        seen.append((request.method, request.url.path))
        return await app_transport.handle_async_request(request)

    def local_client(*args, **kwargs):
        return real_client(*args, transport=httpx.MockTransport(record), **kwargs)

    monkeypatch.setattr(m.httpx, "AsyncClient", local_client)
    monkeypatch.setenv("SEO_MCP_API_TOKEN", auth["Authorization"].split()[1])
    crawl_id = crawled["crawl_id"]
    site_id = crawled["site"]["id"]
    stored = client.get(f"/api/sites/{site_id}/crawls", headers=auth).json()
    history = await m.list_crawl_history(site_id, limit=1)
    assert history == {"items": stored[:1], "truncated": len(stored) > 1, "source_limit_reached": False}
    compared = await m.compare_crawl_history(crawl_id, crawl_id, url_limit=1)
    assert compared["current"]["id"] == crawl_id and compared["added_count"] == 0
    pages = await m.get_crawl_pages(crawl_id, limit=1)
    page_id = pages["items"][0]["id"]
    metadata = await m.get_crawled_page_metadata(crawl_id, page_id)
    assert metadata == pages["items"][0] and "data" not in metadata
    rule = await m.get_crawl_rule(crawl_id, "redirect_loop", limit=1)
    assert rule["rule"]["id"] == "redirect_loop" and rule["rule"]["classification"]
    assert rule["total"] >= 1 and len(rule["items"]) == 1
    links = await m.get_crawl_links(crawl_id, kind="internal", limit=1)
    assert len(links["items"]) == 1 and links["items"][0]["internal"]
    added = client.post(f"/api/sites/{site_id}/competitors", headers=auth, json={
        "name": "MCP portfolio fixture", "url": "https://example.net/company/",
    })
    assert added.status_code == 201
    portfolio = await m.list_competitor_portfolio(site_id, limit=1)
    assert portfolio["page"] == 1 and portfolio["per_page"] == 1
    assert portfolio["items"][0]["name"] == "MCP portfolio fixture" and "url" not in portfolio["items"][0]
    assert await m.get_sitemap_history(site_id)
    assert "field_coverage" in await m.get_saved_pagespeed_summary(site_id)
    assert "items" in await m.list_report_snapshots(site_id)
    created = client.post(f"/api/sites/{site_id}/seo-work", headers=auth, json={
        "kind": "content", "title": "MCP work fixture", "notes": "private memo", "target_url": f"{crawled['base']}/",
    })
    assert created.status_code == 201
    work = await m.list_seo_work_status(site_id, limit=1)
    assert work["items"][0]["title"] == "MCP work fixture" and "notes" not in work["items"][0]
    log_data = await m.get_log_status_totals(site_id)
    assert "status_counts" in log_data and "top_404" not in log_data
    redirects = await m.list_crawl_redirect_chains(crawl_id, limit=1)
    assert len(redirects["items"]) == 1 and redirects["items"][0]["loop"]
    assert redirects["truncated"] == (redirects["total"] > 1)
    for path in ("old-one", "old-two"):
        response = client.post(f"/api/sites/{site_id}/redirects", headers=auth, json={
            "source_url": f"{crawled['base']}/{path}", "target_url": f"{crawled['base']}/",
            "note": "private draft note",
        })
        assert response.status_code == 201
    drafts = await m.list_redirect_draft_status(site_id, limit=1)
    assert drafts["truncated"] and len(drafts["items"]) == 1
    assert drafts["items"][0]["state"] == "proposed"
    assert set(drafts["items"][0]) == {"id", "state", "origin", "status_code", "updated_at"}
    monitor = client.post(f"/api/sites/{site_id}/monitors", headers=auth, json={
        "kind": "uptime", "name": "private monitor label", "enabled": False,
    })
    assert monitor.status_code == 201
    status = await m.list_monitor_status(site_id)
    stored_monitor = next(item for item in status["items"] if item["id"] == monitor.json()["id"])
    assert stored_monitor["enabled"] is False
    assert stored_monitor["last_run"] is None
    assert set(stored_monitor) == {"id", "kind", "enabled", "last_status", "last_run", "next_run"}
    start, end = date(2026, 11, 23), date(2026, 11, 26)
    with session_scope() as db:
        db.add(GscRow(site_id=site_id, dataset="query_page", query="Fixture", day=start, clicks=0, impressions=12, position=5))
        for operation, data in (
            ("traffic", [{"Date": "2026-11-24", "Clicks": 3}]),
            ("queries", [
                {"Date": "2026-11-23", "Query": "Fixture", "Clicks": 3, "Impressions": 9},
                {"Date": "2026-11-23", "Query": "Fixture second", "Clicks": 1, "Impressions": 8},
            ]),
        ):
            db.add(SearchProviderSnapshot(site_id=site_id, provider="bing", operation=operation,
                                          property_url=crawled["base"], parameters={}, payload={"data": data}))
    comparison = await m.get_saved_search_performance(site_id, start, end)
    assert comparison["requested_period"] == {"start": "2026-11-23", "end": "2026-11-26"}
    assert comparison["google"]["series"][0]["clicks"] == 0
    assert comparison["bing"]["series"][0]["date"] == "2026-11-24"
    assert comparison["bing"]["series"][0]["impressions"] is None and "combined" not in comparison
    dimensions = await m.list_saved_search_performance_dimensions(site_id, start, end, q="Fixture", limit=1)
    assert not dimensions["google"]["truncated"] and dimensions["bing"]["truncated"]
    assert dimensions["google"]["items"][0]["clicks"] == 0 and dimensions["bing"]["items"][0]["clicks"] == 3
    only_bing = await m.get_saved_search_performance(site_id, start, end, provider="bing")
    assert "google" not in only_bing and only_bing["provider"] == "bing" and only_bing["bing"]["series"]
    only_google = await m.list_saved_search_performance_dimensions(site_id, start, end, provider="google")
    assert "bing" not in only_google and only_google["google"]["items"]
    capabilities = await m.get_search_capabilities()
    assert {item["key"] for item in capabilities["items"]} >= {"performance", "device_country", "combined"}
    num_requests = len(seen)
    with pytest.raises(ValueError, match="1–90 days"):
        await m.get_saved_search_performance(site_id, start, date(2027, 11, 26))
    with pytest.raises(ValueError, match="1..25"):
        await m.list_saved_search_performance_dimensions(site_id, start, end, limit=26)
    assert len(seen) == num_requests

    foreign = client.post("/api/auth/register", json={"email": "mcp-other@example.com", "password": "other mcp password"})
    assert foreign.status_code == 201
    monkeypatch.setenv("SEO_MCP_API_TOKEN", foreign.json()["access_token"])
    for tool, args in (
        (m.list_crawl_history, (site_id,)),
        (m.compare_crawl_history, (crawl_id, crawl_id)),
        (m.get_crawled_page_metadata, (crawl_id, page_id)),
        (m.get_crawl_rule, (crawl_id, "redirect_loop")),
        (m.get_crawl_links, (crawl_id,)),
        (m.list_competitor_portfolio, (site_id,)),
        (m.get_sitemap_history, (site_id,)),
        (m.get_saved_pagespeed_summary, (site_id,)),
        (m.list_report_snapshots, (site_id,)),
        (m.list_seo_work_status, (site_id,)),
        (m.get_log_status_totals, (site_id,)),
        (m.list_crawl_redirect_chains, (crawl_id,)),
        (m.list_redirect_draft_status, (site_id,)),
        (m.list_monitor_status, (site_id,)),
        (m.get_project_module, (site_id, m.ProjectView.CONTENT_TOPICS)),
        (m.get_saved_search_performance, (site_id, start, end)),
        (m.list_saved_search_performance_dimensions, (site_id, start, end)),
    ):
        with pytest.raises(ValueError, match="resource not accessible"):
            await tool(*args)
    assert all(method == "GET" for method, _ in seen)


def test_mcp_tool_registration_if_installed():
    pytest.importorskip("mcp")
    server = m.build_server()
    assert server is not None


@pytest.mark.asyncio
async def test_stdio_client_reads_fixture_crawl_and_audit(client, auth, crawled):
    sdk = pytest.importorskip("mcp")
    site_id = crawled["site"]["id"]
    stored = client.get(f"/api/sites/{site_id}/crawls", headers=auth).json()
    expected_topics = client.get(f"/api/sites/{site_id}/content-intelligence/topics", headers=auth).json()
    period = {"start": "2026-11-23", "end": "2026-11-26"}
    performance_route = f"/api/sites/{site_id}/search-performance"
    expected_performance = client.get(performance_route, params=period, headers=auth).json()
    expected_dimensions = client.get(f"{performance_route}/dimensions", params={**period, "limit": 1}, headers=auth).json()
    issued = client.post("/api/mcp/tokens", headers=auth, json={"site_id": site_id, "name": "Stdio fixture"})
    assert issued.status_code == 201
    server = uvicorn.Server(uvicorn.Config(client.app, lifespan="off", log_level="error", access_log=False))
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        port = listener.getsockname()[1]
        thread = Thread(target=server.run, kwargs={"sockets": [listener]}, daemon=True)
        thread.start()
        try:
            async with asyncio.timeout(30):
                while not server.started:
                    await asyncio.sleep(0.01)
                env = {key: os.environ[key] for key in ("PATH", "PYTHONPATH") if key in os.environ}
                env.update(SEO_MCP_API_URL=f"http://127.0.0.1:{port}", SEO_MCP_API_TOKEN=auth["Authorization"].split()[1])
                params = sdk.StdioServerParameters(
                    command=sys.executable, args=["-m", "app.mcp_server"],
                    cwd=Path(__file__).resolve().parents[1], env=env,
                )
                async with sdk.stdio_client(params) as streams, sdk.ClientSession(streams[0], streams[1]) as session:
                    await session.initialize()
                    tools = {tool.name for tool in (await session.list_tools()).tools}
                    assert {"list_crawl_history", "get_crawl_rule", "get_crawl_links", "get_bing_snapshot"} <= tools
                    history = await session.call_tool("list_crawl_history", {"site_id": site_id, "limit": 1})
                    assert not history.is_error and history.structured_content["items"] == stored[:1]
                    result = await session.call_tool(
                        "get_crawl_rule", {"crawl_id": crawled["crawl_id"], "rule_id": "redirect_loop", "limit": 1},
                    )
                    assert not result.is_error and result.structured_content["total"] >= 1
                    portfolio = await session.call_tool("list_competitor_portfolio", {"site_id": site_id, "limit": 1})
                    assert not portfolio.is_error and portfolio.structured_content["per_page"] == 1
                    redirects = await session.call_tool("list_crawl_redirect_chains", {"crawl_id": crawled["crawl_id"], "limit": 1})
                    assert not redirects.is_error and redirects.structured_content["items"][0]["loop"]
                    monitor_status = await session.call_tool("list_monitor_status", {"site_id": site_id})
                    assert not monitor_status.is_error and monitor_status.structured_content["source"] == "saved_monitor_status"
                    performance = await session.call_tool("get_saved_search_performance", {"site_id": site_id, **period})
                    assert not performance.is_error
                    assert performance.structured_content == {**expected_performance, "requested_period": period, "provider": "both"}
                    dimensions = await session.call_tool("list_saved_search_performance_dimensions", {"site_id": site_id, **period, "limit": 1})
                    assert not dimensions.is_error
                    assert dimensions.structured_content == {**expected_dimensions, "requested_period": period, "provider": "both"}
                env["SEO_MCP_API_TOKEN"] = issued.json()["token"]
                params = sdk.StdioServerParameters(
                    command=sys.executable, args=["-m", "app.mcp_server"],
                    cwd=Path(__file__).resolve().parents[1], env=env,
                )
                async with sdk.stdio_client(params) as streams, sdk.ClientSession(streams[0], streams[1]) as session:
                    await session.initialize()
                    result = await session.call_tool("get_saved_search_performance", {"site_id": site_id, **period})
                    assert not result.is_error and result.structured_content == {**expected_performance, "requested_period": period, "provider": "both"}
                    module = await session.call_tool("get_project_module", {"site_id": site_id, "view": "tracking_rendering"})
                    assert not module.is_error and module.structured_content["view"] == "tracking_rendering"
                    topics = await session.call_tool("get_project_module", {"site_id": site_id, "view": "content_topics", "limit": 2})
                    assert not topics.is_error
                    assert topics.structured_content["data"]["crawl_id"] == expected_topics["crawl_id"]
                    assert len(topics.structured_content["data"]["groups"]) <= 2
                    assert "total_similar_title_pairs" in topics.structured_content["data"]
                    denied = await session.call_tool("request_project_crawl", {"site_id": site_id})
                    assert denied.is_error
                    assert client.delete(f"/api/mcp/tokens/{issued.json()['id']}", headers=auth).status_code == 204
                    result = await session.call_tool("get_saved_search_performance", {"site_id": site_id, **period})
                    assert result.is_error
        finally:
            server.should_exit = True
            thread.join(timeout=5)
