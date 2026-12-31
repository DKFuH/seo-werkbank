"""Coverage for the additional crawl checks and rulebook."""
import asyncio
import hashlib
import importlib.util
from pathlib import Path
from types import SimpleNamespace

from sqlalchemy import select

from app.audit.analysis import analyse_crawl, calculate_profile_scores
from app.audit.page_checks import check_page
from app.audit.rules import RULES
from app.crawler.fetcher import Fetcher
from app.crawler.parser import parse_html
from app.db import session_scope
from app.models import Crawl, Issue, Link, Page


def test_page_checks():
    url = "https://example.com/"
    page = parse_html(b'<html><head><link rel="canonical" href="http://example.com/"></head><body>Lorem ipsum test</body></html>', url)
    found = dict(check_page(url, page, status=200, headers={}, size=1200, elapsed_ms=1, indexable=True, directives=set()))
    assert {"canonical_https_to_http", "text_uncompressed", "placeholder_text"} <= found.keys()
    compressed = dict(check_page(url, page, status=200, headers={"content-encoding": "br"}, size=1200, elapsed_ms=1, indexable=True, directives=set()))
    assert "text_uncompressed" not in compressed
    small = dict(check_page(url, page, status=200, headers={}, size=500, elapsed_ms=1, indexable=False, directives=set()))
    assert "text_uncompressed" not in small and "placeholder_text" not in small


def test_paragraph_excludes_navigation():
    para = " ".join(["inhalt"] * 25)
    page = parse_html(f"<html><body><nav><p>{para}</p></nav><main><p>{para} ende</p></main></body></html>".encode(), "https://example.com/")
    assert len(page.paragraphs) == 1 and page.paragraphs[0]["excerpt"].endswith("ende")


def test_site_checks_and_reanalysis(client, auth, fixture_site):
    resp = client.post("/api/sites", headers=auth, json={"name": "Audit checks", "url": fixture_site.url + "/audit-checks/"})
    site_id = resp.json()["id"]
    base = fixture_site.url + "/audit-checks/"
    paragraph = " ".join(["wiederholung"] * 25)
    fragment = {"hash": hashlib.sha256(paragraph.encode()).hexdigest(), "excerpt": paragraph[:200]}
    with session_scope() as db:
        crawl = Crawl(site_id=site_id, status="completed", start_url=base)
        db.add(crawl)
        db.flush()
        crawl_id = crawl.id
        a = Page(crawl_id=crawl_id, url=base, is_html=True, status_code=200, indexable=True,
                 data={"paragraphs": [fragment], "hreflang": [{"lang": "de", "href": base}, {"lang": "en", "href": base + "en"}]})
        b = Page(crawl_id=crawl_id, url=base + "en", is_html=True, status_code=200, indexable=True,
                 data={"paragraphs": [fragment], "hreflang": [{"lang": "en", "href": base + "en"}]})
        db.add_all([a, b])
        db.flush()
        db.add_all([Link(crawl_id=crawl_id, source_page_id=a.id, source_url=base, target_url=base + x,
                         anchor="Produkte", is_internal=True, kind="a") for x in ("en", "other")])
    checks = {"tls": {"expires_at": "2027-01-10T00:00:00+00:00", "days_remaining": 10}}
    analyse_crawl(crawl_id, site_checks=checks)
    analyse_crawl(crawl_id, site_checks=checks)
    with session_scope() as db:
        ids = [row.rule_id for row in db.scalars(select(Issue).where(Issue.crawl_id == crawl_id))]
        assert ids.count("tls_expiring") == 1
        assert ids.count("duplicate_paragraph") == 2
        assert ids.count("ambiguous_internal_anchor") == 1
        assert ids.count("hreflang_inconsistent_set") >= 1
        page = db.scalar(select(Page).where(Page.crawl_id == crawl_id, Page.url == base))
        assert page.score < 100
    analyse_crawl(crawl_id, site_checks={"tls": {"days_remaining": 31}})
    with session_scope() as db:
        ids = [row.rule_id for row in db.scalars(select(Issue).where(Issue.crawl_id == crawl_id))]
        assert "tls_expiring" not in ids


def test_new_experience_rules_are_not_google_profile():
    pages = [SimpleNamespace(id=1, is_html=True, status_code=200, blocked_by_robots=False)]
    scores = calculate_profile_scores(pages, [(1, "placeholder_text", "low")])
    assert scores["google"]["score"] == 100


def test_rulebook_matches_catalogue():
    root = Path(__file__).resolve().parents[2]
    spec = importlib.util.spec_from_file_location("audit_rulebook", root / "scripts" / "generate_audit_rulebook.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    actual = (root / "docs" / "AUDIT_REGELHANDBUCH.md").read_text(encoding="utf-8")
    assert actual == module.render()
    for rule_id in RULES:
        assert actual.count(f"(`{rule_id}`)") == 1


def test_fetcher_reads_verified_peer_certificate(monkeypatch):
    class Certificate:
        def getpeercert(self):
            return {"notAfter": "Jan 10 00:00:00 2027 GMT"}

    class Stream:
        def get_extra_info(self, name):
            assert name == "ssl_object"
            return Certificate()

    class Response:
        status_code = 200
        headers = {"content-type": "text/html"}
        extensions = {"network_stream": Stream()}

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        async def aiter_bytes(self):
            yield b"<html></html>"

    async def run():
        async with Fetcher() as fetcher:
            monkeypatch.setattr(fetcher.client, "stream", lambda *args, **kwargs: Response())
            return await fetcher.fetch("https://example.com/")

    result = asyncio.run(run())
    assert result.status == 200 and result.tls_not_after == "Jan 10 00:00:00 2027 GMT"
