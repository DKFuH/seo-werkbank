from datetime import date

from app.db import session_scope
from app.models import Crawl, GscRow, Page, utcnow


def test_rank_query_page_review_exact_crawl_and_manual_intent(client, auth):
    base = "https://intent-review.example.org"
    site_id = client.post("/api/sites", headers=auth, json={
        "name": "Intent review", "url": base + "/",
    }).json()["id"]
    root = f"/api/sites/{site_id}/rank-gsc"
    query, url = "produkt kaufen", base + "/blog/post"
    assert client.post(root + "/keywords", headers=auth, json={"keyword": query}).status_code == 201
    with session_scope() as db:
        crawl = Crawl(site_id=site_id, start_url=base + "/", status="completed", finished_at=utcnow())
        db.add(crawl)
        db.flush()
        page = Page(crawl_id=crawl.id, url=url, is_html=True, status_code=200,
                    indexable=True, data={"jsonld": [{"@type": "Article"}]})
        db.add(page)
        db.flush()
        crawl_id, page_id = crawl.id, page.id
        db.add(GscRow(site_id=site_id, dataset="query_page", source="api", day=date(2026, 12, 21),
                      query=query, page=url, impressions=20, clicks=1, position=5))
    result = client.get(root + "/queries", headers=auth)
    assert result.status_code == 200, result.text
    review = result.json()["rows"][0]["intent_page_review"]
    assert review["status"] == "review"
    assert review["page_type"] == "article"
    assert review["page_type_evidence"]
    page_path = f"/api/crawls/{crawl_id}/pages/{page_id}"
    assert client.put(page_path + "/page-type", headers=auth, json={"page_type": "product"}).status_code == 200
    detail = client.get(page_path, headers=auth).json()
    assert detail["page_type_hint"]["source"] == "manual"
    assert detail["page_type_hint"]["evidence"]
    review = client.get(root + "/queries", headers=auth).json()["rows"][0]["intent_page_review"]
    assert review["page_type"] == "product" and review["page_type_source"] == "manual"
    assert review["status"] == "plausible"
    with session_scope() as db:
        db.get(Page, page_id).status_code = 404
    unavailable = client.get(root + "/queries", headers=auth).json()["rows"][0]["intent_page_review"]
    assert unavailable["status"] == "unknown" and unavailable["page_type_source"] == "crawl"
    with session_scope() as db:
        db.get(Page, page_id).status_code = 200
    assert client.put(page_path + "/page-type", headers=auth, json={"page_type": "invalid"}).status_code == 422
    assert client.put(page_path + "/page-type", headers=auth, json={"page_type": None}).status_code == 200
    assert client.get(page_path, headers=auth).json()["page_type_hint"]["type"] == "article"
    assert client.put(root + "/intents/manual", headers=auth,
                      json={"keyword": query, "intent": "informational"}).status_code == 200
    updated = client.get(root + "/portfolio", headers=auth).json()["rows"][0]
    assert updated["search_intent"]["provider"] == "manual"
    assert updated["intent_page_review"]["status"] == "plausible"
    mobile = client.get(root + "/portfolio", headers=auth, params={"device": "mobile"}).json()["rows"][0]
    assert mobile["intent_page_review"]["status"] == "unknown"
    client.delete(f"/api/sites/{site_id}", headers=auth)


def test_page_type_override_persists_per_project_and_respects_ownership(client, auth):
    base = "https://override.example.org"
    site_id = client.post("/api/sites", headers=auth, json={"name": "Override", "url": base}).json()["id"]
    other_site = client.post("/api/sites", headers=auth, json={"name": "Anderes Projekt", "url": base}).json()["id"]
    with session_scope() as db:
        crawl = Crawl(site_id=site_id, start_url=base, status="completed", finished_at=utcnow())
        second = Crawl(site_id=site_id, start_url=base, status="completed", finished_at=utcnow())
        other = Crawl(site_id=other_site, start_url=base, status="completed", finished_at=utcnow())
        db.add_all([crawl, second, other])
        db.flush()
        pages = [Page(crawl_id=c.id, url=base + "/blog/post", is_html=True, status_code=200, data={})
                 for c in (crawl, second, other)]
        db.add_all(pages)
        db.flush()
        paths = [f"/api/crawls/{c.id}/pages/{p.id}" for c, p in zip((crawl, second, other), pages, strict=True)]
    assert client.put(paths[0] + "/page-type", headers=auth, json={"page_type": "service"}).status_code == 200
    assert client.get(paths[1], headers=auth).json()["page_type_hint"]["type"] == "service"
    assert client.get(paths[2], headers=auth).json()["page_type_hint"]["type"] == "article"
    other_auth = client.post("/api/auth/register", json={"email": "page-type-other@example.com", "password": "correct horse battery"}).json()
    headers = {"Authorization": f"Bearer {other_auth['access_token']}"}
    assert client.put(paths[0] + "/page-type", headers=headers, json={"page_type": "product"}).status_code == 404
    assert client.get(paths[0], headers=auth).json()["page_type_hint"]["type"] == "service"
    client.delete(f"/api/sites/{site_id}", headers=auth)
    client.delete(f"/api/sites/{other_site}", headers=auth)
