"""Conservative search-intent/page-type review, not a relevance score."""
from __future__ import annotations


def intent_page_review(intent: dict, hint: dict | None) -> dict:
    primary = intent.get("intent")
    secondary = intent.get("secondary") or []
    kind = (hint or {}).get("type")
    label = (hint or {}).get("label")
    result = {"status": "unknown", "page_type": kind, "page_type_label": label,
              "reason": "Keine eindeutige Suchintention oder kein auswertbarer Seitentyp."}
    if not primary or primary == "unknown":
        return result
    if secondary:
        return {**result, "status": "mixed", "reason": "Mehrere mögliche Suchintentionen; keine automatische Abweichung."}
    if not kind or kind == "unknown":
        return result
    if (primary, kind) in {("informational", "product"), ("transactional", "article")}:
        return {**result, "status": "review",
                "reason": "Suchintention und Seitentyp können auseinanderliegen. Inhalt und Nutzererwartung manuell prüfen."}
    if (primary, kind) in {
        ("informational", "article"), ("commercial", "article"), ("commercial", "listing"),
        ("commercial", "product"), ("transactional", "product"), ("transactional", "service"),
        ("transactional", "listing"), ("transactional", "landing"), ("navigational", "home"),
        ("navigational", "utility"), ("navigational", "location"),
    }:
        return {**result, "status": "plausible", "reason": "Seitentyp ist für die Suchintention plausibel; Inhalt bleibt zu prüfen."}
    return {**result, "reason": "Für diese Kombination gibt es keine eindeutige Prüfregel."}
