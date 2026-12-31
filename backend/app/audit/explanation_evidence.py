"""Curated source context for explanations of audit findings."""

_GOOGLE_ROBOTS = "https://developers.google.com/search/docs/crawling-indexing/robots-meta-tag"
_GOOGLE_SNIPPET_SOURCES = (
    {
        "engine": "Google",
        "url": _GOOGLE_ROBOTS + "#max-snippet",
        "section": "max-snippet",
        "checked_on": "2026-12-01",
        "evidence_class": "documented_directive",
        "summary": "max-snippet:0 bzw. nosnippet unterbinden Textauszüge. max-snippet:-1 setzt kein allgemeines Zeichenlimit.",
    },
    {
        "engine": "Google",
        "url": _GOOGLE_ROBOTS + "#data-nosnippet",
        "section": "Using the data-nosnippet HTML attribute",
        "checked_on": "2026-12-01",
        "evidence_class": "documented_directive",
        "summary": "data-nosnippet schließt markierten Text aus und gilt weiter, wenn kein allgemeines Zeichenlimit gesetzt ist. Google unterstützt das boolesche Attribut auf div, span und section.",
    },
)
_ENGINE_CHECKED = {"google": "2026-12-31", "bing": "2026-11-23", "brave": "2026-11-23"}


def explanation_evidence(rule: dict) -> dict:
    sources = [entry.copy() for entry in _GOOGLE_SNIPPET_SOURCES] if rule["id"] == "geo_snippet_limited" else []
    for engine, entry in rule["search_engines"].items():
        if entry["status"] == "related_guidance" and engine in _ENGINE_CHECKED:
            sources.append({
                "engine": engine.capitalize(),
                "url": entry["documentation"],
                "section": entry["section"],
                "checked_on": _ENGINE_CHECKED[engine],
                "evidence_class": "documented_guidance" if entry["evidence"] == "quoted" else "related_topic",
                "summary": entry.get("note") or entry["quote"],
            })
    return {
        "sources": sources,
        "audit_rule": rule["classification_label"],
        "audit_method": (
            "Die 50-Prozent-Warnschwelle und die statische HTML-Textmessung sind Heuristiken der SEO-Werkbank."
            if rule["id"] == "geo_snippet_limited" else None
        ),
        "missing_source_note": None if sources else "Für diesen Befund ist keine geprüfte Fundstelle hinterlegt.",
    }


