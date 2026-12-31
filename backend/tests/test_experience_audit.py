"""Regression tests for the additional experience-based checks."""
import asyncio
from types import SimpleNamespace

from sqlalchemy import select

from app.audit.analysis import analyse_crawl
from app.audit.page_checks import check_page, robots_directives
from app.audit.rules import rule_dict
from app.crawler.engine import Crawler
from app.crawler.fetcher import FetchResult
from app.crawler.parser import parse_html
from app.crawler.sitemaps import SitemapReport, discover_sitemaps
from app.db import session_scope
from app.models import Crawl, Issue, Link, Page


def test_resource_extraction_and_page_nofollow():
    url = "https://example.com/"
    page = parse_html(b'<html><head><meta name="robots" content="noindex,nofollow"><link rel="stylesheet" href="/main.css"><script src="/main.js"></script></head></html>', url)
    assert {r["url"] for r in page.resources} == {url + "main.css", url + "main.js"}
    findings = dict(check_page(url, page, status=200, headers={}, size=100, elapsed_ms=1,
                               indexable=False, directives=robots_directives(page.meta_robots, None)))
    assert "page_nofollow" in findings
    for rule in ("page_nofollow", "broken_js_resource", "sitemap_multiple"):
        assert rule_dict(rule)["classification"] == "seo_heuristic"
        assert "google" not in rule_dict(rule)["profiles"]


def test_sitemap_membership_recorded_at_limit():
    origin = "https://example.com"

    class FakeFetcher:
        async def fetch_following(self, url, **kwargs):
            if url.endswith("/sitemap.xml"):
                body = f'<sitemapindex xmlns="http://www.sitemaps.org/schemas/sitemap/0.9"><sitemap><loc>{origin}/one.xml</loc></sitemap><sitemap><loc>{origin}/two.xml</loc></sitemap></sitemapindex>'
            else:
                body = f'<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9"><url><loc>{origin}/page</loc></url></urlset>'
            return FetchResult(url=url, status=200, body=body.encode())

    report = asyncio.run(discover_sitemaps(FakeFetcher(), origin, [origin + "/sitemap.xml"], max_urls=1))
    assert report.urls[origin + "/page"]["sitemaps"] == [origin + "/one.xml", origin + "/two.xml"]


def test_resource_redirect_respects_robots_on_destination():
    calls = []

    class FakeFetcher:
        async def fetch(self, url, method, **kwargs):
            calls.append(url)
            return FetchResult(url=url, status=301, redirect_to="https://example.com/blocked.js")

    class Rules:
        def allowed(self, url, agent):
            return not url.endswith("/blocked.js")

    async def robots_for(url):
        return Rules()

    crawler = Crawler.__new__(Crawler)
    crawler.cfg = SimpleNamespace(concurrency=2, respect_robots=True)
    crawler.fetcher = FakeFetcher()
    crawler.robots_for = robots_for
    crawler.user_agent = "test"
    crawler.ctx = None
    source = "https://example.com/open.js"
    result = asyncio.run(crawler._check_targets([source], respect_robots=True))
    assert calls == [source]
    assert result[source]["status"] is None and result[source]["error"] == "blocked by robots.txt"


def test_audit_and_comparison_use_observed_data(client, auth):
    base = "https://example.com/experience/"
    response = client.post("/api/sites", headers=auth, json={"name": "Experience checks", "url": base})
    assert response.status_code == 201
    with session_scope() as db:
        old = Crawl(site_id=response.json()["id"], status="completed", start_url=base)
        current = Crawl(site_id=response.json()["id"], status="completed", start_url=base)
        db.add_all([old, current])
        db.flush()
        old_id, crawl_id = old.id, current.id
        db.add(Page(crawl_id=old_id, url=base, is_html=True, status_code=200, indexable=True, canonical=base))
        start = Page(crawl_id=crawl_id, url=base, is_html=True, status_code=200, indexable=False,
                     indexability_reason="noindex", canonical=base + "redirect",
                     data={"resources": [{"type": "javascript", "url": base + "bad.js"},
                                         {"type": "css", "url": base + "old.css"},
                                         {"type": "css", "url": base + "unknown.css"}]})
        target = Page(crawl_id=crawl_id, url=base + "redirect", status_code=301, redirect_to=base + "final")
        final = Page(crawl_id=crawl_id, url=base + "final", is_html=True, status_code=200, indexable=True)
        insecure = Page(crawl_id=crawl_id, url=base + "insecure", status_code=302, redirect_to="http://example.com/")
        db.add_all([start, target, final, insecure])
        db.flush()
        db.add_all([Link(crawl_id=crawl_id, source_page_id=start.id, source_url=base, target_url=base + "final",
                         anchor="Mehr", nofollow=True, is_internal=True, kind="a"),
                    Link(crawl_id=crawl_id, source_page_id=start.id, source_url=base, target_url="http://example.com/",
                         anchor="HTTP", nofollow=False, is_internal=True, kind="a")])
    sitemap = SitemapReport(urls={base: {"sitemap": "one", "sitemaps": ["one", "two"]}})
    statuses = {base + "bad.js": {"status": 404, "hops": 0},
                base + "old.css": {"status": 200, "hops": 1, "final_url": base + "new.css"},
                base + "unknown.css": {"status": 403, "hops": 0}}
    analyse_crawl(crawl_id, sitemap=sitemap, resource_status=statuses)
    analyse_crawl(crawl_id, sitemap=sitemap, resource_status=statuses)
    with session_scope() as db:
        ids = [row.rule_id for row in db.scalars(select(Issue).where(Issue.crawl_id == crawl_id))]
        for rule in ("broken_js_resource", "redirected_css_resource", "sitemap_multiple", "only_nofollow_inlinks", "canonical_to_redirect", "internal_https_to_http", "redirect_https_to_http"):
            assert ids.count(rule) == 1, (rule, ids)
        assert "broken_css_resource" not in ids
    result = client.get(f"/api/crawls/{crawl_id}/compare/{old_id}", headers=auth)
    assert result.status_code == 200
    changes = result.json()["page_changes"]
    assert changes["canonical"]["count"] == 1 and changes["indexability"]["count"] == 1
