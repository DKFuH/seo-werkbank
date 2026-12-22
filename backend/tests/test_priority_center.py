"""Priority Center ordering and confirmed workflow tests."""
from __future__ import annotations

from app.db import session_scope
from app.models import Alert, SeoWorkItem
from app.services.priority_center import candidate_fingerprint, rank_candidates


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
