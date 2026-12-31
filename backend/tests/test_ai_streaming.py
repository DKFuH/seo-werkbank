import asyncio
import json
from threading import Event

import httpx
import pytest

from app.api import integrations
from app.db import session_scope
from app.integrations import ai
from app.jobs import mark_interrupted_jobs
from app.models import Job
from tests.conftest import wait_for_job


@pytest.fixture
def streaming(monkeypatch):
    original = integrations.get_setting
    monkeypatch.setattr(integrations, "get_setting", lambda db, name: {
        "provider": "ollama", "model": "m", "stream_responses": "true",
    } if name == "ai" else original(db, name))

    async def unknown(cfg):
        return None

    monkeypatch.setattr(ai, "model_available", unknown)


def _payload(crawled):
    return {"task": "explain_issue", "crawl_id": crawled["crawl_id"], "rule_id": "geo_snippet_limited"}


def test_provider_error_mid_stream_keeps_partial_answer_marked(client, auth, crawled, monkeypatch, streaming):
    async def stream(cfg, prompt, on_partial):
        on_partial("Erster Teil")
        raise ai.AIError("HTTP 500 mit https://secret.example/?key=abc")

    monkeypatch.setattr(ai, "stream_completion", stream)
    job = wait_for_job(client, auth, client.post("/api/ai/jobs", headers=auth, json=_payload(crawled)).json()["job_id"], timeout=10)
    assert job["status"] == "failed"
    assert job["result"]["partial_output"] == "Erster Teil" and job["result"]["stop_reason"] == "provider_error"
    assert job["result"]["incomplete"] is True and job["result"]["model"] == "m"
    assert "secret.example" not in json.dumps(job)


def test_stream_without_completion_signal_is_incomplete(client, auth, crawled, monkeypatch, streaming):
    async def stream(cfg, prompt, on_partial):
        on_partial("Halb")
        raise ai.StreamEnded("Der Antwortstrom endete ohne Abschluss.")

    monkeypatch.setattr(ai, "stream_completion", stream)
    job = wait_for_job(client, auth, client.post("/api/ai/jobs", headers=auth, json=_payload(crawled)).json()["job_id"], timeout=10)
    assert job["status"] == "failed" and job["result"]["stop_reason"] == "stream_ended"
    assert "ohne Abschluss" in job["error"]


def test_timeout_keeps_partial_answer(client, auth, crawled, monkeypatch, streaming):
    from app.config import get_settings
    monkeypatch.setattr(get_settings(), "ai_timeout_seconds", 1)

    async def stream(cfg, prompt, on_partial):
        on_partial("Langsam")
        await asyncio.sleep(30)

    monkeypatch.setattr(ai, "stream_completion", stream)
    job = wait_for_job(client, auth, client.post("/api/ai/jobs", headers=auth, json=_payload(crawled)).json()["job_id"], timeout=10)
    assert job["status"] == "failed" and job["result"]["stop_reason"] == "timeout"
    assert job["result"]["partial_output"] == "Langsam"


def test_provider_without_streaming_falls_back_once_to_the_same_model(client, auth, crawled, monkeypatch, streaming):
    calls = []

    async def stream(cfg, prompt, on_partial):
        calls.append(("stream", cfg["model"]))
        raise ai.StreamingUnsupported("Der KI-Anbieter lehnt Streaming ab (HTTP 400)")

    async def complete(cfg, prompt):
        calls.append(("complete", cfg["model"]))
        return ai.Completion("Vollständige Antwort")

    monkeypatch.setattr(ai, "stream_completion", stream)
    monkeypatch.setattr(ai, "complete_with_metadata", complete)
    job = wait_for_job(client, auth, client.post("/api/ai/jobs", headers=auth, json=_payload(crawled)).json()["job_id"], timeout=10)
    assert job["status"] == "completed" and job["result"]["output"] == "Vollständige Antwort"
    assert job["result"]["streaming_fallback"] is True
    assert calls == [("stream", "m"), ("complete", "m")]


@pytest.mark.asyncio
@pytest.mark.parametrize("status", [400, 404, 415, 501])
async def test_stream_adapter_reports_rejected_streaming(monkeypatch, status):
    original = httpx.AsyncClient
    monkeypatch.setattr(ai.httpx, "AsyncClient", lambda **kwargs: original(
        transport=httpx.MockTransport(lambda request: httpx.Response(status, text="nope")), **kwargs))
    with pytest.raises(ai.StreamingUnsupported):
        await ai.stream_completion({"provider": "openai_compatible", "base_url": "https://x.example/v1", "model": "m"}, "p", lambda _: None)


@pytest.mark.asyncio
async def test_stream_adapter_rejects_malformed_and_unterminated_streams(monkeypatch):
    bodies = iter(['{"message":{"content":"a"}}\nnot json\n', '{"message":{"content":"a"}}\n'])
    original = httpx.AsyncClient
    monkeypatch.setattr(ai.httpx, "AsyncClient", lambda **kwargs: original(
        transport=httpx.MockTransport(lambda request: httpx.Response(200, text=next(bodies))), **kwargs))
    cfg = {"provider": "ollama", "base_url": "http://ollama", "model": "m"}
    with pytest.raises(ai.AIError, match="ungültigen"):
        await ai.stream_completion(cfg, "p", lambda _: None)
    with pytest.raises(ai.StreamEnded):
        await ai.stream_completion(cfg, "p", lambda _: None)


def test_job_polling_is_not_cached_and_owner_only(client, auth, crawled, monkeypatch, streaming):
    gate = Event()

    async def stream(cfg, prompt, on_partial):
        on_partial("Teil")
        gate.set()
        await asyncio.sleep(60)

    monkeypatch.setattr(ai, "stream_completion", stream)
    job_id = client.post("/api/ai/jobs", headers=auth, json=_payload(crawled)).json()["job_id"]
    assert gate.wait(5)
    response = client.get(f"/api/jobs/{job_id}", headers=auth)
    assert response.headers["cache-control"] == "no-store"
    other = client.post("/api/auth/register", json={"email": "stream-foreign@example.com", "password": "other account password"})
    assert client.get(f"/api/jobs/{job_id}", headers={"Authorization": f"Bearer {other.json()['access_token']}"}).status_code == 404
    client.post(f"/api/jobs/{job_id}/cancel", headers=auth)
    wait_for_job(client, auth, job_id, timeout=5)


def test_restart_keeps_streamed_partial_as_interrupted(client):
    with session_scope() as db:
        running = Job(kind="ai", status="running", result={"partial_output": "Bis hier"})
        empty = Job(kind="ai", status="queued", result={})
        db.add_all([running, empty])
        db.flush()
        ids = running.id, empty.id
    mark_interrupted_jobs()
    with session_scope() as db:
        first, second = (db.get(Job, i) for i in ids)
        assert first.status == "failed"
        assert first.result == {"partial_output": "Bis hier", "incomplete": True, "stop_reason": "interrupted"}
        assert second.result == {}
