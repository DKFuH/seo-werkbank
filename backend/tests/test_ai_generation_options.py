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
])
def test_admin_settings_reject_invalid_generation_options(client, auth, options):
    response = client.put("/api/settings", headers=auth, json={"ai": options})
    assert response.status_code == 422
    assert "Maximale Ausgabetoken" in response.json()["detail"]
