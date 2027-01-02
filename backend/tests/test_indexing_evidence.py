"""Indexing observations are crawl evidence, not search-engine index status."""

from app.db import session_scope
from app.models import Crawl, Issue, Page, utcnow


def test_indexing_evidence_keeps_unobserved_signals_unknown(client, auth):
    site_id = client.post("/api/sites", headers=auth, json={
        "name": "Index evidence", "url": "https://index-evidence.example/",
    }).json()["id"]
    with session_scope() as db:
        crawl = Crawl(site_id=site_id, start_url="https://index-evidence.example/", status="completed",
                      finished_at=utcnow(), config={"respect_robots": True, "use_sitemaps": True})
        db.add(crawl)
        db.flush()
        page = Page(crawl_id=crawl.id, url=crawl.start_url, is_html=True, status_code=200,
                    meta_robots="noindex", canonical=crawl.start_url, in_sitemap=True,
                    score=70, data={"x_robots_tag": "noindex", "truncated": True})
        blocked = Page(crawl_id=crawl.id, url=crawl.start_url + "blocked", blocked_by_robots=True,
                       data={"x_robots_tag": "old"}, meta_robots="old", canonical=crawl.start_url)
        db.add_all([page, blocked])
        db.flush()
        db.add(Issue(crawl_id=crawl.id, page_id=page.id, url=page.url, rule_id="thin_content",
                     severity="medium", category="content", details={}))
        db.add(Issue(crawl_id=crawl.id, page_id=page.id, url=page.url, rule_id="schema_none",
                     severity="low", category="structured_data", details={}))
        paths = [f"/api/crawls/{crawl.id}/pages/{item.id}" for item in (page, blocked)]
    details = client.get(paths[0], headers=auth).json()["indexing_evidence"]
    assert details["html_observed"] is True and details["html_truncated"] is True
    assert details["robots_txt"] == "not_blocked" and details["sitemap"] == "found"
    assert details["meta_robots"] == "noindex" and details["x_robots_tag"] == "noindex"
    before = client.get(paths[0], headers=auth).json()
    before_issues = {issue["id"]: issue for issue in before["issues"]}
    assert "Wortzahl" in before_issues["thin_content"]["context_review"]
    assert "WebSite" in before_issues["schema_none"]["context_review"]
    assert client.put(paths[0] + "/page-type", headers=auth, json={"page_type": "article"}).status_code == 200
    after = client.get(paths[0], headers=auth).json()
    after_issues = {issue["id"]: issue for issue in after["issues"]}
    assert "Artikel" in after_issues["thin_content"]["context_review"]
    assert "Article" in after_issues["schema_none"]["context_review"] and after["score"] == before["score"] == 70
    blocked_result = client.get(paths[1], headers=auth).json()["indexing_evidence"]
    assert blocked_result["robots_txt"] == "blocked" and blocked_result["html_observed"] is False
    assert blocked_result["meta_robots"] is None and blocked_result["canonical"] is None
    with session_scope() as db:
        crawl = db.get(Crawl, int(paths[0].split("/")[3]))
        crawl.config = {"respect_robots": False, "use_sitemaps": False}
    details = client.get(paths[0], headers=auth).json()["indexing_evidence"]
    assert details["robots_txt"] == "unknown" and details["sitemap"] == "found"
    assert client.get(paths[0]).status_code == 401
    client.delete(f"/api/sites/{site_id}", headers=auth)
