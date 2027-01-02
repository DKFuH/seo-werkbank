"""Link areas remain evidence rather than changing the existing graph."""

from app.db import session_scope
from app.models import Crawl, Link, Page


def test_link_placements_persist_without_duplicate_graph_edges(client, auth, crawled):
    crawl_id = crawled["crawl_id"]
    base = crawled["base"]
    pages = client.get(f"/api/crawls/{crawl_id}/pages", headers=auth, params={"q": base + "/about"}).json()["items"]
    page = next(row for row in pages if row["url"] == base + "/about")
    detail = client.get(f"/api/crawls/{crawl_id}/pages/{page['id']}", headers=auth)
    assert detail.status_code == 200, detail.text
    links = [row for row in detail.json()["inlinks"] if row["url"] == base + "/" and row["anchor"] == "Link to about"]
    assert len(links) == 1
    assert links[0]["placements"] == ["body", "footer", "nav"]
    listed = client.get(f"/api/crawls/{crawl_id}/links", headers=auth,
                        params={"kind": "internal", "q": base + "/about", "per_page": 200}).json()["items"]
    matching = [row for row in listed if row["source_url"] == base + "/" and row["anchor"] == "Link to about"]
    assert len(matching) == 1 and matching[0]["placements"] == ["body", "footer", "nav"]


def test_legacy_links_do_not_gain_invented_placement(client, auth):
    base = "https://legacy-link.example/"
    site_id = client.post("/api/sites", headers=auth, json={"name": "Legacy links", "url": base}).json()["id"]
    with session_scope() as db:
        crawl = Crawl(site_id=site_id, start_url=base, status="completed")
        db.add(crawl)
        db.flush()
        page = Page(crawl_id=crawl.id, url=base, is_html=True, status_code=200)
        db.add(page)
        db.flush()
        db.add(Link(crawl_id=crawl.id, source_page_id=page.id, source_url=base, target_url=base + "a",
                    anchor="A", is_internal=True, placements=None))
        crawl_id = crawl.id
    rows = client.get(f"/api/crawls/{crawl_id}/links", headers=auth, params={"kind": "internal"}).json()["items"]
    assert len(rows) == 1 and rows[0]["placements"] == []
    client.delete(f"/api/sites/{site_id}", headers=auth)


def test_weak_pages_summarize_unique_sources_and_unknown_placements(client, auth):
    base = "https://placement-summary.example/"
    site_id = client.post("/api/sites", headers=auth, json={"name": "Placement summary", "url": base}).json()["id"]
    with session_scope() as db:
        crawl = Crawl(site_id=site_id, start_url=base, status="completed")
        db.add(crawl)
        db.flush()
        target = Page(crawl_id=crawl.id, url=base + "target", is_html=True, status_code=200, indexable=True)
        db.add(target)
        db.flush()
        for source, places in [(101, ["body", "nav"]), (101, ["body"]), (102, None), (103, ["unknown"])]:
            db.add(Link(crawl_id=crawl.id, source_page_id=source, source_url=base + str(source),
                        target_url=target.url, is_internal=True, placements=places))
        crawl_id = crawl.id
    result = client.get(f"/api/crawls/{crawl_id}/internal-links", headers=auth).json()
    counts = next(page for page in result["weak_pages"] if page["url"] == base + "target")["inlink_placements"]
    assert counts["body"] == 1 and counts["nav"] == 1
    assert counts["not_recorded"] == 1 and counts["unknown"] == 1
    assert result["placement_sample"] == {"link_rows": 4, "truncated": False}
    client.delete(f"/api/sites/{site_id}", headers=auth)
