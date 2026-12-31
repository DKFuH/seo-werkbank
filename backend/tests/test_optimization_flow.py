"""Finding -> content task -> approval -> published -> automatic 14/28/56-day measurement."""
from __future__ import annotations

from datetime import date, timedelta

from app.db import session_scope
from app.models import GscRow


def test_refresh_finding_becomes_task_and_measured_experiment(client, auth, fixture_site):
    base = fixture_site.url
    sid = client.post("/api/sites", headers=auth, json={"name": "Optimierungsfluss", "url": base + "/"}).json()["id"]
    work = client.post(f"/api/sites/{sid}/content-refresh/work", headers=auth, json={
        "page_url": "https://example.org/fremd/", "queries": [{"query": "x"}]})
    assert work.status_code == 422
    work = client.post(f"/api/sites/{sid}/content-refresh/work", headers=auth, json={
        "page_url": base + "/about/",
        "queries": [{"query": "küchenstudio sohren", "impressions": 300, "position": 6.2,
                     "signals": ["Sohren", "Küchenstudio"]}]})
    assert work.status_code == 201, work.text
    item = work.json()
    assert item["status"] == "planned" and item["remote_publication"] is False
    items = client.get(f"/api/sites/{sid}/seo-work", headers=auth).json()["items"]
    stored = next(i for i in items if i["id"] == item["id"])
    assert "küchenstudio sohren" in stored["notes"] and "Sohren" in stored["notes"]

    path = f"/api/sites/{sid}/seo-work/{item['id']}/content-proposal"
    assert client.put(path, headers=auth, json={"proposed_text": "Neuer Abschnitt"}).status_code == 200
    assert client.post(path + "/approve", headers=auth).status_code == 200
    published = client.post(path + "/mark-published", headers=auth).json()
    exp_id = published["experiment_id"]
    assert exp_id

    experiments = client.get(f"/api/sites/{sid}/experiments", headers=auth).json()["items"]
    exp = next(e for e in experiments if e["id"] == exp_id)
    assert exp["work_item_id"] == item["id"] and exp["checkpoints"] == [14, 28, 56]
    assert exp["target_url"] == base + "/about/" and exp["category"] == "content"

    applied = date.fromisoformat(exp["applied_date"])
    with session_scope() as db:
        for offset in range(-20, 0):
            db.add(GscRow(site_id=sid, dataset="query_page", source="api", day=applied + timedelta(days=offset),
                          query="küchenstudio sohren", page=base + "/about/", impressions=10, clicks=1, position=8))
    cp = client.get(f"/api/sites/{sid}/experiments/{exp_id}/checkpoints", headers=auth)
    assert cp.status_code == 200, cp.text
    points = cp.json()["checkpoints"]
    assert [p["days"] for p in points] == [14, 28, 56]
    assert points[0]["due_date"] == (applied + timedelta(days=14)).isoformat()
    assert points[0]["due"] is False and points[0]["result"]["has_data"] is True

    other = client.post("/api/auth/register", json={"email": "flow-other@example.com",
                                                    "password": "correct horse battery"}).json()
    h = {"Authorization": "Bearer " + other["access_token"]}
    assert client.get(f"/api/sites/{sid}/experiments/{exp_id}/checkpoints", headers=h).status_code == 404

