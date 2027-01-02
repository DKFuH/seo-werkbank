from app.db import session_scope
from app.models import Crawl, Link, Page


def test_link_topic_groups_use_same_crawl_and_observed_edges(client, auth):
    base = "https://link-topics.example/"
    site_id = client.post("/api/sites", headers=auth, json={"name": "Topics", "url": base}).json()["id"]
    with session_scope() as db:
        crawl = Crawl(site_id=site_id, start_url=base, status="completed")
        db.add(crawl)
        db.flush()
        for path, title, rank, indexable in [("a", "Kitchen storage ideas", 1, True),
                                               ("b", "Kitchen storage guide", 3, True),
                                               ("c", "Kitchen storage design", 2, True),
                                               ("hidden", "Kitchen storage hidden", 4, False)]:
            db.add(Page(crawl_id=crawl.id, url=base + path, title=title, pagerank=rank,
                        is_html=True, status_code=200, indexable=indexable))
        db.flush()
        source = db.query(Page).filter_by(crawl_id=crawl.id, url=base + "a").one()
        db.add(Link(crawl_id=crawl.id, source_page_id=source.id, source_url=source.url,
                    target_url=base + "b", is_internal=True, nofollow=True))
        running = Crawl(site_id=site_id, start_url=base, status="running")
        db.add(running)
        db.flush()
        running_id = running.id
        crawl_id = crawl.id
    result = client.get(f"/api/crawls/{crawl_id}/link-topic-groups", headers=auth)
    assert result.status_code == 200
    data = result.json()
    group = next(group for group in data["groups"] if group["term"] == "kitchen storage")
    assert data["crawl_id"] == crawl_id and data["eligible_rows"] == 3
    assert group["candidate_url"] == base + "b"
    evidence = {page["url"]: page["link_to_candidate"] for page in group["examples"]}
    assert evidence == {base + "a": True, base + "b": None, base + "c": False}
    assert client.get(f"/api/crawls/{running_id}/link-topic-groups", headers=auth).status_code == 409
    other = client.post("/api/auth/register", json={"email": "linktopics@example.com", "password": "validpassword"})
    assert other.status_code == 201
    token = other.json()["access_token"]
    assert client.get(f"/api/crawls/{crawl_id}/link-topic-groups", headers={"Authorization": f"Bearer {token}"}).status_code == 404
    client.delete(f"/api/sites/{site_id}", headers=auth)
