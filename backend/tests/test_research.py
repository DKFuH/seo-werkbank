"""Generic research planning must be site-isolated and provenance-aware."""
def test_topic_question_journey_and_tenant(client, auth, crawled):
    sid = crawled["site"]["id"]
    path = f"/api/sites/{sid}/research"
    topic = client.post(path, headers=auth, json={
        "kind": "topic_map", "title": "Ceramic surfaces", "payload": {
            "offer": "Design surfaces", "attributes": ["ceramic countertop", "stone finish"]}})
    assert topic.status_code == 201, topic.text
    question = client.post(path, headers=auth, json={
        "kind": "paa_question", "title": "How to care", "payload": {
            "topic": "Ceramic surfaces", "question": "How do I clean ceramic surfaces?"}})
    assert question.status_code == 201, question.text
    journey = client.post(path, headers=auth, json={
        "kind": "search_journey", "title": "Read to choose", "payload": {
            "source_url": crawled["base"] + "/", "target_url": crawled["base"] + "/about/",
            "stage": "consideration"}})
    assert journey.status_code == 201, journey.text
    assert client.get(f"{path}/topic-coverage", headers=auth).status_code == 200
    assert client.get(f"{path}/question-tree", headers=auth).json()["topics"][0]["questions"][0]["question"].startswith("How")
    assert client.get(f"{path}/journeys", headers=auth).json()["items"][0]["stage"] == "consideration"
    invalid = client.post(path, headers=auth, json={
        "kind": "topic_map", "title": "Unknown", "payload": {"offer": "x"}})
    assert invalid.status_code == 422
    invalid_stage = client.post(path, headers=auth, json={
        "kind": "search_journey", "title": "Unknown", "payload": {"source_url": "a", "target_url": "b", "stage": "magic"}})
    assert invalid_stage.status_code == 422
    edited = client.patch(f"{path}/{topic.json()['id']}", headers=auth, json={"title": "Better topic"})
    assert edited.status_code == 200 and edited.json()["title"] == "Better topic"
    other = client.post("/api/auth/register", json={
        "email": "research-other@example.com", "password": "correct horse battery"}).json()
    h = {"Authorization": "Bearer " + other["access_token"]}
    assert client.get(path, headers=h).status_code == 404
    assert client.get(f"{path}/topic-coverage", headers=h).status_code == 404
    assert client.patch(f"{path}/{topic.json()['id']}", headers=h, json={"title": "Steal"}).status_code == 404
    assert client.delete(f"{path}/{topic.json()['id']}", headers=h).status_code == 404


def test_list_hides_internal_record_kinds(client, auth, crawled):
    """Jobs store their own rows in this table; the workspace page cannot render them."""
    from app.db import SessionLocal
    from app.models import SeoResearchRecord

    sid = crawled["site"]["id"]
    with SessionLocal() as db:
        db.add(SeoResearchRecord(site_id=sid, kind="link_transition", title="internal",
                                 source="verification", payload={}))
        db.commit()
    items = client.get(f"/api/sites/{sid}/research", headers=auth).json()["items"]
    assert "link_transition" not in {i["kind"] for i in items}


def test_topic_coverage_reports_bounded_evidence_and_crawl_sample(client, auth):
    from app.db import session_scope
    from app.models import Crawl, Page, utcnow

    base = "https://research-catalog.example/"
    sid = client.post("/api/sites", headers=auth, json={"name": "Themenkatalog", "url": base}).json()["id"]
    path = f"/api/sites/{sid}/research"
    assert client.post(path, headers=auth, json={"kind": "topic_map", "title": "Küche",
        "payload": {"offer": "Küche", "attributes": ["kitchen storage"]}}).status_code == 201
    before = client.get(path + "/topic-coverage", headers=auth).json()
    assert before["crawl_id"] is None and before["sampled_pages"] == 0
    with session_scope() as db:
        crawl = Crawl(site_id=sid, start_url=base, status="completed", finished_at=utcnow())
        db.add(crawl)
        db.flush()
        for i in range(6):
            db.add(Page(crawl_id=crawl.id, url=f"{base}{i}", is_html=True, status_code=200,
                        indexable=True, title="Kitchen storage", h1="Useful ideas"))
    result = client.get(path + "/topic-coverage", headers=auth).json()
    item = result["items"][0]
    assert result["sampled_pages"] == 6 and result["pages_truncated"] is False
    assert item["source"] == "manual" and item["heading_match_count"] == 5
    assert item["heading_matches_truncated"] is True
    assert [row["url"] for row in item["heading_matches"]] == [f"{base}{i}" for i in range(5)]
    client.delete(f"/api/sites/{sid}", headers=auth)
