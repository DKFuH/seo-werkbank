from datetime import date

from app.db import session_scope
from app.models import GscRow, SearchProviderSnapshot


def test_comparison_keeps_provider_buckets_sparse_and_project_scoped(client, auth):
    site = client.post("/api/sites", headers=auth, json={
        "name": "Search performance", "url": "https://performance.example/",
    }).json()
    site_id = site["id"]
    route = f"/api/sites/{site_id}/search-performance"
    assert client.get(route, headers=auth).json()["bing"]["series"] == []

    with session_scope() as db:
        db.add_all([
            GscRow(site_id=site_id, dataset="query_page", day=date(2026, 11, 23), clicks=0, impressions=15, position=4),
            GscRow(site_id=site_id, dataset="country", day=date(2026, 11, 23), clicks=99, impressions=99, position=1),
            GscRow(site_id=site_id, dataset="query_page", day=date(2026, 11, 25), clicks=4, impressions=20, position=6),
            GscRow(site_id=site_id, dataset="query_page", day=date(2026, 11, 25), clicks=0, impressions=20, position=None),
        ])
        for _ in range(2):
            db.add(SearchProviderSnapshot(site_id=site_id, provider="bing", operation="traffic",
                                          property_url=site["url"], parameters={}, payload={"data": [
                {"Date": "2026-11-23", "Clicks": 10, "Impressions": 70},
                {"Date": "2026-11-23", "Clicks": 10, "Impressions": 70},
                {"Date": "2026-11-24", "Clicks": 4},
                {"Date": "2026-11-26", "Clicks": 5, "Impressions": 80},
                {"Date": "2026-11-26", "Clicks": 6, "Impressions": 80},
                {"Date": "/Date(999999999999999999999)/", "Clicks": 500},
            ]}))
    response = client.get(route, headers=auth, params={"start": "2026-11-23", "end": "2026-11-26"})
    assert response.status_code == 200
    result = response.json()
    assert "combined" not in result
    google, bing = result["google"]["series"], result["bing"]["series"]
    assert [row["date"] for row in google] == ["2026-11-23", "2026-11-25"]
    assert google[0]["clicks"] == 0 and google[0]["impressions"] == 15
    assert google[1]["position"] == 6 and google[1]["ctr"] == 0.1
    assert [row["date"] for row in bing] == ["2026-11-23", "2026-11-24"]
    assert bing[0]["clicks"] == 10 and bing[0]["position"] is None
    assert bing[1]["impressions"] is None and bing[1]["ctr"] is None
    assert result["bing"]["conflicting_dates"] == 1
    disjoint = client.get(route, headers=auth, params={"start": "2026-11-25", "end": "2026-11-25"}).json()
    assert len(disjoint["google"]["series"]) == 1 and not disjoint["bing"]["series"]
    assert client.get(route, headers=auth, params={"start": "2026-11-26", "end": "2026-11-23"}).status_code == 422
    other = client.post("/api/auth/register", json={
        "email": "search-performance-other@example.com", "password": "correct horse battery",
    })
    foreign = {"Authorization": f"Bearer {other.json()['access_token']}"}
    assert client.get(route, headers=foreign).status_code == 404


def test_query_and_page_drilldown_preserves_snapshot_scope_and_safe_csv(client, auth):
    site = client.post("/api/sites", headers=auth, json={
        "name": "Search dimensions", "url": "https://dimensions.example/",
    }).json()
    site_id = site["id"]
    route = f"/api/sites/{site_id}/search-performance/dimensions"
    with session_scope() as db:
        db.add(GscRow(site_id=site_id, dataset="query_page", query="=Example", page=site["url"],
                      day=date(2026, 11, 23), clicks=0, impressions=20, position=2))
        db.add(SearchProviderSnapshot(site_id=site_id, provider="bing", operation="queries",
                                      property_url=site["url"], parameters={}, payload={"data": [
            {"Query": "=Example", "Date": "2026-11-23", "Clicks": 1, "Impressions": 10, "AvgImpressionPosition": 5},
            {"Query": "=Example", "Date": "2026-11-23", "Clicks": 1, "Impressions": 10, "AvgImpressionPosition": 5},
            {"Query": "=Example", "Date": "2026-11-30", "Clicks": 2, "Impressions": 30, "AvgImpressionPosition": 9},
            {"Query": "=Example", "Date": "2026-12-01", "Clicks": 999, "Impressions": 1000},
            {"Query": "Other", "Date": "2026-11-30", "Impressions": 10, "AvgImpressionPosition": 9},
        ]}))
        db.add(SearchProviderSnapshot(site_id=site_id, provider="bing", operation="pages",
                                      property_url=site["url"], parameters={}, payload={"data": [
            {"Query": site["url"], "Date": "2026-11-23", "Clicks": 2, "Impressions": 20},
            {"Query": "unsupported:invalid", "Date": "2026-11-23", "Clicks": 30, "Impressions": 40},
        ]}))
    params = {"q": "=Example", "start": "2026-11-23", "end": "2026-11-30"}
    result = client.get(route, headers=auth, params=params).json()
    assert result["google"]["items"][0]["clicks"] == 0
    bing = result["bing"]["items"]
    assert len(bing) == 1 and bing[0]["clicks"] == 3 and bing[0]["position"] == 8
    assert bing[0]["from"] == "2026-11-23" and bing[0]["to"] == "2026-11-30"
    pages = client.get(route, headers=auth, params={"dimension": "page"}).json()
    assert pages["bing"]["items"][0]["key"] == site["url"] and len(pages["bing"]["items"]) == 1
    report = client.get(route, headers=auth, params={**params, "export_provider": "bing"})
    assert report.status_code == 200 and report.headers["content-type"].startswith("text/csv")
    assert "bing,'=Example," in report.text and "google," not in report.text
