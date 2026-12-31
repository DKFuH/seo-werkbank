"""AI content draft for a content task: grounded evidence, fenced data, human approval unchanged."""
from __future__ import annotations

from datetime import date

import pytest

from app.api import integrations
from app.db import session_scope
from app.integrations import ai
from app.models import GscRow
from tests.conftest import wait_for_job


@pytest.fixture
def ai_provider(monkeypatch):
    original = integrations.get_setting

    def get_setting(db, name):
        if name == "ai":
            return {"provider": "ollama", "model": "test", "model_content": "content-model"}
        return original(db, name)

    async def available(cfg):
        return True

    monkeypatch.setattr(integrations, "get_setting", get_setting)
    monkeypatch.setattr(ai, "model_available", available)


def test_refresh_draft_uses_page_and_measured_queries(client, auth, crawled, monkeypatch, ai_provider):
    sid, base = crawled["site"]["id"], crawled["base"]
    client.put(f"/api/sites/{sid}/business-profile", headers=auth, json={"local_terms": ["Sohren"]})
    item = client.post(f"/api/sites/{sid}/content-refresh/work", headers=auth, json={
        "page_url": base + "/about", "queries": [{"query": "küchenstudio sohren"}]}).json()
    with session_scope() as db:
        db.add(GscRow(site_id=sid, dataset="query_page", source="api", day=date(2026, 12, 1),
                      query="küchenstudio sohren", page=base + "/about", impressions=120, clicks=4, position=6.5))
    seen = {}

    async def fake(cfg, prompt):
        seen.update(cfg=cfg, prompt=prompt)
        return ai.Completion("## Beratung in Sohren\nText [PRÜFEN: Öffnungszeiten]\n---\n- beantwortet küchenstudio sohren")

    monkeypatch.setattr(ai, "complete_with_metadata", fake)
    job = client.post("/api/ai/jobs", headers=auth, json={"task": "content_refresh_draft", "site_id": sid,
                                                          "work_item_id": item["id"]})
    assert job.status_code == 202, job.text
    result = wait_for_job(client, auth, job.json()["job_id"])
    assert result["status"] == "completed", result
    assert result["result"]["output"].startswith("## Beratung in Sohren")
    assert result["result"]["profile"] == "content" and seen["cfg"]["model"] == "content-model"
    data = ai.prompt_data(seen["prompt"])
    assert "küchenstudio sohren" in data and '"local": true' in data
    assert '"impressions": 120' in data and base + "/about" in data
    assert "[PRÜFEN" in seen["prompt"]  # the instruction forbids invented facts

    # Unknown task item, foreign user and approved proposals are refused.
    assert client.post("/api/ai/jobs", headers=auth, json={"task": "content_refresh_draft", "site_id": sid,
                                                           "work_item_id": 999999}).status_code == 404
    path = f"/api/sites/{sid}/seo-work/{item['id']}/content-proposal"
    client.put(path, headers=auth, json={"proposed_text": "Freigegebener Text"})
    client.post(path + "/approve", headers=auth)
    assert client.post("/api/ai/jobs", headers=auth, json={"task": "content_refresh_draft", "site_id": sid,
                                                           "work_item_id": item["id"]}).status_code == 409
    other = client.post("/api/auth/register", json={"email": "draft-other@example.com",
                                                    "password": "correct horse battery"}).json()
    h = {"Authorization": "Bearer " + other["access_token"]}
    assert client.post("/api/ai/jobs", headers=h, json={"task": "content_refresh_draft", "site_id": sid,
                                                        "work_item_id": item["id"]}).status_code == 404
