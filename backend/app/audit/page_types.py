"""Explainable page-type hints from stored crawl evidence (never a ranking score)."""
from __future__ import annotations

import re
from urllib.parse import unquote, urlsplit

PAGE_TYPE_LABELS = {
    "home": "Startseite",
    "article": "Ratgeber / Artikel",
    "product": "Produktseite",
    "listing": "Kategorie / Übersicht",
    "service": "Leistungsseite",
    "location": "Standortseite",
    "landing": "Landingpage",
    "utility": "Funktionsseite",
    "unknown": "Unbekannt",
}

# Exact path segments, not arbitrary title substrings; weak signals only.
_PATH_TYPES = {
    "article": {"blog", "artikel", "articles", "ratgeber", "guide", "guides", "news"},
    "product": {"produkt", "product"},
    "listing": {"kategorie", "category", "categories", "collection", "collections"},
    "service": {"leistung", "leistungen", "service", "services", "dienstleistungen"},
    "location": {"standort", "standorte", "location", "locations"},
    "landing": {"lp", "landingpage", "landingpages"},
}
_UTILITY = {"impressum", "datenschutz", "privacy", "privacy-policy", "agb", "terms",
            "kontakt", "contact", "cookies", "warenkorb", "cart", "checkout", "login", "konto", "account"}
_SCHEMA_TYPES = {
    "article": {"Article", "BlogPosting", "NewsArticle", "TechArticle", "HowTo"},
    "product": {"Product"},
    "listing": {"CollectionPage", "ItemList"},
    "service": {"Service"},
}
_REVIEW = {
    "home": "Positionierung, Orientierung und zentrale Handlungsziele prüfen.",
    "article": "Antwort auf die Nutzerfrage, Quellen und passende weiterführende Links prüfen.",
    "product": "Produktdetails, Preis bzw. Angebotsbedingungen und Handlungsziel prüfen, soweit anwendbar.",
    "listing": "Orientierung, relevante Einträge und Wege zu den Detailseiten prüfen.",
    "service": "Nutzen, Leistungsumfang, Nachweise und verständlichen Kontaktweg prüfen.",
    "location": "Standortbezug, Kontaktinformationen und konsistente lokale Angaben prüfen.",
    "landing": "Ein klares Handlungsziel und verständlichen nächsten Schritt prüfen.",
    "utility": "Funktion und Auffindbarkeit prüfen; kein pauschaler Content-Mengenbedarf.",
}


def apply_page_type_override(hint: dict, page_type: str | None) -> dict:
    if page_type is None or page_type not in PAGE_TYPE_LABELS:
        return {**hint, "source": "crawl"}
    return {**hint, "type": page_type, "label": PAGE_TYPE_LABELS[page_type], "source": "manual",
            "reason": "Manuell für diese Projekt-URL festgelegt.", "review_hint": _REVIEW.get(page_type)}


def rule_context(rule_id: str, page_type: str) -> str | None:
    """Offer a review question, never disable findings or alter their score."""
    if rule_id == "schema_none":
        examples = {
            "article": "Article für einen redaktionellen Beitrag",
            "product": "Product für ein tatsächlich beschriebenes Produkt",
            "listing": "CollectionPage für eine Übersicht",
            "service": "Service für eine tatsächlich beschriebene Leistung",
            "location": "LocalBusiness für einen tatsächlich beschriebenen Standort",
            "home": "WebSite oder Organization für die Website beziehungsweise Organisation",
            "landing": "WebPage für die Seite und gegebenenfalls ihren konkreten Inhalt",
            "utility": "WebPage für die Funktionsseite",
        }
        example = examples.get(page_type)
        if example:
            return (f"Prüfen, ob {example} zum sichtbaren Inhalt passt. "
                    "Strukturierte Daten sind keine Garantie für Rich Results.")
        return "Seitentyp unklar: Passende strukturierte Daten anhand des sichtbaren Inhalts manuell prüfen."
    if rule_id != "thin_content":
        return None
    if page_type == "article":
        return "Beantwortet der Artikel die Nutzerfrage ausreichend? Eine feste Wortzahl belegt keine Qualität."
    if page_type == "product":
        return "Sind die für die Produktentscheidung nötigen Angaben vorhanden? Eine feste Wortzahl ist kein Qualitätsnachweis."
    if page_type == "listing":
        return "Können Nutzer die passenden Angebote oder Inhalte finden? Ein langer Fließtext ist nicht immer erforderlich."
    if page_type == "utility":
        return "Erfüllt die Funktionsseite ihren Zweck? Für manche Funktionen ist wenig Text angemessen."
    if page_type in {"home", "service", "location", "landing"}:
        return "Sind die für Zweck und nächste Handlung nötigen Informationen vorhanden? Die Wortzahl allein entscheidet nicht."
    return "Seitentyp unklar: Relevanz der Wortzahl für den Zweck dieser Seite manuell prüfen."


def _schema_types(data: dict) -> set[str]:
    """Collect only top-level/graph types, not nested offers or related products."""
    types: set[str] = set()
    for node in data.get("jsonld") or []:
        if not isinstance(node, dict):
            continue
        raw = node.get("@type")
        values = raw if isinstance(raw, list) else [raw]
        for value in values:
            if isinstance(value, str):
                types.add(re.sub(r"^https?://schema\.org/", "", value))
    return types


def suggest_page_type(page: dict) -> dict:
    """Return a suggestion with evidence; conflicting signals stay unknown.

    Schema markup and URL conventions are declarations, not proof of page intent.
    A LocalBusiness node can be shared across the site, so is not a location signal.
    """
    evidence: list[dict] = []

    def result(kind: str, reason: str = "") -> dict:
        return {"type": kind, "label": PAGE_TYPE_LABELS[kind], "evidence": evidence,
                "reason": reason, "review_hint": _REVIEW.get(kind), "version": 1}

    if page.get("is_html") is not True or page.get("status_code") != 200:
        return result("unknown", "Keine erfolgreiche HTML-Seite.")
    if page.get("blocked_by_robots") or page.get("error"):
        return result("unknown", "Keine belastbare HTML-Beobachtung.")
    try:
        url = urlsplit(page.get("url") or "")
    except ValueError:
        return result("unknown", "URL nicht auswertbar.")
    if url.scheme not in ("http", "https") or not url.netloc:
        return result("unknown", "URL nicht auswertbar.")
    segments = [s.lower() for s in unquote(url.path).split("/") if s]
    if not segments and not url.query:
        evidence.append({"type": "home", "source": "url", "value": "/"})
        return result("home")
    if len(segments) == 1 and segments[0] in _UTILITY:
        evidence.append({"type": "utility", "source": "url", "value": segments[0]})
        return result("utility")
    data = page.get("data") or {}
    types = _schema_types(data)
    for kind, known in _SCHEMA_TYPES.items():
        for value in sorted(types & known):
            evidence.append({"type": kind, "source": "jsonld", "value": value})
    og = data.get("og") or {}
    for value, kind in (("article", "article"), ("product", "product")):
        if og.get("og:type") == value:
            evidence.append({"type": kind, "source": "og:type", "value": value})
    for kind, known in _PATH_TYPES.items():
        for segment in sorted(set(segments) & known):
            # A bare editorial or service directory may be an overview.
            if len(segments) == 1 and kind in ("article", "service"):
                continue
            evidence.append({"type": kind, "source": "url", "value": segment})
    candidates = {item["type"] for item in evidence}
    if len(candidates) == 1:
        return result(next(iter(candidates)))
    if candidates:
        return result("unknown", "Widersprüchliche Seitentyp-Signale; manuell prüfen.")
    return result("unknown", "Keine eindeutigen Seitentyp-Signale.")
