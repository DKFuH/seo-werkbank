"""Normalized Bing history: idempotent import, rebuild, quota handling, monitor and combined view (#77)."""
from __future__ import annotations

import asyncio
from datetime import date

import httpx
import pytest
from sqlalchemy import func, select

from app.api.search_performance import combine
from app.db import session_scope
from app.integrations import bing
from app.models import GscRow, Monitor, SearchProviderRow, SearchProviderSnapshot, Site
from app.services import bing_history, search_capabilities
from app.services.monitoring import run_monitor


def _site(db, url: str = "https://history.example/") -> Site:
    site = db.scalar(select(Site).where(Site.url == url))
    if site is None:
        from app.models import User

        owner = db.scalar(select(User).order_by(User.id).limit(1))
        site = Site(owner_id=owner.id, name="History", url=url, domain=url.split("/")[2])
        db.add(site)
        db.flush()
    return site


def _snapshot(db, site_id: int, operation: str, data: list) -> SearchProviderSnapshot:
    snapshot = SearchProviderSnapshot(site_id=site_id, provider="bing", operation=operation,
                                      property_url="https://history.example/", parameters={}, payload={"data": data})
    db.add(snapshot)
    db.flush()
    return snapshot


def _rows(db, site_id: int, dimension: str | None = None) -> list[SearchProviderRow]:
    scope = [SearchProviderRow.site_id == site_id]
    if dimension:
        scope.append(SearchProviderRow.dimension == dimension)
    return list(db.scalars(select(SearchProviderRow).where(*scope).order_by(SearchProviderRow.period_start)))


def _clean(db, site_id: int) -> None:
    for model in (SearchProviderRow, SearchProviderSnapshot):
        for row in db.scalars(select(model).where(model.site_id == site_id)):
            db.delete(row)
    db.flush()


@pytest.fixture(autouse=True)
def _leave_shared_site_clean(request):
    """Other modules read Bing data of the shared fixture site; never leave history behind."""
    yield
    if "crawled" in request.fixturenames:
        site_id = request.getfixturevalue("crawled")["site"]["id"]
        with session_scope() as db:
            _clean(db, site_id)
            for row in db.scalars(select(GscRow).where(GscRow.site_id == site_id, GscRow.query == "combo")):
                db.delete(row)


def test_import_is_idempotent_keeps_weeks_and_null(client, auth):
    with session_scope() as db:
        site = _site(db, "https://idempotent.example/")
        _clean(db, site.id)
        traffic = _snapshot(db, site.id, "traffic", [
            {"Date": "/Date(1763856000000)/", "Clicks": 3, "Impressions": 40},
            {"Date": "/Date(1763942400000)/", "Clicks": 2},  # impressions missing → NULL, not 0
        ])
        queries = _snapshot(db, site.id, "queries", [
            {"Date": "/Date(1763856000000)/", "Query": "küche", "Clicks": 5, "Impressions": 70, "AvgImpressionPosition": 4.5},
        ])
        first = bing_history.import_snapshot(db, traffic)
        bing_history.import_snapshot(db, queries)
        again = bing_history.import_snapshot(db, traffic)
        assert first.inserted == 2 and again.inserted == 0 and again.unchanged == 2
        days = _rows(db, site.id, "total")
        assert len(days) == 2 and {r.granularity for r in days} == {"day"}
        assert days[1].impressions is None and days[1].clicks == 2
        weekly = _rows(db, site.id, "query")
        assert len(weekly) == 1 and weekly[0].granularity == "week"
        assert (weekly[0].period_end - weekly[0].period_start).days == 6 and weekly[0].clicks == 5


def test_newer_snapshot_wins_and_conflicts_are_counted(client, auth):
    with session_scope() as db:
        site = _site(db, "https://conflict.example/")
        _clean(db, site.id)
        old = _snapshot(db, site.id, "traffic", [{"Date": "2026-11-01", "Clicks": 1, "Impressions": 10}])
        new = _snapshot(db, site.id, "traffic", [
            {"Date": "2026-11-01", "Clicks": 4, "Impressions": 12},
            {"Date": "2026-11-02", "Clicks": 1, "Impressions": 5},
            {"Date": "2026-11-02", "Clicks": 2, "Impressions": 5},  # conflict inside one snapshot
            {"Date": "kaputt", "Clicks": 1},
        ])
        bing_history.import_snapshot(db, new)
        replay = bing_history.import_snapshot(db, old)
        assert replay.skipped_older == 1
        stats = bing_history.import_snapshot(db, new)
        assert stats.conflicts == 1 and stats.invalid == 1
        rows = _rows(db, site.id, "total")
        assert [(r.period_start, r.clicks) for r in rows] == [(date(2026, 11, 1), 4)]


def test_rebuild_reads_snapshots_without_api_and_keeps_them(client, auth, crawled, monkeypatch):
    site_id = crawled["site"]["id"]
    with session_scope() as db:
        _clean(db, site_id)
        _snapshot(db, site_id, "traffic", [{"Date": "2026-10-01", "Clicks": 2, "Impressions": 20}])
        _snapshot(db, site_id, "pages", [{"Date": "2026-10-01", "Query": "https://history.example/a", "Clicks": 1,
                                          "Impressions": 9},
                                         {"Date": "2026-10-01", "Query": "javascript:alert(1)", "Clicks": 1}])

    async def no_api(*args, **kwargs):
        raise AssertionError("rebuild must not call Bing")

    monkeypatch.setattr(bing, "call", no_api)
    for _ in range(2):
        response = client.post(f"/api/sites/{site_id}/bing/history/rebuild", headers=auth)
        assert response.status_code == 200, response.text
    body = response.json()
    assert body["snapshots"] == 2 and body["inserted"] == 0 and body["invalid"] == 1
    with session_scope() as db:
        assert db.scalar(select(func.count()).select_from(SearchProviderSnapshot)
                         .where(SearchProviderSnapshot.site_id == site_id)) == 2
        assert len(_rows(db, site_id)) == 2
    coverage = client.get(f"/api/sites/{site_id}/search-performance/coverage", headers=auth).json()
    dims = {item["dimension"]: item for item in coverage["bing"]["items"]}
    assert dims["page"]["granularity"] == "week" and dims["total"]["rows"] == 1
    performance = client.get(f"/api/sites/{site_id}/search-performance", headers=auth,
                             params={"start": "2026-09-01", "end": "2026-10-31"}).json()
    assert performance["bing"]["series"] == [{"date": "2026-10-01", "clicks": 2.0, "impressions": 20.0,
                                              "position": None, "ctr": 0.1}]
    pages = client.get(f"/api/sites/{site_id}/search-performance/dimensions", headers=auth,
                       params={"dimension": "page", "start": "2026-09-01", "end": "2026-10-31"}).json()
    assert pages["bing"]["source"] == "history" and pages["bing"]["items"][0]["key"] == "https://history.example/a"


def test_history_endpoints_are_tenant_scoped(client, crawled):
    other = client.post("/api/auth/register", json={"email": "bing-history-other@example.com",
                                                   "password": "correct horse battery"})
    headers = {"Authorization": "Bearer " + other.json()["access_token"]}
    site_id = crawled["site"]["id"]
    for method, path in (("post", "bing/history/rebuild"), ("post", "bing/history/sync"), ("get", "bing/history/coverage"),
                         ("get", "search-performance/coverage"), ("get", "search-performance/combined")):
        assert getattr(client, method)(f"/api/sites/{site_id}/{path}", headers=headers).status_code == 404, path


def test_quota_error_does_not_leak_key(monkeypatch):
    real_client = httpx.AsyncClient

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(429, json={"Message": f"throttled {request.url}"})

    monkeypatch.setattr(bing.httpx, "AsyncClient", lambda **kw: real_client(transport=httpx.MockTransport(handler)))
    with pytest.raises(bing.BingQuotaError) as error:
        asyncio.run(bing.sites({"api_key": "super-secret-key"}))
    assert "super-secret-key" not in str(error.value) and "429" in str(error.value)
    assert bing._is_quota_error(400, {"ErrorCode": "ThrottleUser"})
    assert not bing._is_quota_error(400, {"ErrorCode": 3})


def test_bing_monitor_syncs_and_records_quota(client, auth, crawled, monkeypatch):
    site_id = crawled["site"]["id"]
    property_url = crawled["site"]["url"]
    calls = []

    async def fake_sites(settings):
        return [{"url": property_url, "verified": True}]

    async def fake_read(settings, site_url, operation, **kwargs):
        calls.append(operation)
        return {"data": [{"Date": "2026-08-03", "Query": "https://x.example/" if operation == "pages" else "küche",
                          "Clicks": 1, "Impressions": 3}]}

    monkeypatch.setattr(bing, "sites", fake_sites)
    monkeypatch.setattr(bing, "read_intelligence", fake_read)
    created = client.post(f"/api/sites/{site_id}/monitors", headers=auth, json={"kind": "bing", "enabled": False})
    assert created.status_code == 201, created.text
    monitor_id = created.json()["id"]
    assert asyncio.run(run_monitor(monitor_id))["status"] == "ok"
    assert calls == ["traffic", "queries", "pages"]
    with session_scope() as db:
        state = db.get(Monitor, monitor_id).state
        assert state["last_success_at"] and state["last_error"] is None

    async def quota(*args, **kwargs):
        raise bing.BingQuotaError("Bing Webmaster API: Kontingent erschöpft oder gedrosselt (HTTP 429).")

    monkeypatch.setattr(bing, "sites", quota)
    assert asyncio.run(run_monitor(monitor_id))["status"] == "problem"
    with session_scope() as db:
        state = db.get(Monitor, monitor_id).state
        assert "Kontingent" in state["last_error"] and state["last_success_at"]
    coverage = client.get(f"/api/sites/{site_id}/search-performance/coverage", headers=auth).json()["bing"]
    assert coverage["last_error"] and coverage["last_success_at"]
    client.delete(f"/api/monitors/{monitor_id}", headers=auth)


def test_combined_uses_only_common_complete_days_and_no_position():
    google = {date(2026, 11, d): (10.0, 100.0) for d in range(1, 6)}
    bing_days = {date(2026, 11, 3): (2.0, 20.0), date(2026, 11, 4): (1.0, None), date(2026, 11, 9): (5.0, 50.0)}
    result = combine(google, bing_days)
    assert result["days"] == 1 and result["from"] == result["to"] == date(2026, 11, 3)
    assert result["total"] == {"clicks": 12.0, "impressions": 120.0, "ctr": 0.1}
    assert result["position"] is None and "position" not in result["total"]
    empty = combine(google, {date(2026, 12, 1): (1.0, 2.0)})
    assert empty["total"] is None and "überschneiden" in empty["reason"]
    assert "fehlen" in combine(google, {})["reason"]


def test_combined_endpoint(client, auth, crawled):
    site_id = crawled["site"]["id"]
    with session_scope() as db:
        _clean(db, site_id)
        db.add(GscRow(site_id=site_id, dataset="query_page", query="combo", day=date(2026, 7, 1), clicks=4, impressions=40))
        bing_history.import_snapshot(db, _snapshot(db, site_id, "traffic", [{"Date": "2026-07-01", "Clicks": 1,
                                                                             "Impressions": 10}]))
    body = client.get(f"/api/sites/{site_id}/search-performance/combined", headers=auth,
                      params={"start": "2026-06-15", "end": "2026-07-15"}).json()
    assert body["total"] == {"clicks": 5.0, "impressions": 50.0, "ctr": 0.1} and body["position"] is None


def test_capability_matrix_matches_docs(client, auth):
    from pathlib import Path

    doc = (Path(__file__).resolve().parents[2] / "docs" / "BING_PARITY_PLAN.md").read_text(encoding="utf-8")
    start, end = doc.index(search_capabilities.DOC_START), doc.index(search_capabilities.DOC_END)
    assert doc[start + len(search_capabilities.DOC_START):end].strip() == search_capabilities.markdown()
    items = client.get("/api/search-capabilities", headers=auth).json()["items"]
    assert all(item[p]["status"] in search_capabilities.STATUSES for item in items for p in ("google", "bing"))
