"""Transparent business weighting for measured search queries.

The weighting is an editorial *assumption*, not a revenue, lead or conversion
figure: it only reorders measured GSC/Bing rows so that queries with purchase,
comparison or local signals are reviewed first. Every factor is returned with
the matched signal, so a user can see why a query moved up.
"""
from __future__ import annotations

import re

from ..keywords.research import INTENT_SIGNALS

# Generic German signals (English ones are reused from keyword research).
TRANSACTIONAL_DE = (
    "kaufen", "kauf", "preis", "preise", "kosten", "kostet", "angebot", "angebote", "günstig",
    "bestellen", "beratung", "termin", "anfrage", "beauftragen", "festpreis", "finanzierung",
    "montage", "lieferung", "ausstellung", "anbieter", "hersteller", "fachbetrieb", "firma",
)
COMMERCIAL_DE = (
    "vergleich", "test", "testsieger", "erfahrungen", "erfahrung", "bewertung", "bewertungen",
    "beste", "besten", "empfehlung", "alternative", "alternativen",
)
LOCAL_DE = ("in der nähe", "nähe", "umgebung", "vor ort", "regional")

FACTORS = {"transactional": 2.0, "commercial": 1.5, "informational": 1.0, "brand": 1.0}
LOCAL_FACTOR = 1.5
PRIORITY_FACTOR = 1.5
MAX_WEIGHT = 4.0

PROFILE_KEYS = ("local_terms", "brand_terms", "priority_terms")
_FOLD = str.maketrans({"ä": "ae", "ö": "oe", "ü": "ue", "ß": "ss"})
_WORD = re.compile(r"[a-z0-9]+")


def normalize(text: str) -> str:
    """Lowercase, fold umlauts and keep only word characters: 'Küchenstudio' == 'kuechenstudio'."""
    return " ".join(_WORD.findall((text or "").casefold().translate(_FOLD)))


def _signal_set(*groups: tuple[str, ...]) -> tuple[str, ...]:
    return tuple(dict.fromkeys(normalize(s) for group in groups for s in group if normalize(s)))


_TRANSACTIONAL = _signal_set(TRANSACTIONAL_DE, INTENT_SIGNALS["transactional"])
_COMMERCIAL = _signal_set(COMMERCIAL_DE, INTENT_SIGNALS["commercial"])
_LOCAL = _signal_set(LOCAL_DE, INTENT_SIGNALS["local"])


def _exact(padded: str, signals: tuple[str, ...]) -> list[str]:
    return [s for s in signals if f" {s} " in padded]


def _profile_match(query: str, words: list[str], terms: list[str]) -> list[str]:
    """User terms match as phrase, or as word start for one-word terms of 4+ characters.

    Word starts cover German inflection and compounds ('küche' -> 'küchen',
    'küchenstudio'), never a match inside a word.
    """
    hits = []
    padded = f" {query} "
    for original in terms:
        term = normalize(original)
        if not term:
            continue
        if f" {term} " in padded or (" " not in term and len(term) >= 4 and any(w.startswith(term) for w in words)):
            hits.append(original)
    return hits


def clean_profile(profile: dict | None) -> dict[str, list[str]]:
    profile = profile if isinstance(profile, dict) else {}
    out = {}
    for key in PROFILE_KEYS:
        values = profile.get(key) or []
        seen, terms = set(), []
        for value in values if isinstance(values, list) else []:
            text = " ".join(str(value).split())[:60]
            if len(text) >= 2 and normalize(text) and normalize(text) not in seen:
                seen.add(normalize(text))
                terms.append(text)
        out[key] = terms[:30]
    return out


def assess(query: str, profile: dict | None = None) -> dict:
    """Classify one query and return its weight with every matched signal."""
    profile = clean_profile(profile)
    q = normalize(query)
    words = q.split()
    padded = f" {q} "
    brand = _profile_match(q, words, profile["brand_terms"])
    transactional = _exact(padded, _TRANSACTIONAL)
    commercial = _exact(padded, _COMMERCIAL)
    if brand:
        intent, signals = "brand", brand
    elif transactional:
        intent, signals = "transactional", transactional
    elif commercial:
        intent, signals = "commercial", commercial
    else:
        intent, signals = "informational", []
    local = _profile_match(q, words, profile["local_terms"]) + _exact(padded, _LOCAL)
    priority = _profile_match(q, words, profile["priority_terms"])
    weight = FACTORS[intent] * (LOCAL_FACTOR if local else 1.0) * (PRIORITY_FACTOR if priority else 1.0)
    return {"intent": intent, "intent_signals": signals, "local": bool(local), "local_signals": local,
            "priority": bool(priority), "priority_signals": priority,
            "weight": round(min(weight, MAX_WEIGHT), 2)}


METHOD = (f"Gewichtung (Annahme, kein Umsatzwert): Kaufabsicht ×{FACTORS['transactional']:g}, "
          f"Vergleich ×{FACTORS['commercial']:g}, Ortsbezug ×{LOCAL_FACTOR:g}, eigene Geschäftsbegriffe "
          f"×{PRIORITY_FACTOR:g}, höchstens ×{MAX_WEIGHT:g}. Erkennung über Signalwörter, nicht semantisch.")
