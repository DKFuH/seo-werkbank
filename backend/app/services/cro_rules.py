"""Rules of thumb that turn browser measurements into CRO findings. They never predict conversions."""
from __future__ import annotations

import re
from typing import Any, Literal

CTA_TERMS = ("contact", "anfrage", "anfragen", "termin", "book", "buy", "kaufen", "beratung", "angebot",
             "subscribe", "get started", "jetzt", "anmelden", "bestellen",
             # Whole-word matching misses German compounds ("Beratungstermin vereinbaren"), so their verbs count.
             "vereinbaren", "buchen", "anfordern", "reservieren", "kontaktieren", "anrufen",
             # Phrases, because a plain "Kontakt" or "Warenkorb" is usually a menu link.
             "kontakt aufnehmen", "in den warenkorb", "zur kasse", "kostenlos testen", "registrieren", "herunterladen",
             "add to cart", "sign up", "request a quote", "get a quote", "order now", "schedule a call", "download")
MAX_CTA_TARGETS = 3
MAX_REQUIRED_FIELDS = 6

_CTA = re.compile(r"\b(?:" + "|".join(re.escape(term) for term in CTA_TERMS) + r")\b", re.I)


def is_cta(label: str) -> bool:
    return bool(_CTA.search(label))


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
        "Gesucht wird nach Links und Buttons mit typischen Handlungswörtern.", count=len(ctas or []))
    if ctas or not known:  # without any call to action its position is no passed check
        add("cta_not_in_first_view", not first if known else None,
            "Handlungsaufruf erst nach dem Scrollen sichtbar", "Handlungsaufruf im ersten Bildschirm",
            "Besucher sollten den nächsten Schritt ohne Scrollen sehen.", labels=[c["label"] for c in (ctas or [])[:5]])
        add("cta_covered", bool(first) and all(c["covered"] for c in first) if known else None,
            "Handlungsaufruf wird verdeckt", "Handlungsaufruf nicht verdeckt",
            "Ein Cookie-Banner oder anderes Element liegt beim ersten Aufruf darüber.",
            labels=[c["label"] for c in first if c["covered"]][:5])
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
