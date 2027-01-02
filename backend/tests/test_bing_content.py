from datetime import date, timedelta

from app.api import bing as bing_api
from app.db import session_scope
from app.models import Crawl, Page, utcnow
from app.services.bing_content import analyze_sample, normalize_page_queries
from app.services.query_intents import save


def test_no_fabricated_pairs_or_dates():
    data = [{"Query": "kitchen", "Date": "2026-11-01", "Clicks": 2,
             "Impressions": 20, "AvgImpressionPosition": 5}]
    rows = normalize_page_queries("https://example.com/kitchen", data + data)
    assert len(rows) == 1
    assert rows[0]["page"] == "https://example.com/kitchen"
    result = analyze_sample(rows, [], weeks=4)
    assert result["provider"] == "bing"
    assert not result["comparable_windows"]
    assert result["decay"] == result["trends"] == []


def test_invalid_observation_is_omitted():
    assert normalize_page_queries("https://example.com/", [{"Query": "x"}]) == []


def _row(day, query, page, impressions, clicks):
    return {"day": day, "query": query, "page": page, "impressions": impressions,
            "clicks": clicks, "position": 5.0}


def test_temporal_signals_require_complete_coverage_per_series():
    end = date(2026, 11, 23)
    weekly = [end - timedelta(weeks=offset) for offset in range(8)]
    complete_page = "https://example.com/complete"
    incomplete_page = "https://example.com/incomplete"
    rows = []
    for index, day in enumerate(weekly):
        rows.append(_row(day, "stable query", complete_page, 100, 20 if index >= 4 else 15))
    rows.extend([
        _row(weekly[4], "incomplete falling", incomplete_page, 100, 20),
        _row(weekly[0], "incomplete falling", incomplete_page, 100, 0),
        _row(weekly[0], "new incomplete trend", incomplete_page, 100, 5),
    ])

    result = analyze_sample(rows, [], weeks=4)

    assert result["comparable_windows"] is True
    assert all(item["url"] != incomplete_page for item in result["decay"])
    assert all(item["query"] not in {"incomplete falling", "new incomplete trend"}
               for item in result["trends"])


def test_bing_analysis_labels_shared_results_as_bing_not_gsc():
    end = date(2026, 11, 23)
    weekly = [end - timedelta(weeks=offset) for offset in range(8)]
    rows = []
    for day in weekly:
        rows.extend([
            _row(day, "shared query", "https://example.com/a", 80, 8),
            _row(day, "shared query", "https://example.com/b", 40, 4),
        ])

    result = analyze_sample(rows, [], weeks=4)

    assert result["cannibalisation"]
    assert "Bing" in result["cannibalisation"][0]["interpretation"]
    assert "GSC" not in result["cannibalisation"][0]["interpretation"]
    assert "Bing" in result["method"]


def test_bing_overlap_intent_uses_bing_source_and_project_access(client, auth, monkeypatch):
    base = "https://bing-intent.example/"
    sid = client.post("/api/sites", headers=auth, json={"name": "Bing intent", "url": base}).json()["id"]
    article, product = base + "blog/post", base + "product/item"
    with session_scope() as db:
        crawl = Crawl(site_id=sid, start_url=base, status="completed", finished_at=utcnow())
        db.add(crawl)
        db.flush()
        db.add_all([Page(crawl_id=crawl.id, url=url, is_html=True, status_code=200, indexable=True, data={})
                    for url in (article, product)])
        save(db, sid, "produkt kaufen", "manual", {"intent": "transactional", "secondary": []})
    calls = []

    async def sites(_settings):
        calls.append("sites")
        return [{"url": base, "verified": True}]

    async def read(_settings, _site, operation, **kwargs):
        calls.append(operation)
        if operation == "pages":
            return {"data": [{"Query": article, "Impressions": 80}, {"Query": product, "Impressions": 70}]}
        assert operation == "page_queries" and kwargs["url"] in (article, product)
        return {"data": [{"Query": "produkt kaufen", "Date": (date(2026, 12, 21) - timedelta(weeks=i)).isoformat(),
                          "Impressions": 40, "Clicks": 4, "AvgImpressionPosition": 5} for i in range(4)]}

    monkeypatch.setattr(bing_api.bing, "sites", sites)
    monkeypatch.setattr(bing_api.bing, "read_intelligence", read)
    path = f"/api/sites/{sid}/bing/content-analysis"
    stranger = client.post("/api/auth/register", json={"email": "bing-intent-other@example.com", "password": "correct horse battery"}).json()
    assert client.get(path, headers={"Authorization": f"Bearer {stranger['access_token']}"}).status_code == 404
    assert calls == []
    response = client.get(path, headers=auth, params={"weeks": 2})
    assert response.status_code == 200, response.text
    data = response.json()
    assert data["provider"] == "bing" and calls == ["sites", "pages", "page_queries", "page_queries"]
    overlap = data["cannibalisation"][0]
    assert overlap["search_intent"]["provider"] == "manual"
    reviews = {item["url"]: item["intent_page_review"] for item in overlap["urls"]}
    assert reviews[article]["status"] == "review" and reviews[product]["status"] == "plausible"
    assert all(review["source"] == "bing_page_queries_weekly" for review in reviews.values())
    client.delete(f"/api/sites/{sid}", headers=auth)
