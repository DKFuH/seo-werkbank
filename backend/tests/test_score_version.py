import asyncio

from app.db import session_scope
from app.models import Crawl, Monitor


def test_score_comparison_does_not_claim_retired_finding_was_fixed(client, auth):
    base = "https://score-version.example/"
    site_id = client.post("/api/sites", headers=auth, json={"name": "Score", "url": base}).json()["id"]
    with session_scope() as db:
        old = Crawl(site_id=site_id, start_url=base, status="completed", score=80,
                    stats={"issues_by_rule": {"geo_llms_missing": 1}})
        new = Crawl(site_id=site_id, start_url=base, status="completed", score=81,
                    stats={"score_version": 2, "issues_by_rule": {"geo_ai_search_blocked": 1}})
        db.add_all([old, new])
        db.flush()
        old_id, new_id = old.id, new.id
    result = client.get(f"/api/crawls/{new_id}/compare/{old_id}", headers=auth).json()
    assert result["score_change"] is None and "Bewertungsmodelle" in result["score_note"]
    assert all(row["id"] not in {"geo_llms_missing", "geo_ai_search_blocked"} for row in result["issues"])
    same = client.get(f"/api/crawls/{new_id}/compare/{new_id}", headers=auth).json()
    assert same["score_change"] == 0 and same["score_note"] is None
    history = client.get(f"/api/sites/{site_id}/overview", headers=auth).json()["history"]
    assert [row["score_version"] for row in history] == [1, 2]
    client.delete(f"/api/sites/{site_id}", headers=auth)


def test_monitor_suppresses_only_cross_version_score_alerts(client, auth, monkeypatch):
    from app.services import monitoring, notifications

    base = "https://monitor-version.example/"
    site_id = client.post("/api/sites", headers=auth, json={"name": "Monitor version", "url": base}).json()["id"]
    with session_scope() as db:
        db.add(Crawl(site_id=site_id, start_url=base, status="completed", score=80, stats={}))
        monitor = Monitor(site_id=site_id, name="Audit", kind="audit", interval_hours=24, config={}, state={})
        db.add(monitor)
        db.flush()
        monitor_id = monitor.id
    scores = iter((60, 50))

    async def fake_crawl(crawl_id, ctx):
        with session_scope() as db:
            crawl = db.get(Crawl, crawl_id)
            crawl.status, crawl.score, crawl.stats = "completed", next(scores), {
                "score_version": 2, "issues_by_rule": {"geo_ai_search_blocked": 1}}

    async def no_delivery(*args):
        pass

    monkeypatch.setattr(monitoring, "run_crawl", fake_crawl)
    monkeypatch.setattr(notifications, "deliver_alerts", no_delivery)
    assert asyncio.run(monitoring.run_monitor(monitor_id))["alerts"] == 0
    assert asyncio.run(monitoring.run_monitor(monitor_id))["alerts"] == 1
    client.delete(f"/api/sites/{site_id}", headers=auth)


def test_score_comparison_excludes_changed_robots_rule_only_across_version_three(client, auth):
    base = "https://robots-version.example/"
    site_id = client.post("/api/sites", headers=auth, json={"name": "Robots version", "url": base}).json()["id"]
    with session_scope() as db:
        old = Crawl(site_id=site_id, start_url=base, status="completed", score=80,
                    stats={"score_version": 2, "issues_by_rule": {"robots_syntax": 1}})
        new = Crawl(site_id=site_id, start_url=base, status="completed", score=81,
                    stats={"score_version": 3, "issues_by_rule": {}})
        db.add_all([old, new])
        db.flush()
        old_id, new_id = old.id, new.id
    result = client.get(f"/api/crawls/{new_id}/compare/{old_id}", headers=auth).json()
    assert result["score_change"] is None
    assert all(row["id"] != "robots_syntax" for row in result["issues"])
    client.delete(f"/api/sites/{site_id}", headers=auth)


def test_monitor_keeps_unrelated_geo_alert_when_robots_model_changes(client, auth, monkeypatch):
    from app.services import monitoring, notifications

    base = "https://monitor-robots-version.example/"
    site_id = client.post("/api/sites", headers=auth, json={"name": "Monitor robots", "url": base}).json()["id"]
    with session_scope() as db:
        db.add(Crawl(site_id=site_id, start_url=base, status="completed", score=80, stats={"score_version": 2}))
        monitor = Monitor(site_id=site_id, name="Audit", kind="audit", interval_hours=24, config={}, state={})
        db.add(monitor)
        db.flush()
        monitor_id = monitor.id

    async def fake_crawl(crawl_id, ctx):
        with session_scope() as db:
            crawl = db.get(Crawl, crawl_id)
            crawl.status, crawl.score, crawl.stats = "completed", 60, {
                "score_version": 3, "issues_by_rule": {"geo_ai_search_blocked": 1, "robots_syntax": 1}}

    async def no_delivery(*args):
        pass

    monkeypatch.setattr(monitoring, "run_crawl", fake_crawl)
    monkeypatch.setattr(notifications, "deliver_alerts", no_delivery)
    assert asyncio.run(monitoring.run_monitor(monitor_id))["alerts"] == 1
    client.delete(f"/api/sites/{site_id}", headers=auth)
