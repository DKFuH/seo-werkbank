import json

import httpx
import pytest

from app.integrations import ai


@pytest.mark.asyncio
@pytest.mark.parametrize(("provider", "base_url", "limit_field"), [
    ("ollama", "http://127.0.0.1:11434", "num_predict"),
    ("openai_compatible", "https://api.openai.com/v1", "max_completion_tokens"),
    ("openai_compatible", "https://compatible.example/v1", "max_tokens"),
])
async def test_generation_controls_and_truncation(monkeypatch, provider, base_url, limit_field):
    seen = []

    def handle(request):
        seen.append(json.loads(request.content))
        if provider == "ollama":
            return httpx.Response(200, json={"message": {"content": " Teilantwort "}, "done_reason": "length"})
        return httpx.Response(200, json={"choices": [{"message": {"content": " Teilantwort "}, "finish_reason": "length"}]})

    original = httpx.AsyncClient
    monkeypatch.setattr(ai.httpx, "AsyncClient", lambda **kwargs: original(transport=httpx.MockTransport(handle), **kwargs))
    result = await ai.complete_with_metadata({
        "provider": provider, "base_url": base_url, "model": "fixture",
        "temperature": "0.15", "max_output_tokens": "500",
    }, "Audit erklären")
    assert result == ai.Completion("Teilantwort", truncated=True)
    controls = seen[0]["options"] if provider == "ollama" else seen[0]
    assert controls[limit_field] == 500 and controls["temperature"] == 0.15


@pytest.mark.parametrize("options", [
    {"temperature": "NaN"}, {"temperature": "-0.1"}, {"temperature": "1.01"},
    {"max_output_tokens": "63"}, {"max_output_tokens": "4097"}, {"max_output_tokens": "600.5"},
    {"technical_temperature": "-0.1"}, {"technical_max_output_tokens": "4097"},
])
def test_admin_settings_reject_invalid_generation_options(client, auth, options):
    response = client.put("/api/settings", headers=auth, json={"ai": options})
    assert response.status_code == 422
    assert "Maximale Ausgabetoken" in response.json()["detail"]


@pytest.mark.parametrize(("task", "profile", "model"), [
    ("competitor_analysis", "summary", "summary-model"),
    ("explain_issue", "technical", "technical-model"),
    ("content_brief", "content", "briefing-model"),
    ("unmapped", "default", "base-model"),
])
def test_task_profiles_select_only_the_configured_model(task, profile, model):
    cfg = {
        "provider": "ollama", "model": "base-model", "model_summary": "summary-model",
        "model_technical": "technical-model", "model_content": "briefing-model", "max_output_tokens": "500",
    }
    effective, selected_profile = ai.task_configuration(cfg, task)
    assert selected_profile == profile
    assert effective["model"] == model
    assert effective["provider"] == "ollama" and effective["max_output_tokens"] == "500"
    assert cfg["model"] == "base-model"
    assert ai.task_configuration({"model": "base-model"}, task)[1] == "default"


def test_model_catalog_respects_exact_ollama_tags_and_unknown_availability():
    cfg = {"provider": "ollama", "model": "default", "model_technical": "technical:8b"}
    profiles = {item["profile"]: item for item in ai.profile_availability(cfg, ["default:latest", "technical:3b"])}
    assert profiles["summary"]["available"] is True and profiles["summary"]["uses_default"]
    assert profiles["technical"]["available"] is False
    assert all(item["available"] is None for item in ai.profile_availability(cfg, None))


def test_technical_budget_only_overrides_technical_tasks():
    cfg = {
        "provider": "ollama", "model": "existing-model", "temperature": "0.35", "max_output_tokens": "800",
        "technical_temperature": "0.15", "technical_max_output_tokens": "500",
    }
    technical, profile = ai.task_configuration(cfg, "explain_issue")
    default, other_profile = ai.task_configuration(cfg, "content_brief")
    _, _, request = ai._chat_request(technical, "technical fixture", "system", stream=False)
    assert profile == "technical" and technical["model"] == cfg["model"]
    assert request["options"] == {"temperature": 0.15, "num_predict": 500, "num_ctx": 8192}
    assert other_profile == "default" and default["max_output_tokens"] == "800"


def test_profile_settings_are_validated_and_saved(client, auth):
    route = "/api/settings"
    assert client.put(route, headers=auth, json={"ai": {"model_technical": "x" * 161}}).status_code == 422
    assert client.put(route, headers=auth, json={"ai": {"model_content": " model:8b "}}).status_code == 200
    assert client.get(route, headers=auth).json()["ai"]["model_content"] == "model:8b"


@pytest.mark.asyncio
@pytest.mark.parametrize(("provider", "content_type", "body", "partials"), [
    ("ollama", "application/x-ndjson",
     '{"message":{"content":"Erste"}}\n{"message":{"content":" Antwort"},"done":true,"done_reason":"length"}\n',
     ["Erste", "Erste Antwort"]),
    ("openai_compatible", "text/event-stream",
     'data: {"choices":[{"delta":{"content":"Erste"},"finish_reason":null}]}\n\n'
     'data: {"choices":[{"delta":{"content":" Antwort"},"finish_reason":"length"}]}\n\n',
     ["Erste", "Erste Antwort"]),
    ("openai_compatible", "application/json",
     '{"choices":[{"message":{"content":"Erste Antwort"},"finish_reason":"length"}]}', []),
])
async def test_stream_adapters_report_partial_and_final_output(monkeypatch, provider, content_type, body, partials):
    def handle(request):
        assert json.loads(request.content)["stream"] is True
        return httpx.Response(200, headers={"content-type": content_type}, text=body)

    original = httpx.AsyncClient
    monkeypatch.setattr(ai.httpx, "AsyncClient", lambda **kwargs: original(transport=httpx.MockTransport(handle), **kwargs))
    seen = []
    result = await ai.stream_completion({"provider": provider, "base_url": "https://example.net", "model": "fixture"}, "Test", seen.append)
    assert seen == partials
    assert result == ai.Completion("Erste Antwort", truncated=True)
