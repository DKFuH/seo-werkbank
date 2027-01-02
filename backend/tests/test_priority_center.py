"""Priority Center ordering and confirmed workflow tests."""
from __future__ import annotations

import hashlib
from datetime import date, timedelta

import pytest
from sqlalchemy import select

from app.db import session_scope
from app.models import Alert, Competitor, Crawl, CroPageResult, CroRun, GscRow, Issue, Keyword, Page, SeoWorkItem, Site, utcnow
from app.services.priority_center import candidate_fingerprint, collect_candidates, rank_candidates
from app.services.query_intents import save


def _candidate(key: str, **values):
    return {
        "key": key,
        "kind": "audit",
        "title": key,
        "description": "Begründung",
        "urgency": "week",
        "impact": 1,
        "business_weight": 1.0,
        "confidence": "derived",
        "effort": "medium",
        "source": {"label": "Quelle", "href": "/audit", "observed_at": None},
        "evidence": [],
        "suggested_work": {"kind": "local", "title": key, "notes": "Begründung"},
        **values,
    }


def test_priority_center_separates_prerequisites_and_uses_explainable_order():
    prerequisite = _candidate("setup:gsc", prerequisite=True, urgency="setup")
    quick_weekly = _candidate("content:a", business_weight=1.5, confidence="measured", effort="small")
    critical = _candidate("audit:server", urgency="now", impact=3, confidence="measured", effort="large")
    ordinary = _candidate("content:b", business_weight=1.0, confidence="derived", effort="small")

    result = rank_candidates([ordinary, prerequisite, quick_weekly, critical])

    assert [item["key"] for item in result["queue"]] == ["audit:server", "content:a", "content:b"]
    assert result["recommended"]["key"] == "audit:server"
    assert [item["key"] for item in result["prerequisites"]] == ["setup:gsc"]
    assert result["method"]["uses_composite_score"] is False


def test_audit_recheck_uses_later_own_crawl_without_closing_work(client, auth):
    site_id = client.post("/api/sites", headers=auth, json={
        "name": "Nachprüfung", "url": "https://recheck.example/",
    }).json()["id"]
    now = utcnow()
    with session_scope() as db:
        competitor = Competitor(site_id=site_id, name="Andere", url="https://other.example/", domain="other.example")
        db.add(competitor)
        db.flush()
        baseline = Crawl(site_id=site_id, status="completed", start_url="https://recheck.example/",
                         config={"max_urls": 100}, finished_at=now - timedelta(days=2))
        db.add(baseline)
        db.flush()
        for _ in range(2):
            db.add(Issue(crawl_id=baseline.id, url="https://recheck.example/", rule_id="http_4xx",
                         severity="critical", category="availability"))
        item = SeoWorkItem(site_id=site_id, kind="technical", status="planned", title="Prüfen",
                           origin="audit", origin_key=f"audit:{baseline.id}:http_4xx", created_at=now - timedelta(days=1))
        db.add(item)
        followup = Crawl(site_id=site_id, status="completed", start_url="https://recheck.example/",
                         config={"max_urls": 50}, started_at=now - timedelta(hours=2), finished_at=now - timedelta(hours=1))
        db.add(followup)
        db.flush()
        db.add(Issue(crawl_id=followup.id, url="https://recheck.example/", rule_id="http_4xx",
                     severity="critical", category="availability"))
        db.add(Crawl(site_id=site_id, competitor_id=competitor.id, status="completed", start_url=competitor.url,
                     started_at=now, finished_at=now))
        baseline_id, followup_id = baseline.id, followup.id

    response = client.get(f"/api/sites/{site_id}/priorities", headers=auth)
    assert response.status_code == 200, response.text
    result = response.json()
    work = next(row for row in result["active_work"] if row["title"] == "Prüfen")
    assert work["audit_recheck"] == {"baseline_crawl_id": baseline_id, "crawl_id": followup_id,
                                     "baseline_count": 2, "count": 1, "same_config": False,
                                     "config_status": "different", "model_status": "unknown"}
    assert any(row["key"] == f"audit:{followup_id}:http_4xx" for row in result["queue"])
    with session_scope() as db:
        assert db.scalar(select(SeoWorkItem.status).where(SeoWorkItem.site_id == site_id)) == "planned"
        followup = db.get(Crawl, followup_id)
        followup.started_at = now - timedelta(days=3)
    result = client.get(f"/api/sites/{site_id}/priorities", headers=auth).json()
    assert result["active_work"][0]["audit_recheck"] is None
    client.delete(f"/api/sites/{site_id}", headers=auth)


def test_audit_recheck_compares_original_urls_without_assuming_missing_are_fixed(client, auth):
    site_id = client.post("/api/sites", headers=auth, json={
        "name": "URL-Nachprüfung", "url": "https://url-recheck.example/",
    }).json()["id"]
    base = "https://url-recheck.example/"
    now = utcnow()
    with session_scope() as db:
        first = Crawl(site_id=site_id, status="completed", start_url=base, finished_at=now - timedelta(days=2),
                      config={"max_urls": 100}, stats={"score_version": 3})
        middle = Crawl(site_id=site_id, status="completed", start_url=base,
                       started_at=now - timedelta(hours=20), finished_at=now - timedelta(hours=19),
                       config={"max_urls": 100}, stats={"score_version": 3})
        later = Crawl(site_id=site_id, status="completed", start_url=base,
                      started_at=now - timedelta(hours=2), finished_at=now - timedelta(hours=1),
                      config={"max_urls": 100}, stats={"score_version": 3})
        db.add_all([first, middle, later])
        db.flush()
        item = SeoWorkItem(site_id=site_id, kind="technical", status="planned", title="Prüfen",
                           origin="audit", origin_key=f"audit:{first.id}:http_4xx", created_at=now - timedelta(days=1))
        db.add(item)
        db.add(Page(crawl_id=middle.id, url=base + "reported", is_html=True, status_code=200,
                    indexable=True, data={"truncated": False}))
        for suffix in ("reported", "absent", "missing", "blocked"):
            old_page = Page(crawl_id=first.id, url=base + suffix, is_html=True, status_code=200)
            db.add(old_page)
            db.flush()
            db.add(Issue(crawl_id=first.id, page_id=old_page.id, url=old_page.url,
                         rule_id="http_4xx", severity="critical", category="availability"))
            if suffix != "missing":
                page = Page(crawl_id=later.id, url=old_page.url, is_html=True, status_code=200,
                            blocked_by_robots=suffix == "blocked")
                db.add(page)
                db.flush()
                if suffix == "reported":
                    db.add(Issue(crawl_id=later.id, page_id=page.id, url=page.url,
                                 rule_id="http_4xx", severity="critical", category="availability"))
        db.flush()
        item_id, middle_id, first_id = item.id, middle.id, first.id
    result = client.get(f"/api/sites/{site_id}/priorities/audit-recheck/{item_id}", headers=auth)
    assert result.status_code == 200, result.text
    data = result.json()
    assert data["counts"] == {"reported": 1, "not_reported": 1, "unknown": 2}
    assert data["intermediate_crawl_id"] == middle_id and data["reported_again"] == 1
    assert data["config_status"] == data["model_status"] == "same"
    assert {row["url"].removeprefix(base): row["status"] for row in data["items"]} == {
        "reported": "reported", "absent": "not_reported", "missing": "unknown", "blocked": "unknown"}
    assert next(row for row in data["items"] if row["url"] == base + "reported")["reported_again"] is True
    stranger = client.post("/api/auth/register", json={"email": "audit-recheck-other@example.com", "password": "correct horse battery"}).json()
    stranger_auth = {"Authorization": f"Bearer {stranger['access_token']}"}
    assert client.get(f"/api/sites/{site_id}/priorities/audit-recheck/{item_id}", headers=stranger_auth).status_code == 404
    with session_scope() as db:
        assert db.get(SeoWorkItem, item_id).status == "planned"
        middle_page = db.scalar(select(Page).where(Page.crawl_id == middle_id, Page.url == base + "reported"))
        middle_page.data = {"truncated": True}
    truncated_result = client.get(f"/api/sites/{site_id}/priorities/audit-recheck/{item_id}", headers=auth).json()
    assert truncated_result["reported_again"] == 0
    with session_scope() as db:
        middle_page = db.scalar(select(Page).where(Page.crawl_id == middle_id, Page.url == base + "reported"))
        middle_page.data = {"truncated": False}
        db.get(Crawl, middle_id).config = {"max_urls": 10}
    changed = client.get(f"/api/sites/{site_id}/priorities/audit-recheck/{item_id}", headers=auth).json()
    assert changed["intermediate_crawl_id"] is None and changed["reported_again"] == 0
    with session_scope() as db:
        middle = db.get(Crawl, middle_id)
        middle.config = {"max_urls": 100}
        middle.stats = {"score_version": 2}
        db.get(Crawl, first_id).config = {}
    unknown = client.get(f"/api/sites/{site_id}/priorities/audit-recheck/{item_id}", headers=auth).json()
    assert unknown["config_status"] == "unknown" and unknown["reported_again"] == 0
    with session_scope() as db:
        db.get(Crawl, first_id).config = {"max_urls": 100}
    different_model = client.get(f"/api/sites/{site_id}/priorities/audit-recheck/{item_id}", headers=auth).json()
    assert different_model["config_status"] == "same" and different_model["reported_again"] == 0
    with session_scope() as db:
        db.get(Crawl, first_id).stats = {}
        db.get(Crawl, middle_id).stats = {"score_version": 3}
    unknown_model = client.get(f"/api/sites/{site_id}/priorities/audit-recheck/{item_id}", headers=auth).json()
    assert unknown_model["model_status"] == "unknown" and unknown_model["reported_again"] == 0
    client.delete(f"/api/sites/{site_id}", headers=auth)


@pytest.mark.parametrize("rule,field", [("title_missing", "title"), ("description_missing", "meta_description"), ("h1_missing", "h1")])
def test_audit_recheck_direct_observation_requires_unambiguous_complete_html(client, auth, rule, field):
    base = "https://direct-evidence.example/"
    site_id = client.post("/api/sites", headers=auth, json={"name": "Direct evidence", "url": base}).json()["id"]
    now = utcnow()
    with session_scope() as db:
        old = Crawl(site_id=site_id, start_url=base, status="completed", finished_at=now - timedelta(days=2))
        new = Crawl(site_id=site_id, start_url=base, status="completed", started_at=now - timedelta(hours=2),
                    finished_at=now - timedelta(hours=1))
        db.add_all([old, new])
        db.flush()
        item = SeoWorkItem(site_id=site_id, kind="technical", status="planned", title="Prüfen",
                           origin="audit", origin_key=f"audit:{old.id}:{rule}", created_at=now - timedelta(days=1))
        db.add(item)
        for suffix in ("present", "empty", "truncated", "noindex", "missing", "duplicate", "unknown_truncation"):
            page = Page(crawl_id=old.id, url=base + suffix, is_html=True, status_code=200)
            db.add(page)
            db.flush()
            db.add(Issue(crawl_id=old.id, page_id=page.id, url=page.url, rule_id=rule,
                         severity="medium", category="content"))
            if suffix != "missing":
                kwargs = {field: "A captured value" if suffix != "empty" else None}
                db.add(Page(crawl_id=new.id, url=page.url, is_html=True, status_code=200,
                            indexable=suffix != "noindex", data={} if suffix == "unknown_truncation" else {"truncated": suffix == "truncated"}, **kwargs))
                if suffix == "duplicate":
                    db.add(Page(crawl_id=new.id, url=page.url, is_html=True, status_code=200,
                                indexable=True, data={"truncated": False}, **kwargs))
        db.flush()
        item_id = item.id
    result = client.get(f"/api/sites/{site_id}/priorities/audit-recheck/{item_id}", headers=auth)
    assert result.status_code == 200 and result.json()["evidence_field"] == field
    observations = {row["url"].removeprefix(base): row["direct_observation"] for row in result.json()["items"]}
    assert observations == {"present": "present", "empty": "absent", "truncated": "unknown", "noindex": "unknown",
                            "missing": "unknown", "duplicate": "unknown", "unknown_truncation": "unknown"}
    assert "A captured value" not in result.text
    client.delete(f"/api/sites/{site_id}", headers=auth)


def test_candidate_fingerprint_changes_only_with_material_evidence():
    base = _candidate("audit:broken", evidence=[{"label": "Betroffene URLs", "value": 3}])
    same = {**base, "description": "Andere Formulierung"}
    changed = {**base, "evidence": [{"label": "Betroffene URLs", "value": 4}]}

    assert candidate_fingerprint(base) == candidate_fingerprint(same)
    assert candidate_fingerprint(base) != candidate_fingerprint(changed)


def test_priority_center_api_confirms_once_and_can_snooze_or_restore(client, auth):
    site = client.post("/api/sites", headers=auth, json={
        "name": "Prioritäten", "url": "https://priorities.example.org/",
    }).json()
    with session_scope() as db:
        db.add(Alert(site_id=site["id"], severity="critical", title="Website nicht erreichbar",
                     message="Uptime-Prüfung meldet einen Ausfall", data={"outcome": "unavailable"}))

    path = f"/api/sites/{site['id']}/priorities"
    result = client.get(path, headers=auth)
    assert result.status_code == 200, result.text
    data = result.json()
    assert data["recommended"]["urgency"] == "now"
    assert data["prerequisites"][0]["key"] == "setup:crawl"

    candidate = data["recommended"]
    stale = client.post(path + "/decisions", headers=auth, json={
        "candidate_id": candidate["id"], "fingerprint": "0" * 24, "action": "accept",
    })
    assert stale.status_code == 409
    body = {"candidate_id": candidate["id"], "fingerprint": candidate["fingerprint"], "action": "accept"}
    first = client.post(path + "/decisions", headers=auth, json=body)
    with session_scope() as db:
        db.query(Alert).filter(Alert.site_id == site["id"]).delete()
    second = client.post(path + "/decisions", headers=auth, json=body)
    assert first.status_code == second.status_code == 200
    assert first.json()["work_item_id"] == second.json()["work_item_id"]
    with session_scope() as db:
        assert db.query(SeoWorkItem).filter(SeoWorkItem.site_id == site["id"]).count() == 1

    setup = data["prerequisites"][0]
    snooze = client.post(path + "/decisions", headers=auth, json={
        "candidate_id": setup["id"], "fingerprint": setup["fingerprint"],
        "action": "snooze", "snooze_days": 7,
    })
    assert snooze.status_code == 200
    assert all(item["id"] != setup["id"] for item in client.get(path, headers=auth).json()["prerequisites"])
    hidden = client.get(path, headers=auth, params={"include_hidden": True}).json()["hidden"]
    assert hidden[0]["state"] == "snoozed"
    restored = client.post(path + "/decisions", headers=auth, json={
        "candidate_id": setup["id"], "fingerprint": setup["fingerprint"], "action": "restore",
    })
    assert restored.status_code == 200
    assert client.get(path, headers=auth).json()["prerequisites"][0]["id"] == setup["id"]


def test_ranking_opportunities_use_paired_data_and_existing_workflow(client, auth):
    site = client.post("/api/sites", headers=auth, json={"name": "Ranking", "url": "https://ranking.example/"}).json()
    sid = site["id"]
    url = "https://ranking.example/kueche"
    with session_scope() as db:
        db.add(Keyword(site_id=sid, keyword="küche planen", tracked=True))
        db.add(GscRow(site_id=sid, dataset="query_page", source="api", day=date(2026, 11, 20),
                      query="küche planen", page=url, clicks=3, impressions=100, position=8))
        db.add(GscRow(site_id=sid, dataset="query_page", source="csv", day=date(2026, 11, 20),
                      query="küche planen", page=url, clicks=3, impressions=900, position=8))
        db.add(GscRow(site_id=sid, dataset="query_page", source="api", day=date(2026, 11, 20),
                      query="ohne url", page=None, clicks=1, impressions=200, position=8))
    path = f"/api/sites/{sid}/priorities"
    response = client.get(path, headers=auth)
    assert response.status_code == 200, response.text
    rows = response.json()["ranking_opportunities"]
    assert len(rows) == 1
    item = rows[0]
    assert item["ranking"]["query"] == "küche planen"
    assert item["ranking"]["impressions"] == 100
    assert item["target_url"] == url
    assert item["ranking"]["crawl_found"] is False
    assert "kein auswertbarer Crawl" in item["description"]
    payload = {"candidate_id": item["id"], "fingerprint": item["fingerprint"]}
    no_ai = client.post(path + "/ranking-explanation", headers=auth, json=payload)
    assert no_ai.status_code == 400
    assert client.get(path, headers=auth).json()["ranking_opportunities"]
    bad = client.post(path + "/ranking-explanation", headers=auth, json=payload | {"fingerprint": "0" * 24})
    assert bad.status_code == 409
    first = client.post(path + "/decisions", headers=auth, json=payload | {"action": "accept"})
    second = client.post(path + "/decisions", headers=auth, json=payload | {"action": "accept"})
    assert first.status_code == second.status_code == 200
    assert first.json()["work_item_id"] == second.json()["work_item_id"]
    assert client.get(path, headers=auth).json()["ranking_opportunities"] == []


def test_priority_intent_is_advisory_and_does_not_revive_snoozed_work(client, auth):
    base = "https://priority-intent.example/"
    sid = client.post("/api/sites", headers=auth, json={"name": "Priority intent", "url": base}).json()["id"]
    url = base + "blog/post"
    with session_scope() as db:
        crawl = Crawl(site_id=sid, start_url=base, status="completed", finished_at=utcnow())
        db.add(crawl)
        db.flush()
        db.add(Page(crawl_id=crawl.id, url=url, is_html=True, status_code=200, indexable=True, data={}))
        db.add(GscRow(site_id=sid, dataset="query_page", source="api", day=date(2026, 12, 21),
                      query="produkt kaufen", page=url, clicks=3, impressions=100, position=8))
        save(db, sid, "produkt kaufen", "manual", {"intent": "transactional", "secondary": []})
    path = f"/api/sites/{sid}/priorities"
    candidate = client.get(path, headers=auth).json()["ranking_opportunities"][0]
    assert candidate["search_intent"]["provider"] == "manual"
    assert candidate["intent_page_review"]["status"] == "review"
    decision = client.post(path + "/decisions", headers=auth, json={
        "candidate_id": candidate["id"], "fingerprint": candidate["fingerprint"], "action": "snooze", "snooze_days": 7})
    assert decision.status_code == 200
    with session_scope() as db:
        save(db, sid, "produkt kaufen", "manual", {"intent": "informational", "secondary": []})
    result = client.get(path, headers=auth, params={"include_hidden": True}).json()
    assert not result["ranking_opportunities"]
    hidden = next(row for row in result["hidden"] if row["candidate_id"] == candidate["id"])
    assert hidden["fingerprint"] == candidate["fingerprint"]
    assert hidden["intent_page_review"]["status"] == "plausible"
    client.delete(f"/api/sites/{sid}", headers=auth)


def test_ranking_ai_is_explicit_and_handles_provider_failure(client, auth, monkeypatch):
    from app.api import integrations
    from app.integrations import ai
    from app.services import settings_store

    site = client.post("/api/sites", headers=auth, json={"name": "KI Ranking", "url": "https://ai-ranking.example/"}).json()
    sid = site["id"]
    with session_scope() as db:
        db.add(GscRow(site_id=sid, dataset="query_page", source="api", day=date(2026, 11, 20),
                      query="küche", page="https://ai-ranking.example/kueche", clicks=1, impressions=100, position=8))
    calls = []
    async def available(*args):
        return None
    async def complete(cfg, prompt):
        calls.append(prompt)
        return ai.Completion(text="Bitte die Suchintention prüfen.")
    monkeypatch.setattr(settings_store, "get_setting", lambda db, key: {"provider": "ollama", "model": "test"})
    monkeypatch.setattr(integrations, "_checked_model", available)
    monkeypatch.setattr(ai, "complete_with_metadata", complete)
    path = f"/api/sites/{sid}/priorities"
    item = client.get(path, headers=auth).json()["ranking_opportunities"][0]
    assert calls == []
    body = {"candidate_id": item["id"], "fingerprint": item["fingerprint"]}
    result = client.post(path + "/ranking-explanation", headers=auth, json=body)
    assert result.status_code == 200 and result.json()["output"] == "Bitte die Suchintention prüfen."
    assert len(calls) == 1 and "küche" in calls[0]
    async def failure(cfg, prompt):
        raise ai.AIError("Anbieter nicht erreichbar")
    monkeypatch.setattr(ai, "complete_with_metadata", failure)
    assert client.post(path + "/ranking-explanation", headers=auth, json=body).status_code == 400
    assert client.get(path, headers=auth).json()["ranking_opportunities"]


def _cro_site(client, auth, *runs):
    """Create a site with one CRO run per entry; each entry maps URL to (visits, finding status)."""
    site_id = client.post("/api/sites", headers=auth, json={"name": "CRO", "url": "https://cro-prio.example.org/"}).json()["id"]
    with session_scope() as db:
        for status, pages in runs:
            run = CroRun(site_id=site_id, status=status, finished_at=utcnow())
            db.add(run)
            db.flush()
            for url, (visits, finding) in pages.items():
                findings = {"mobile": [{"code": "cta_missing", "status": finding, "title": "Kein Handlungsaufruf erkannt"}],
                            "desktop": [{"code": "cta_missing", "status": finding, "title": "Kein Handlungsaufruf erkannt"}]}
                db.add(CroPageResult(run_id=run.id, url=url, visits=visits, findings=findings))
    return site_id


def _cro_candidates(site_id):
    with session_scope() as db:
        return [c for c in collect_candidates(db, db.get(Site, site_id)) if c["kind"] == "cro"]


def test_cro_candidates_use_latest_completed_run(client, auth):
    base = "https://cro-prio.example.org"
    site_id = _cro_site(
        client, auth, ("completed", {f"{base}/old": (5000, "issue")}),
        ("completed", {**{f"{base}/{n}": (n, "issue") for n in range(20)}, f"{base}/fine": (9000, "ok"),
                       f"{base}/unknown": (9000, "unknown")}),
        ("failed", {f"{base}/failed": (5000, "issue")}))
    found = _cro_candidates(site_id)
    assert [c["target_url"] for c in found] == [f"{base}/{n}" for n in range(19, 4, -1)]  # 15 most visited
    first = found[0]
    assert first["key"] == "cro:" + hashlib.sha256(first["target_url"].encode()).hexdigest()[:16]
    assert first["evidence"] == [{"label": "Handy und Desktop", "value": "Kein Handlungsaufruf erkannt"}]
    assert (first["confidence"], first["source"]["href"], first["source"]["observed_at"]) == ("derived", "/conversion-trust", None)
    client.delete(f"/api/sites/{site_id}", headers=auth)


def test_repeated_cro_finding_keeps_its_fingerprint(client, auth):
    page = "https://cro-prio.example.org/a"
    one = _cro_site(client, auth, ("completed", {page: (10, "issue")}))
    two = _cro_site(client, auth, ("completed", {page: (10, "issue")}), ("completed", {page: (12, "issue")}))
    prints = [candidate_fingerprint(_cro_candidates(site)[0]) for site in (one, two)]
    assert prints[0] == prints[1]
    for site in (one, two):
        client.delete(f"/api/sites/{site}", headers=auth)


def test_cro_without_visits_has_lowest_impact(client, auth):
    site_id = _cro_site(client, auth, ("completed", {"https://cro-prio.example.org/a": (None, "issue")}))
    assert _cro_candidates(site_id)[0]["impact"] == 1
    client.delete(f"/api/sites/{site_id}", headers=auth)


def test_cro_focus_prioritizes_selected_view_without_analytics(client, auth):
    base = "https://cro-prio.example.org"
    site_id = _cro_site(client, auth, ("completed", {f"{base}/desktop": (None, "issue"), f"{base}/mobile": (None, "issue")}))
    with session_scope() as db:
        run = db.scalar(select(CroRun).where(CroRun.site_id == site_id))
        run.summary = {"device_focus": "mobile"}
        for row in db.scalars(select(CroPageResult).where(CroPageResult.run_id == run.id)):
            findings = dict(row.findings)
            findings["desktop" if row.url.endswith("/mobile") else "mobile"] = []
            row.findings = findings
    results = _cro_candidates(site_id)
    assert [row["target_url"] for row in results] == [f"{base}/mobile", f"{base}/desktop"]
    assert [row["urgency"] for row in results] == ["week", "watch"]
    assert all(row["impact"] == 1 for row in results)
    client.delete(f"/api/sites/{site_id}", headers=auth)

def test_audit_distribution_keeps_legacy_decision_fingerprint():
    legacy = _candidate("audit:123:http_4xx", evidence=[
        {"label": "Betroffene URLs", "value": 4}, {"label": "Schweregrad", "value": "critical"},
    ])
    enriched = {**legacy, "evidence": [
        {"label": "Befunde", "value": 4}, {"label": "Betroffene URLs", "value": 2},
        {"label": "Schweregrad", "value": "critical"}, {"label": "Websiteweite Befunde", "value": 1},
    ]}
    assert candidate_fingerprint(enriched) == candidate_fingerprint(legacy)
    enriched["evidence"][0]["value"] = 5
    assert candidate_fingerprint(enriched) != candidate_fingerprint(legacy)


def test_audit_distribution_distinguishes_findings_pages_and_sitewide(client, auth):
    from app.models import Crawl, Issue

    base = "https://audit-distribution.example.org"
    site_id = client.post("/api/sites", headers=auth, json={
        "name": "Audit-Verteilung", "url": base + "/",
    }).json()["id"]
    with session_scope() as db:
        crawl = Crawl(site_id=site_id, start_url=base + "/", status="completed", finished_at=utcnow())
        db.add(crawl)
        db.flush()
        for page_id, url in [(1, base + "/blog/a"), (1, base + "/blog/a"),
                             (2, base + "/blog/b"), (None, base + "/")]:
            db.add(Issue(crawl_id=crawl.id, page_id=page_id, url=url, rule_id="http_4xx",
                         severity="critical", category="availability"))
    response = client.get(f"/api/sites/{site_id}/priorities", headers=auth)
    assert response.status_code == 200, response.text
    audit = [row for row in response.json()["queue"] if row["kind"] == "audit"]
    assert len(audit) == 1
    evidence = {item["label"]: item["value"] for item in audit[0]["evidence"]}
    assert evidence["Befunde"] == 4
    assert evidence["Betroffene URLs"] == 2
    assert evidence["Websiteweite Befunde"] == 1
    assert evidence["Häufige Pfade (Stichprobe)"] == "/blog/ (2)"
    client.delete(f"/api/sites/{site_id}", headers=auth)
