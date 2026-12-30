"""Search intent rules, provider parsing, site isolation and explicit cost confirmation."""
from __future__ import annotations

from datetime import date

from app.db import session_scope
from app.keywords.intent import classify, map_dataforseo, normalize
from app.models import GscRow, SearchProviderRow


def test_bilingual_signals_and_unknown():
    assert classify("Küche kaufen")["intent"] == "transactional"
    assert classify("kitchen buy")["intent"] == "transactional"
    assert classify("Küche Vergleich")["intent"] == "commercial"
    assert classify("Wie plane ich eine Küche")["intent"] == "informational"
    assert classify("Küchenstudio")["intent"] == "unknown"
    assert classify("Küche kaufen Vergleich")["secondary"] == ["commercial"]
    assert classify("was kostet eine Küche Preis")["intent"] == "unknown"
    assert classify("kitchen showroom near me")["local"]
    result = classify("Klas Küchen kaufen Sohren", {"brand_terms": ["Klas Küchen"], "local_terms": ["Sohren"]})
    assert result["intent"] == "transactional" and result["local"] and result["own_brand"]
    assert result["confidence"] is None
    assert normalize("  Maß  Küche ") == "maß küche"


def test_provider_preserves_probability_and_excludes_unrequested_results():
    payload = {"status_code": 20000, "tasks_error": 0, "cost": 0.02, "tasks": [
        {"status_code": 20000, "result": [{"items": [
            {"keyword": "küche kaufen", "keyword_intent": {"label": "transactional", "probability": .81},
             "secondary_keyword_intents": [{"label": "commercial", "probability": .17}]},
            {"keyword": "external", "keyword_intent": {"label": "informational", "probability": 1.0}},
        ]}]}]}
    data = map_dataforseo(payload, ["küche kaufen", "missing"])
    assert data["cost_usd"] == .02
    assert set(data["items"]) == {"küche kaufen"}
    result = data["items"]["küche kaufen"]
    assert result["intent"] == "transactional" and result["secondary"] == ["commercial"]
    assert result["confidence"] == .81 and result["confidence_kind"] == "provider_probability"


def test_api_cost_gate_cache_and_override(client, auth, fixture_site, monkeypatch):
    site = client.post("/api/sites", headers=auth, json={"name": "Intent", "url": fixture_site.url + "/"}).json()
    sid = site["id"]
    root = f"/api/sites/{sid}/rank-gsc"
    assert client.post(root + "/keywords", headers=auth, json={"keyword": "Küche kaufen"}).status_code == 201
    url = root + "/intents"
    with session_scope() as db:
        db.add(GscRow(site_id=sid, dataset="query_page", source="api", day=date(2026, 12, 21),
                      query="Google Vergleich", page=fixture_site.url, impressions=20, clicks=1, position=5))
        db.add(SearchProviderRow(site_id=sid, provider="bing", dimension="query", granularity="week",
                                key="Bing Hilfe", key_hash="a" * 64, period_start=date(2026, 12, 14),
                                period_end=date(2026, 12, 20)))
    assert client.get(url, headers=auth, params={"source": "google"}).json()["rows"][0]["keyword"] == "google vergleich"
    assert client.get(url, headers=auth, params={"source": "bing"}).json()["rows"][0]["keyword"] == "bing hilfe"
    r = client.get(url, headers=auth, params={"source": "keyword"}).json()
    assert r["rows"][0]["classification"]["intent"] == "transactional"
    body = {"keywords": ["Küche kaufen"], "provider": "dataforseo"}
    assert client.post(url + "/classify", headers=auth, json=body).status_code == 422
    from app.services import query_intents as qi
    calls = []

    async def paid(db, site, user_id, keys):
        calls.append(keys)
        return {"items": {k: {**classify(k), "intent": "commercial", "confidence": .7,
                              "confidence_kind": "provider_probability", "method": "test-provider"} for k in keys},
                "cost_usd": .01}

    monkeypatch.setattr(qi.ext, "status", lambda *args: {"connected": True})
    monkeypatch.setattr(qi, "dataforseo", paid)
    body["acknowledge_cost"] = True
    assert client.post(url + "/classify", headers=auth, json=body).json()["classified"] == 1
    assert client.post(url + "/classify", headers=auth, json=body).json()["cached"] == 1
    assert calls == [["küche kaufen"]]
    got = client.get(url, headers=auth, params={"provider": "dataforseo", "source": "keyword"}).json()
    assert got["rows"][0]["classification"]["intent"] == "commercial"
    assert client.put(url + "/manual", headers=auth, json={"keyword": "Küche kaufen", "intent": "navigational"}).status_code == 200
    assert client.get(url, headers=auth, params={"provider": "dataforseo", "source": "keyword"}).json()["rows"][0]["classification"]["provider"] == "manual"
    assert client.delete(url + "/manual", headers=auth, params={"keyword": "Küche kaufen"}).status_code == 204
    assert client.get(url, headers=auth, params={"provider": "dataforseo", "source": "keyword"}).json()["rows"][0]["classification"]["provider"] == "dataforseo"
    assert client.post(url + "/classify", headers=auth, json={"keywords": ["not in site"]}).status_code == 422
    other = client.post("/api/auth/register", json={"email": "intent-other@example.com", "password": "correct horse battery"}).json()
    assert client.get(url, headers={"Authorization": f"Bearer {other['access_token']}"}).status_code in (403, 404)
