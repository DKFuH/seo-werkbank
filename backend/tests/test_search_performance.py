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
