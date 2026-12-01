import asyncio
import time
from threading import Event
from types import SimpleNamespace

import pytest

from app.api import integrations
from app.integrations import ai
from tests.conftest import wait_for_job


@pytest.fixture
def ai_provider(monkeypatch):
    original = integrations.get_setting

    def get_setting(db, name):
        if name == "ai":
            return {"provider": "ollama", "model": "test", "api_key": "test-secret"}
        return original(db, name)

    monkeypatch.setattr(integrations, "get_setting", get_setting)


def test_slow_ai_job_returns_immediately_deduplicates_and_can_cancel(client, auth, crawled, monkeypatch, ai_provider):
    started = Event()
    stopped = Event()

    async def slow_complete(cfg, prompt):
        started.set()
        try:
            await asyncio.sleep(121)
        finally:
            stopped.set()
        return "unexpected completion"

    monkeypatch.setattr(ai, "complete_with_metadata", slow_complete)
    task = {"task": "explain_issue", "crawl_id": crawled["crawl_id"], "rule_id": "geo_snippet_limited"}
    before = time.monotonic()
    response = client.post("/api/ai/jobs", headers=auth, json=task)
    assert response.status_code == 202
    assert time.monotonic() - before < 5
    assert started.wait(5)
    job = response.json()["job_id"]
    assert client.post("/api/ai/jobs", headers=auth, json=task).json()["job_id"] == job
    assert client.get(f"/api/jobs/{job}", headers=auth).json()["status"] == "running"

    other = client.post("/api/auth/register", json={"email": "other-ai-job@example.com", "password": "other account password"})
    assert other.status_code == 201
    foreign = {"Authorization": f"Bearer {other.json()['access_token']}"}
    assert client.post("/api/ai/jobs", headers=foreign, json=task).status_code == 404
    assert client.get(f"/api/jobs/{job}", headers=foreign).status_code == 404
    assert client.post(f"/api/jobs/{job}/cancel", headers=foreign).status_code == 404
    assert client.post(f"/api/jobs/{job}/cancel", headers=auth).json()["cancelled"] is True
    assert wait_for_job(client, auth, job, timeout=5)["status"] == "cancelled"
    assert stopped.is_set()


def test_ai_job_completed_result_and_redacted_provider_failure(client, auth, crawled, monkeypatch, ai_provider, caplog):
    task = {"task": "explain_issue", "crawl_id": crawled["crawl_id"], "rule_id": "geo_snippet_limited"}

    async def success(cfg, prompt):
        return ai.Completion("fertig", truncated=True)

    monkeypatch.setattr(ai, "complete_with_metadata", success)
    completed = client.post("/api/ai/jobs", headers=auth, json=task)
    assert completed.status_code == 202
    result = wait_for_job(client, auth, completed.json()["job_id"], timeout=5)
    assert result["status"] == "completed"
    assert result["result"]["output"] == "fertig"
    assert result["result"]["truncated"] is True
    assert result["result"]["explanation_evidence"]["sources"]

    async def failure(cfg, prompt):
        raise ValueError(f"provider body contained {cfg['api_key']}")

    monkeypatch.setattr(ai, "complete_with_metadata", failure)
    failed = client.post("/api/ai/jobs", headers=auth, json=task)
    assert failed.status_code == 202
    job = wait_for_job(client, auth, failed.json()["job_id"], timeout=5)
    assert job["status"] == "failed"
    assert "Prüfe Anbieter" in job["error"]
    assert "test-secret" not in str(job) and "test-secret" not in caplog.text


def test_ai_job_timeout_has_a_clear_status_message(client, auth, crawled, monkeypatch, ai_provider):
    async def slow_complete(cfg, prompt):
        await asyncio.sleep(121)

    monkeypatch.setattr(ai, "complete_with_metadata", slow_complete)
    monkeypatch.setattr(integrations, "get_settings", lambda: SimpleNamespace(ai_timeout_seconds=0.1))
    response = client.post("/api/ai/jobs", headers=auth, json={
        "task": "explain_issue", "crawl_id": crawled["crawl_id"], "rule_id": "geo_snippet_limited",
    })
    assert response.status_code == 202
    job = wait_for_job(client, auth, response.json()["job_id"], timeout=5)
    assert job["status"] == "failed"
    assert "innerhalb von 0.1 Sekunden" in job["error"]
