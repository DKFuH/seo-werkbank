"""Integration test for the authenticated, read-only simulation endpoint."""
from app.db import session_scope
from app.models import Crawl, Link, Page, utcnow


def test_link_simulation_api_is_read_only_and_crawl_scoped(client, auth):
    base = "https://link-simulation.example.org"
    site_id = client.post("/api/sites", headers=auth, json={
        "name": "Linksimulation", "url": base + "/",
    }).json()["id"]
    source, target = base + "/one", base + "/two"
    with session_scope() as db:
        crawl = Crawl(site_id=site_id, start_url=base + "/", status="completed", finished_at=utcnow())
        db.add(crawl)
        db.flush()
        crawl_id = crawl.id
        db.add_all([Page(crawl_id=crawl_id, url=url, is_html=True, status_code=200,
                         indexable=True, pagerank=1.0) for url in (source, target)])
    path = f"/api/crawls/{crawl_id}/link-simulation"
    response = client.get(path, headers=auth, params={"source_url": source, "target_url": target})
    assert response.status_code == 200, response.text
    assert response.json()["target"]["after"] > response.json()["target"]["before"]
    assert client.get(path, headers=auth, params={
        "source_url": source, "target_url": "https://another.example.org/page",
    }).status_code == 422
    with session_scope() as db:
        assert db.query(Link).filter(Link.crawl_id == crawl_id).count() == 0
        assert all(page.pagerank == 1.0 for page in db.query(Page).filter(Page.crawl_id == crawl_id))
    client.delete(f"/api/sites/{site_id}", headers=auth)
