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
        db.add(Page(crawl_id=crawl.id, url=url, is_html=True, status_code=200,
                    indexable=True, data={"jsonld": [{"@type": "Article"}]}))
        db.add(GscRow(site_id=site_id, dataset="query_page", source="api", day=date(2026, 12, 21),
                      query=query, page=url, impressions=20, clicks=1, position=5))
    result = client.get(root + "/queries", headers=auth)
    assert result.status_code == 200, result.text
    review = result.json()["rows"][0]["intent_page_review"]
    assert review["status"] == "review"
    assert review["page_type"] == "article"
    assert review["page_type_evidence"]
    assert client.put(root + "/intents/manual", headers=auth,
                      json={"keyword": query, "intent": "informational"}).status_code == 200
    updated = client.get(root + "/portfolio", headers=auth).json()["rows"][0]
    assert updated["search_intent"]["provider"] == "manual"
    assert updated["intent_page_review"]["status"] == "plausible"
    mobile = client.get(root + "/portfolio", headers=auth, params={"device": "mobile"}).json()["rows"][0]
    assert mobile["intent_page_review"]["status"] == "unknown"
    client.delete(f"/api/sites/{site_id}", headers=auth)
