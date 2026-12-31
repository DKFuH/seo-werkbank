"""Conservative bilingual search-intent evidence and DataForSEO response mapping.

Intent is inferred, never a measured conversion. Unknown is preferable to a
silent informational default. Local and own-brand cues are orthogonal.
"""
from __future__ import annotations

import math
import re
from collections.abc import Mapping

INTENTS = ("informational", "commercial", "transactional", "navigational", "unknown")
RULE_VERSION = "rules-v1"
SIGNALS = {
    "informational": ("wie", "was", "warum", "wann", "anleitung", "ratgeber", "erklärung", "tipps", "ideen",
                      "how", "what", "why", "when", "guide", "tutorial", "tips", "meaning", "definition"),
    "commercial": ("vergleich", "vergleichen", "test", "testsieger", "erfahrungen", "bewertungen", "beste",
                   "besten", "alternative", "alternativen", "empfehlung", "preis", "preise", "kosten",
                   "best", "compare", "comparison", "review", "reviews", "vs", "versus", "price", "prices", "cost"),
    "transactional": ("kaufen", "bestellen", "buchen", "beauftragen", "angebot anfordern", "termin vereinbaren",
                      "termin buchen", "jetzt kaufen", "download", "buy", "order", "book", "purchase", "get a quote"),
    "navigational": ("login", "anmelden", "offizielle website", "homepage", "website", "kontakt", "telefonnummer",
                     "official", "sign in", "contact", "phone number"),
}
LOCAL = ("in der nähe", "nähe", "umgebung", "vor ort", "near me", "nearby", "closest")
_WEIGHT = {"transactional": 3, "commercial": 2, "informational": 2, "navigational": 2}


def normalize(keyword: str) -> str:
    return " ".join(keyword.lower().split())


def _words(text: str) -> str:
    return " ".join(re.findall(r"[^\W_]+", text.lower(), re.UNICODE))


def _hits(keyword: str, terms: tuple | list) -> list[str]:
    padded = f" {_words(keyword)} "
    return [s for s in terms if isinstance(s, str) and _words(s) and f" {_words(s)} " in padded]


def classify(keyword: str, profile: Mapping | None = None) -> dict:
    profile = profile or {}
    local_terms = profile.get("local_terms") or []
    brand_terms = profile.get("brand_terms") or []
    local = _hits(keyword, LOCAL + tuple(local_terms if isinstance(local_terms, list) else []))
    brand = _hits(keyword, brand_terms if isinstance(brand_terms, list) else [])
    hits = {name: _hits(keyword, words) for name, words in SIGNALS.items()}
    ranked = sorted((name for name in hits if hits[name]), key=lambda name: -len(hits[name]) * _WEIGHT[name])
    # Equal scores are intentionally unresolved, with both candidates retained.
    scores = {name: len(hits[name]) * _WEIGHT[name] for name in ranked}
    primary = ranked[0] if ranked and (len(ranked) == 1 or scores[ranked[0]] != scores[ranked[1]]) else "unknown"
    if not ranked and brand and _words(keyword) in {_words(value) for value in brand}:
        primary = "navigational"
    secondary = [name for name in ranked if name != primary]
    return {"intent": primary, "secondary": secondary, "local": bool(local), "own_brand": bool(brand),
            "confidence": None, "confidence_kind": None, "evidence": {"signals": {k: v for k, v in hits.items() if v},
            "local_signals": local, "brand_signals": brand}, "method": RULE_VERSION}


def _probability(value) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return float(value) if math.isfinite(value) and 0 <= value <= 1 else None


def map_dataforseo(payload: dict, requested: list[str], profile: Mapping | None = None) -> dict:
    """Parse documented provider data. Missing rows remain missing, not informational."""
    if payload.get("status_code") != 20000 or payload.get("tasks_error"):
        raise ValueError("DataForSEO: Anfrage fehlgeschlagen")
    tasks = payload.get("tasks") or []
    if len(tasks) != 1 or tasks[0].get("status_code") != 20000:
        raise ValueError("DataForSEO: Aufgabe fehlgeschlagen")
    requested = set(requested)
    output = {}
    for result in tasks[0].get("result") or []:
        for item in result.get("items") or []:
            if not isinstance(item, dict) or not isinstance(item.get("keyword"), str):
                continue
            key = normalize(item["keyword"])
            if key not in requested or key in output:
                continue
            data = item.get("keyword_intent") or {}
            primary = data.get("label")
            if primary not in INTENTS[:-1]:
                continue
            secondary = []
            evidence = []
            for entry in item.get("secondary_keyword_intents") or []:
                if isinstance(entry, dict) and entry.get("label") in INTENTS[:-1] and entry["label"] != primary:
                    if entry["label"] not in secondary:
                        secondary.append(entry["label"])
                        evidence.append({"intent": entry["label"], "probability": _probability(entry.get("probability"))})
            rule = classify(key, profile)
            probability = _probability(data.get("probability"))
            output[key] = {"intent": primary, "secondary": secondary, "local": rule["local"],
                           "own_brand": rule["own_brand"], "confidence": probability,
                           "confidence_kind": "provider_probability" if probability is not None else None,
                           "evidence": {"secondary_provider_probabilities": evidence,
                                        "local_signals": rule["evidence"]["local_signals"],
                                        "brand_signals": rule["evidence"]["brand_signals"]},
                           "method": "dataforseo_labs_google_search_intent"}
    return {"items": output, "cost_usd": payload.get("cost")}
