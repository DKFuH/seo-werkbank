"""URL portfolio scoring and review workflow tests."""
from __future__ import annotations

from datetime import UTC, datetime

from app.crawler.parser import parse_html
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
