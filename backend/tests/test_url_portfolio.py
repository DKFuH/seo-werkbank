"""URL portfolio scoring and review workflow tests."""
from __future__ import annotations

from datetime import UTC, date, datetime

from app.crawler.parser import parse_html
from app.db import session_scope
from app.models import Crawl, GscRow, Page, UrlPortfolioRow, UrlPortfolioRun, utcnow
from app.services.query_intents import save
from app.services.url_portfolio import build_url_portfolio
from tests.conftest import wait_for_job


def _page(url: str, **values):
    return {
        "page_id": values.pop("page_id", 1),
        "url": url,
        "status_code": 200,
        "is_html": True,
        "indexable": True,
        "canonical": url,
        "word_count": 900,
        "inlinks": 10,
        "data": {},
        **values,
    }


def test_portfolio_uses_positive_site_medians_and_produces_review_actions():
    pages = [
        _page("https://example.test/ratgeber/stark/", page_id=1, word_count=1200, inlinks=20,
              content_date="2025-01-01"),
        _page("https://example.test/ratgeber/schwach/", page_id=2, word_count=300, inlinks=2,
              content_date="2024-01-01"),
        _page("https://example.test/ratgeber/neu/", page_id=3, word_count=900, inlinks=10,
              content_date="2026-12-01"),
    ]
    result = build_url_portfolio(
        pages,
        gsc={
            "https://example.test/ratgeber/stark/": {"clicks": 100, "impressions": 3000},
            "https://example.test/ratgeber/schwach/": {"clicks": 1, "impressions": 10},
            "https://example.test/ratgeber/neu/": {"clicks": 10, "impressions": 800},
        },
        analytics={
            "https://example.test/ratgeber/stark/": 200,
            "https://example.test/ratgeber/schwach/": 1,
            "https://example.test/ratgeber/neu/": 40,
        },
        backlinks={
            "https://example.test/ratgeber/stark/": {"live": 2, "unverified": 0},
            "https://example.test/ratgeber/schwach/": {"live": 0, "unverified": 0},
            "https://example.test/ratgeber/neu/": {"live": 0, "unverified": 0},
        },
        backlink_coverage=True,
        now=datetime(2026, 12, 22, tzinfo=UTC),
        min_cohort=2,
    )

    assert result["medians"]["site"] == {
        "word_count": 900.0,
        "inlinks": 10.0,
        "gsc_clicks": 10.0,
        "analytics_sessions": 40.0,
        "gsc_impressions": 800.0,
        "impressions_q1": 405.0,
    }
    rows = {row["page_id"]: row for row in result["rows"]}
    assert rows[1]["scores"]["site"]["total"] == 2.0
    assert rows[1]["todo_code"] == "refresh_old_strong"
    assert rows[2]["scores"]["site"]["total"] == -2.0
    assert rows[2]["todo_code"] == "review_delete"
    assert rows[3]["todo_code"] == "wait_new"


def test_portfolio_search_context_is_scoped_and_deduplicates_sources(client, auth):
    base = "https://portfolio-intent.example/"
    site_id = client.post("/api/sites", headers=auth, json={"name": "Portfolio intent", "url": base}).json()["id"]
    other_site = client.post("/api/sites", headers=auth, json={"name": "Other intent", "url": "https://other-intent.example/"}).json()["id"]
    url = base + "blog/post"
    with session_scope() as db:
        crawl = Crawl(site_id=site_id, start_url=base, status="completed", finished_at=utcnow())
        db.add(crawl)
        db.flush()
        db.add(Page(crawl_id=crawl.id, url=url, is_html=True, status_code=200, data={}))
        db.add(Page(crawl_id=crawl.id, url=base + "product/one", is_html=True, status_code=200, data={}))
        run = UrlPortfolioRun(site_id=site_id, crawl_id=crawl.id, status="completed")
        db.add(run)
        db.flush()
        result = UrlPortfolioRow(run_id=run.id, url=url, todo_code="review", todo="Prüfen", todo_rule=1)
        db.add(result)
        db.add_all([
            GscRow(site_id=site_id, dataset="query_page", source="api", day=date(2026, 12, 21),
                   query="produkt kaufen", page=url, impressions=30, clicks=3),
            GscRow(site_id=site_id, dataset="query_page", source="csv", day=date(2026, 12, 21),
                   query="produkt kaufen", page=url, impressions=99, clicks=9),
            GscRow(site_id=site_id, dataset="query_page", source="csv", day=date(2026, 12, 20),
                   query="produkt kaufen", page=url, impressions=10, clicks=1),
            GscRow(site_id=site_id, dataset="query_page", source="csv", day=date(2026, 12, 21),
                   query="produkt kaufen", page=base + "product/one", impressions=999, clicks=99),
            GscRow(site_id=site_id, dataset="query_page", source="csv", day=date(2026, 12, 20),
                   query="produkt kaufen", page=base + "product/one", impressions=2, clicks=1),
            GscRow(site_id=other_site, dataset="query_page", source="api", day=date(2026, 12, 21),
                   query="produkt kaufen", page="https://other-intent.example/private", impressions=500, clicks=50),
        ])
        for path, impressions in [("product/one", 20), ("other/two", 15), ("other/three", 10), ("other/four", 5)]:
            db.add(GscRow(site_id=site_id, dataset="query_page", source="api", day=date(2026, 12, 21),
                          query="produkt kaufen", page=base + path, impressions=impressions, clicks=1))
        save(db, site_id, "produkt kaufen", "manual", {"intent": "transactional", "secondary": []})
        db.flush()
        run_id, row_id = run.id, result.id
    path = f"/api/sites/{site_id}/url-portfolio/runs/{run_id}/rows/{row_id}/search-context"
    response = client.get(path, headers=auth)
    assert response.status_code == 200, response.text
    data = response.json()
    assert data["has_data"] and data["end_date"] == "2026-12-21"
    item = data["items"][0]
    assert item["impressions"] == 40 and item["clicks"] == 4
    assert item["search_intent"]["provider"] == "manual"
    assert item["intent_page_review"]["status"] == "review"
    assert item["other_url_count"] == 4 and len(item["other_urls"]) == 3
    assert item["other_urls"][0]["best_url"] == base + "product/one"
    assert item["other_urls"][0]["impressions"] == 22 and item["other_urls"][0]["clicks"] == 2
    assert item["other_urls"][0]["intent_page_review"]["page_type_label"] == "Produktseite"
    assert item["other_urls"][1]["intent_page_review"]["status"] == "unknown"
    assert "other-intent.example" not in response.text
    stranger = client.post("/api/auth/register", json={"email": "portfolio-intent-other@example.com", "password": "correct horse battery"}).json()
    assert client.get(path, headers={"Authorization": f"Bearer {stranger['access_token']}"}).status_code == 404
    assert client.get(path.replace(f"/rows/{row_id}/", f"/rows/{row_id + 100000}/"), headers=auth).status_code == 404
    with session_scope() as db:
        db.query(GscRow).filter(GscRow.site_id == site_id).delete()
    assert client.get(path, headers=auth).json()["has_data"] is False
    client.delete(f"/api/sites/{site_id}", headers=auth)
    client.delete(f"/api/sites/{other_site}", headers=auth)


def test_missing_backlink_coverage_never_recommends_deletion():
    result = build_url_portfolio(
        [_page("https://example.test/alt/", word_count=100, inlinks=1, content_date="2020-01-01")],
        gsc={"https://example.test/alt/": {"clicks": 0, "impressions": 0}},
        analytics={"https://example.test/alt/": 0},
        backlinks={},
        backlink_coverage=False,
        now=datetime(2026, 12, 22, tzinfo=UTC),
        min_cohort=1,
    )
    row = result["rows"][0]
    assert row["todo_code"] == "manual_missing_backlinks"
    assert "Backlink" in row["todo"]


def test_organic_only_mode_keeps_content_score_but_does_not_invent_total_score():
    result = build_url_portfolio(
        [_page("https://example.test/a/", word_count=800, inlinks=8)],
        gsc={"https://example.test/a/": {"clicks": 0, "impressions": 50}},
        analytics=None,
        backlinks={"https://example.test/a/": {"live": 0, "unverified": 0}},
        backlink_coverage=True,
        now=datetime(2026, 12, 22, tzinfo=UTC),
        min_cohort=1,
    )
    row = result["rows"][0]
    assert result["mode"] == "organic_only"
    assert row["scores"]["site"]["content"] == 0.0
    assert row["scores"]["site"]["performance"] is None
    assert row["scores"]["site"]["total"] is None
    assert row["interest"] == "Interesse vorhanden"


def test_url_portfolio_api_run_rows_export_and_idempotent_work_item(client, auth, crawled):
    site_id = crawled["site"]["id"]
    started = client.post(
        f"/api/sites/{site_id}/url-portfolio/runs",
        headers=auth,
        json={"crawl_id": crawled["crawl_id"], "analytics_source": "none", "gsc_days": 90},
    )
    assert started.status_code == 202, started.text
    payload = started.json()
    job = wait_for_job(client, auth, payload["job_id"])
    assert job["status"] == "completed", job

    run = client.get(f"/api/sites/{site_id}/url-portfolio/runs/{payload['id']}", headers=auth)
    assert run.status_code == 200 and run.json()["status"] == "completed"
    rows = client.get(
        f"/api/sites/{site_id}/url-portfolio/runs/{payload['id']}/rows",
        headers=auth,
        params={"benchmark": "site", "per_page": 5},
    )
    assert rows.status_code == 200, rows.text
    data = rows.json()
    assert data["total"] > 0 and data["items"][0]["score"]["total"] is None

    row_id = data["items"][0]["id"]
    first = client.post(
        f"/api/sites/{site_id}/url-portfolio/runs/{payload['id']}/rows/{row_id}/work",
        headers=auth,
    )
    second = client.post(
        f"/api/sites/{site_id}/url-portfolio/runs/{payload['id']}/rows/{row_id}/work",
        headers=auth,
    )
    assert first.status_code == 201 and second.status_code == 200
    assert first.json()["id"] == second.json()["id"]

    exported = client.get(
        f"/api/sites/{site_id}/url-portfolio/runs/{payload['id']}/export",
        headers=auth,
        params={"format": "csv", "benchmark": "site"},
    )
    assert exported.status_code == 200
    assert "text/csv" in exported.headers["content-type"]


def test_crawler_stores_visible_content_date_before_metadata_fallbacks():
    html = b"""<html><head>
      <meta property="article:modified_time" content="2026-10-10T12:00:00Z">
      <script type="application/ld+json">{"@type":"Article","datePublished":"2024-01-01"}</script>
      </head><body><main><article><time datetime="2025-05-04">Aktualisiert</time><h1>Titel</h1></article></main></body></html>"""
    data = parse_html(html, "https://example.test/a/", "text/html").to_data()
    assert data["content_date"] == {"value": "2025-05-04", "source": "visible_time", "confidence": "high"}
    assert {candidate["source"] for candidate in data["content_date_candidates"]} >= {
        "visible_time", "jsonld:datePublished", "og:article:modified_time"}
