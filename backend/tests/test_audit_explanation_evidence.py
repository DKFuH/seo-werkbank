import json

from app.integrations import ai


def test_snippet_explanation_uses_curated_sources_separate_from_model(client, auth, crawled, monkeypatch):
    seen = {}

    async def fake_complete(cfg, prompt, system=ai.SYSTEM_PROMPT):
        seen["system"] = system
        seen["data"] = json.loads(prompt.split("DATA (JSON):\n", 1)[1])
        return ai.Completion("Eine Modellinterpretation mit https://example.invalid/erfunden.")

    monkeypatch.setattr(ai, "complete_with_metadata", fake_complete)
    response = client.post("/api/ai/run", headers=auth, json={
        "task": "explain_issue", "crawl_id": crawled["crawl_id"], "rule_id": "geo_snippet_limited",
    })
    assert response.status_code == 200
    result = response.json()
    evidence = result["explanation_evidence"]
    assert evidence == seen["data"]["explanation_evidence"]
    google = {source["section"]: source for source in evidence["sources"] if source["engine"] == "Google"}
    assert google["max-snippet"]["url"].endswith("#max-snippet")
    assert "max-snippet:-1 setzt kein allgemeines Zeichenlimit" in google["max-snippet"]["summary"]
    directive = google["Using the data-nosnippet HTML attribute"]
    assert directive["checked_on"] == "2026-12-01" and directive["evidence_class"] == "documented_directive"
    assert "div, span und section" in directive["summary"]
    assert "50-Prozent-Warnschwelle" in evidence["audit_method"]
    assert "example.invalid" in result["output"] and "example.invalid" not in json.dumps(evidence)
    assert "Do not invent policies" in seen["system"]


def test_explanation_marks_unavailable_source(client, auth, crawled, monkeypatch):
    async def fake_complete(cfg, prompt):
        return ai.Completion("Keine geprüfte Fundstelle.")

    monkeypatch.setattr(ai, "complete_with_metadata", fake_complete)
    response = client.post("/api/ai/run", headers=auth, json={
        "task": "explain_issue", "crawl_id": crawled["crawl_id"], "rule_id": "geo_no_date",
    })
    assert response.status_code == 200
    evidence = response.json()["explanation_evidence"]
    assert evidence["sources"] == []
    assert evidence["missing_source_note"] == "Für diesen Befund ist keine geprüfte Fundstelle hinterlegt."
