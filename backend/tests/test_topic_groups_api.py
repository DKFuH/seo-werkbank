from app.db import session_scope
from app.models import Crawl, Page, utcnow


def test_content_topics_works_without_gsc_and_excludes_nonindexable(client, auth):
    base = "https://topic-groups.example.org"
    site_id = client.post("/api/sites", headers=auth, json={
        "name": "Topic groups", "url": base + "/",
    }).json()["id"]
    with session_scope() as db:
        crawl = Crawl(site_id=site_id, start_url=base + "/", status="completed", finished_at=utcnow())
        db.add(crawl)
        db.flush()
        for name, indexed in (("a", True), ("b", True), ("c", False)):
            db.add(Page(crawl_id=crawl.id, url=f"{base}/{name}", is_html=True, status_code=200,
                        indexable=indexed, title="Kitchen storage", h1="How to organize kitchen storage?"))
    response = client.get(f"/api/sites/{site_id}/content-intelligence/topics", headers=auth)
    assert response.status_code == 200, response.text
    data = response.json()
    assert data["eligible_rows"] == 2 and data["analyzed_pages"] == 2
    assert data["total_similar_title_pairs"] == 0  # two content words are insufficient
    group = next(group for group in data["groups"] if group["term"] == "kitchen storage")
    assert group["observed_pages"] == 2
    assert {example["url"] for example in group["examples"]} == {base + "/a", base + "/b"}
    assert data["total_questions"] == 1
    assert {example["url"] for example in data["questions"][0]["examples"]} == {base + "/a", base + "/b"}
    client.delete(f"/api/sites/{site_id}", headers=auth)
