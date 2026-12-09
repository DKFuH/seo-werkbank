import asyncio
import time
from threading import Event

import httpx
import pytest

from app.api import integrations
from app.config import get_settings
from app.integrations import ai
from tests.conftest import wait_for_job


@pytest.fixture(autouse=True)
def fresh_status_cache():
    ai.clear_status_cache()
    yield
    ai.clear_status_cache()


def _settings(monkeypatch, cfg):
    original = integrations.get_setting
    monkeypatch.setattr(integrations, "get_setting", lambda db, name: cfg if name == "ai" else original(db, name))


def _catalog(monkeypatch, models, calls=None):
    async def fake_status(cfg):
        if calls is not None:
            calls.append(cfg.get("model"))
        return {"provider": cfg["provider"], "available": models is not None, "models": models, "catalog": models}

    monkeypatch.setattr(ai, "status", fake_status)


@pytest.mark.asyncio
async def test_model_availability_is_cached_and_unknown_is_not_false(monkeypatch):
    calls = []
    _catalog(monkeypatch, ["llama3.1:latest"], calls)
    cfg = {"provider": "ollama", "base_url": "http://ollama", "model": "llama3.1"}
    assert await ai.model_available(cfg) is True
    assert await ai.model_available({**cfg, "model": "qwen:0.5b"}) is False
    assert len(calls) == 1  # same provider, one catalog request
    _catalog(monkeypatch, None)
    ai.clear_status_cache()
    assert await ai.model_available(cfg) is None
    assert await ai.model_available({"provider": "none"}) is None


@pytest.mark.asyncio
async def test_openai_catalog_is_used_for_availability(monkeypatch):
    def handle(request):
        return httpx.Response(200, json={"data": [{"id": "gpt-small"}]})

    original = httpx.AsyncClient
    monkeypatch.setattr(ai.httpx, "AsyncClient", lambda **kwargs: original(transport=httpx.MockTransport(handle), **kwargs))
    cfg = {"provider": "openai_compatible", "base_url": "https://compatible.example/v1", "model": "gpt-small", "api_key": "k"}
    assert await ai.model_available(cfg) is True
    assert await ai.model_available({**cfg, "model": "gpt-large"}) is False


def test_job_with_missing_profile_model_is_refused_without_any_provider_call(client, auth, crawled, monkeypatch):
    _settings(monkeypatch, {"provider": "ollama", "base_url": "http://ollama", "model": "base", "model_technical": "missing:8b"})
    _catalog(monkeypatch, ["base:latest"])
    requests = []

    async def complete(cfg, prompt):
        requests.append(cfg["model"])
        return ai.Completion("x")

    monkeypatch.setattr(ai, "complete_with_metadata", complete)
    payload = {"task": "explain_issue", "crawl_id": crawled["crawl_id"], "rule_id": "geo_snippet_limited"}
    for route in ("/api/ai/jobs", "/api/ai/run"):
        response = client.post(route, headers=auth, json=payload)
        assert response.status_code == 422
        assert "missing:8b" in response.json()["detail"] and "kein anderes Modell" in response.json()["detail"]
    assert requests == []  # no silent fallback to the base model


def test_unknown_availability_runs_and_reports_provider_and_billing(client, auth, crawled, monkeypatch):
    _settings(monkeypatch, {"provider": "openai_compatible", "base_url": "https://compatible.example/v1", "model": "m", "api_key": "secret"})
    _catalog(monkeypatch, None)

    async def complete(cfg, prompt):
        return ai.Completion("Antwort")

    monkeypatch.setattr(ai, "complete_with_metadata", complete)
    payload = {"task": "content_gaps", "site_id": client.get(f"/api/crawls/{crawled['crawl_id']}", headers=auth).json()["site_id"]}
    job = client.post("/api/ai/jobs", headers=auth, json=payload)
    assert job.status_code == 202
    result = wait_for_job(client, auth, job.json()["job_id"], timeout=10)["result"]
    assert result["provider"] == "openai_compatible" and result["billing_note"] == ai.BILLING_NOTE
    assert "secret" not in str(result)


def test_ollama_results_have_no_billing_note():
    assert ai.billing_note({"provider": "ollama"}) is None


def test_ai_calls_share_one_limited_slot_pool(client, auth, crawled, monkeypatch):
    assert get_settings().max_concurrent_ai_jobs == 1
    _settings(monkeypatch, {"provider": "ollama", "model": "m"})
    _catalog(monkeypatch, None)
    running, peak, release = [0], [0], Event()

    async def complete(cfg, prompt):
        running[0] += 1
        peak[0] = max(peak[0], running[0])
        while not release.is_set():
            await asyncio.sleep(0.02)
        running[0] -= 1
        return ai.Completion("fertig")

    monkeypatch.setattr(ai, "complete_with_metadata", complete)
    base = {"crawl_id": crawled["crawl_id"]}
    first = client.post("/api/ai/jobs", headers=auth, json={**base, "task": "prioritise_fixes"}).json()["job_id"]
    second = client.post("/api/ai/jobs", headers=auth, json={**base, "task": "action_plan"}).json()["job_id"]
    for _ in range(100):
        if client.get(f"/api/jobs/{second}", headers=auth).json()["message"] == "Wartet auf einen freien KI-Platz":
            break
        time.sleep(0.05)
    assert client.get(f"/api/jobs/{second}", headers=auth).json()["message"] == "Wartet auf einen freien KI-Platz"
    # A synchronous run gives up after the configured wait instead of hanging.
    monkeypatch.setattr(get_settings(), "ai_run_wait_seconds", 1)
    busy = client.post("/api/ai/run", headers=auth, json={**base, "task": "prioritise_fixes", "note": "sync"})
    assert busy.status_code == 429
    release.set()
    assert wait_for_job(client, auth, first, timeout=10)["status"] == "completed"
    assert wait_for_job(client, auth, second, timeout=10)["status"] == "completed"
    assert peak[0] == 1
