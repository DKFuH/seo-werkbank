"""Content Intelligence: measured change, URL share and trend signals."""
from datetime import date, timedelta

from app.db import session_scope
from app.models import Crawl, GscRow, Page, utcnow
from app.services.content_intelligence import cannibalisation, decay, overlapping_urls, trends, watch_only
from app.services.query_intents import save


def row(day, query, page, impressions, clicks, position):
    return {"day": day, "query": query, "page": page,
            "impressions": impressions, "clicks": clicks, "position": position}


def test_decay_signal_and_equal_period_comparison():
    split = date(2026, 11, 10)
    records = [
        row(split - timedelta(days=3), "küche", "https://example.de/a", 150, 30, 3),
        row(split + timedelta(days=3), "küche", "https://example.de/a", 140, 8, 11),
    ]
    found = decay(records, split)
    assert len(found) == 1
    assert found[0]["signal"] == "positionsverlust"
    assert found[0]["delta"]["clicks_pct"] < -50


def test_url_switch_is_not_called_proven_cannibalisation():
    split = date(2026, 11, 10)
    a, b = "https://example.de/a", "https://example.de/b"
    rows = [
        row(split - timedelta(days=2), "küche modern", a, 100, 5, 5),
        row(split - timedelta(days=2), "küche modern", b, 25, 1, 9),
        row(split + timedelta(days=2), "küche modern", a, 20, 1, 11),
        row(split + timedelta(days=2), "küche modern", b, 140, 8, 4),
    ]
    found = cannibalisation(rows, split)
    assert found[0]["leader_changed"] is True
    assert found[0]["previous_leader"] == a
    assert found[0]["current_leader"] == b
    assert "ohne schädliche" in found[0]["interpretation"].lower()


def test_trend_marks_new_only_in_observed_sample():
    split = date(2026, 11, 10)
    rows = [row(split + timedelta(days=2), "küchenfronten", "https://example.de/a", 110, 3, 5)]
    found = trends(rows, split)
    assert len(found) == 1
    assert found[0]["new_in_sample"] is True
    assert "GSC" in found[0]["interpretation"]


def test_site_isolation_and_api_preference(client, auth, fixture_site):
    base = fixture_site.url
    created = client.post("/api/sites", headers=auth, json={"name": "Content Intelligence isolated", "url": base + "/"})
    assert created.status_code == 201, created.text
    sid = created.json()["id"]
    with session_scope() as db:
        db.add_all([
            GscRow(site_id=sid, dataset="query_page", source="api", day=date(2026, 10, 15),
                   query="küchen Ideen", page=base + "/about", impressions=100,
                   clicks=30, position=3),
            GscRow(site_id=sid, dataset="query_page", source="api", day=date(2026, 11, 25),
                   query="küchen Ideen", page=base + "/about", impressions=90,
                   clicks=5, position=10),
            GscRow(site_id=sid, dataset="query_page", source="csv", day=date(2026, 11, 25),
                   query="küchen Ideen", page=base + "/about", impressions=1000,
                   clicks=300, position=1),
        ])
    r = client.get(f"/api/sites/{sid}/content-intelligence?days=28", headers=auth)
    assert r.status_code == 200, r.text
    data = r.json()
    assert data["has_data"] and data["source"] == "api"
    assert data["decay"] and data["decay"][0]["url"] == base + "/about"
    another = client.post("/api/auth/register", json={
        "email": "content-intelligence-other@example.com",
        "password": "correct horse battery"}).json()
    other_auth = {"Authorization": "Bearer " + another["access_token"]}
    assert client.get(f"/api/sites/{sid}/content-intelligence", headers=other_auth).status_code == 404


def test_one_overlap_rule_and_top3_is_only_watched():
    def url(impressions, position):
        return {"impressions": impressions, "position": position}

    assert len(overlapping_urls([url(20, 8.0), url(20, 9.0)])) == 2
    assert overlapping_urls([url(200, 2.0), url(29, 9.0)]) == []  # below 15 %
    assert overlapping_urls([url(19, 5.0), url(19, 6.0)]) == []  # below 20 impressions
    assert watch_only([url(50, 3.0), url(50, 9.0)])
    assert not watch_only([url(50, 3.1), url(50, None)])


def test_overlap_uses_saved_intent_and_each_exact_crawl_url(client, auth):
    base = "https://overlap-intent.example"
    sid = client.post("/api/sites", headers=auth, json={"name": "Overlap intent", "url": base}).json()["id"]
    with session_scope() as db:
        crawl = Crawl(site_id=sid, start_url=base, status="completed", finished_at=utcnow())
        db.add(crawl)
        db.flush()
        db.add_all([
            Page(crawl_id=crawl.id, url=base + "/blog/a", status_code=200, is_html=True, data={}),
            Page(crawl_id=crawl.id, url=base + "/product/b", status_code=200, is_html=True, data={}),
            GscRow(site_id=sid, dataset="query_page", source="api", day=date(2026, 12, 21),
                   query="küche kaufen", page=base + "/blog/a", impressions=50, clicks=3, position=5),
            GscRow(site_id=sid, dataset="query_page", source="api", day=date(2026, 12, 21),
                   query="küche kaufen", page=base + "/product/b", impressions=50, clicks=2, position=6),
            GscRow(site_id=sid, dataset="query_page", source="api", day=date(2026, 12, 21),
                   query="küche kaufen", page=base + "/unseen", impressions=50, clicks=2, position=7),
        ])
        save(db, sid, "küche kaufen", "manual", {"intent": "transactional", "secondary": []})
    response = client.get(f"/api/sites/{sid}/content-intelligence", headers=auth)
    assert response.status_code == 200, response.text
    overlap = response.json()["cannibalisation"][0]
    assert overlap["search_intent"]["provider"] == "manual"
    reviews = {item["url"]: item["intent_page_review"] for item in overlap["urls"]}
    assert reviews[base + "/blog/a"]["status"] == "review"
    assert reviews[base + "/product/b"]["status"] == "plausible"
    assert reviews[base + "/unseen"]["status"] == "unknown"
    assert reviews[base + "/blog/a"]["source"] == "google_query_page_all_devices"
    with session_scope() as db:
        save(db, sid, "küche kaufen", "manual", {"intent": "transactional", "secondary": ["commercial"]})
    result = client.get(f"/api/sites/{sid}/content-intelligence", headers=auth).json()["cannibalisation"][0]
    assert all(item["intent_page_review"]["status"] == "mixed" for item in result["urls"] if item["intent_page_review"]["page_type"])
    client.delete(f"/api/sites/{sid}", headers=auth)
