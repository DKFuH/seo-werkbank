"""Rules of thumb that turn browser measurements into CRO findings. They never predict conversions."""
from __future__ import annotations

import math
import re
from typing import Any, Literal
from urllib.parse import urlsplit

CTA_TERMS = ("contact", "anfrage", "anfragen", "termin", "book", "buy", "kaufen", "beratung", "angebot",
             "subscribe", "get started", "jetzt", "anmelden", "bestellen",
             # Whole-word matching misses German compounds ("Beratungstermin vereinbaren"), so their verbs count.
             "vereinbaren", "buchen", "anfordern", "reservieren", "kontaktieren", "anrufen",
             # Phrases, because a plain "Kontakt" or "Warenkorb" is usually a menu link.
             "kontakt aufnehmen", "in den warenkorb", "zur kasse", "kostenlos testen", "registrieren", "herunterladen",
             "add to cart", "sign up", "request a quote", "get a quote", "order now", "schedule a call", "download",
             "starten", "prüfen", "anfrage senden", "kostenlos ausprobieren", "ausprobieren",
             "start now", "check availability", "try for free", "apply now", "request demo")
MAX_CTA_TARGETS = 3
MAX_REQUIRED_FIELDS = 6
MIN_TOUCH_PX = 24
COMFORT_TOUCH_PX = 44

# Exact route segments only, not a match anywhere in a long blog/article slug.
# No dependence on tracking IDs, vendors, or a particular industry.
_ACTION_ROUTES = frozenset({
    "kontakt", "contact", "anfrage", "inquiry", "request", "termin", "appointment",
    "booking", "book", "checkout", "kasse", "reservieren", "reservation", "reserve",
    "registrieren", "register", "signup", "sign-up", "apply", "anmelden", "demo",
})
_GENERIC_NAV = frozenset({"kontakt", "contact", "termin", "appointment", "anfrage", "inquiry",
                           "anmelden", "register", "angebot", "angebote", "offers", "book", "booking"})
_NON_CTA_LABEL = re.compile(
    r"^(?:alle akzeptieren|jetzt zustimmen|zustimmen|ablehnen|alle ablehnen|nur notwendige(?: cookies)?|"
    r"accept all(?: cookies)?|reject all(?: cookies)?|cookie settings|cookie-einstellungen|"
    r"datenschutzeinstellungen|schließen|close|menü|menu|suchen|search)$", re.I
)

_CTA = re.compile(r"\b(?:" + "|".join(re.escape(term) for term in CTA_TERMS) + r")\b", re.I)


def is_cta(label: str) -> bool:
    return bool(_CTA.search(label))


def action_cta(action: dict[str, Any]) -> str | None:
    """Return a bounded evidence category, not an asserted conversion goal."""
    label = str(action.get("label") or "").strip()[:120]
    if not label or action.get("consent") is True or _NON_CTA_LABEL.fullmatch(label):
        return None
    primary = action.get("primary") is True
    if primary:
        return "primary_marker"
    if action.get("navigation") is True and label.casefold() in _GENERIC_NAV:
        return None
    if is_cta(label):
        return "label"
    if action.get("navigation") is True:
        return None
    try:
        target = urlsplit(str(action.get("target") or "")[:500])
    except ValueError:
        return None
    if target.scheme in ("tel", "mailto"):
        return "contact_target"
    if target.scheme not in ("", "http", "https"):
        return None
    segments = [part.casefold() for part in target.path.strip("/").split("/") if part]
    if segments and segments[-1] in _ACTION_ROUTES:
        return "action_target"
    return None


def _touch_dimension(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    try:
        value = float(value)
    except OverflowError:
        return None
    return round(value, 1) if math.isfinite(value) and 0 < value <= 100000 else None


def evaluate(m: dict[str, Any], viewport: Literal["mobile", "desktop"]) -> list[dict[str, Any]]:
    findings: list[dict[str, Any]] = []

    def add(code: str, problem: bool | None, issue_title: str, ok_title: str, detail: str, **evidence: Any) -> None:
        status = "unknown" if problem is None else "issue" if problem else "ok"
        findings.append({"code": code, "status": status, "title": issue_title if problem else ok_title,
                         "detail": detail, "evidence": {} if problem is None else evidence, "basis": "heuristic"})

    ctas = m.get("ctas")
    known = ctas is not None
    first = [c for c in ctas or [] if c["in_first_view"]]
    targets = sorted({c["target"] for c in first})
    add("cta_missing", not ctas if known else None, "Kein Handlungsaufruf erkannt", "Handlungsaufruf erkannt",
        "Erkennung über Handlungswörter, typische Aktionsziele und explizite Primär-Markierungen; kein Nachweis des tatsächlichen Conversion-Ziels.",
        count=len(ctas or []))
    if ctas or not known:  # without any call to action its position is no passed check
        add("cta_not_in_first_view", not first if known else None,
            "Handlungsaufruf erst nach dem Scrollen sichtbar", "Handlungsaufruf im ersten Bildschirm",
            "Besucher sollten den nächsten Schritt ohne Scrollen sehen.", labels=[c["label"] for c in (ctas or [])[:5]])
        add("cta_covered", bool(first) and all(c["covered"] for c in first) if known else None,
            "Handlungsaufruf wird verdeckt", "Handlungsaufruf nicht verdeckt",
            "Ein Cookie-Banner oder anderes Element liegt beim ersten Aufruf darüber.",
            labels=[c["label"] for c in first if c["covered"]][:5])
    primary = [c for c in first if c.get("primary") is True]
    if primary and any(not c["covered"] for c in first):
        add("cta_primary_covered", all(c["covered"] for c in primary),
            "Markierter Haupt-CTA wird verdeckt", "Markierter Haupt-CTA nicht verdeckt",
            "Andere Handlungsaufrufe sind sichtbar, aber mindestens ein explizit markiertes Hauptziel muss erreichbar bleiben.",
            labels=[c["label"] for c in primary if c["covered"]][:5])
    if viewport == "mobile" and ctas:
        measured = []
        for c in first:
            # Inline-Textlinks, verdeckte und nicht im ersten Bildschirm liegende CTAs
            # sind keine belastbaren Kandidaten für diese einfache Größenheuristik.
            if c["covered"] or c.get("touch_target") is not True:
                continue
            width, height = _touch_dimension(c.get("width")), _touch_dimension(c.get("height"))
            if width is not None and height is not None:
                measured.append({"label": c["label"], "width": width, "height": height})
        small = [c for c in measured if min(c["width"], c["height"]) < MIN_TOUCH_PX]
        compact = [c for c in measured if MIN_TOUCH_PX <= min(c["width"], c["height"]) < COMFORT_TOUCH_PX]
        def examples(items):
            return ", ".join(f'{c["label"]} ({c["width"]:g} × {c["height"]:g} CSS-Pixel)' for c in items[:3])
        detail = "Größenheuristik für sichtbare buttonartige Aktionen; Abstände, Ausnahmen und tatsächliche Trefferflächen werden nicht zertifiziert."
        add("cta_touch_target_small", bool(small) if measured else None,
            "Kleine mobile CTA-Touchfläche", "Gemessene CTA-Touchflächen mindestens 24 Pixel",
            detail + (f" Unter 24 × 24: {examples(small)}." if small else ""),
            threshold_px=MIN_TOUCH_PX, measured_count=len(measured), targets=small[:10])
        if compact:
            add("cta_touch_target_comfort", True,
                "Mobile CTA-Touchfläche unter Komfortempfehlung", "Mobile CTA-Touchfläche komfortabel",
                "44 × 44 CSS-Pixel sind eine Komfortempfehlung, kein Konformitätsurteil. " + examples(compact) + ".",
                threshold_px=COMFORT_TOUCH_PX, measured_count=len(measured), targets=compact[:10])
    add("cta_competing", len(targets) > MAX_CTA_TARGETS if known else None,
        "Viele konkurrierende Handlungsaufrufe", "Überschaubare Zahl an Handlungsaufrufen",
        f"Faustregel: höchstens {MAX_CTA_TARGETS} verschiedene Ziele im ersten Bildschirm.", targets=targets[:10])

    forms = m.get("forms")
    known = forms is not None
    required = max((f["required_visible"] for f in forms or []), default=0)
    unlabeled = sum(f["unlabeled"] for f in forms or [])
    add("form_too_long", required > MAX_REQUIRED_FIELDS if known else None, "Formular mit vielen Pflichtfeldern",
        "Zahl der Pflichtfelder unauffällig",
        f"Faustregel: höchstens {MAX_REQUIRED_FIELDS} sichtbare Pflichtfelder.", required_fields=required)
    add("form_unlabeled", unlabeled > 0 if known else None, "Formularfelder ohne Beschriftung",
        "Formularfelder beschriftet", "Jedes Feld braucht ein Label oder einen zugänglichen Namen.", fields=unlabeled)

    if viewport == "mobile":
        phone = m.get("phone")
        add("phone_not_clickable",
            phone["visible_numbers"] > 0 and phone["tel_links"] == 0 if phone is not None else None,
            "Telefonnummer nicht anklickbar", "Telefonnummer unauffällig",
            "Auf dem Handy sollte eine sichtbare Nummer direkt einen Anruf starten.", **(phone or {}))

    trust = m.get("trust")
    add("trust_not_detected", not any(trust.values()) if trust is not None else None,
        "Keine Vertrauenshinweise erkannt", "Vertrauenshinweise erkannt",
        "Gesucht wird nach Hinweisen auf Bewertungen, Ansprechpartner und Referenzen. Ihre Echtheit wird nicht geprüft.",
        **(trust or {}))
    return findings
