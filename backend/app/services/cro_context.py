"""Provider-free CRO intent, state and comparison helpers; deliberately conservative."""
from __future__ import annotations

import re
from urllib.parse import urlsplit

RULE_REVISION = "cro-v3"
INTENTS = ("informational", "commercial", "transactional", "navigational", "unknown")
FOCUSES = ("neutral", "mobile", "desktop")
_GOALS = {
    "transactional": re.compile(r"\b(kaufen|bestellen|buchen|anfragen|reservieren|anmelden|registrieren|buy|order|book|reserve|checkout|register|sign up|contact|kontakt)\b", re.I),
    "commercial": re.compile(r"\b(vergleichen|vergleich|preise|kosten|angebot|angebote|demo|beratung|compare|pricing|quote|request a quote|consultation)\b", re.I),
    "informational": re.compile(r"\b(ratgeber|anleitung|herunterladen|download|guide|tutorial|learn more|mehr erfahren|informationen)\b", re.I),
}
_ROUTE_GOALS = {
    "transactional": {"kontakt", "contact", "anfrage", "inquiry", "request", "termin", "appointment", "book", "booking", "checkout", "kasse", "reservation", "reserve", "register", "signup", "sign-up", "apply", "anmelden"},
    "commercial": {"angebote", "angebote-vergleichen", "offers", "pricing", "vergleich", "compare", "demo", "beratung", "consultation", "quote"},
    "informational": {"ratgeber", "guide", "guides", "resources", "download", "downloads", "tutorial", "tutorials"},
}


def intent_profile(results: list[dict], manual: str | None = None) -> dict:
    if manual in INTENTS:
        return {"intent": manual, "source": "manual", "keywords": 0}
    candidates = set()
    unresolved = False
    for result in results:
        primary = result.get("intent")
        if primary not in INTENTS[:-1]:
            unresolved = True
        else:
            candidates.add(primary)
        candidates.update(i for i in (result.get("secondary") or []) if i in INTENTS[:-1])
    intent = "mixed" if len(candidates) > 1 else next(iter(candidates)) if len(candidates) == 1 and not unresolved else "unknown"
    return {"intent": intent, "source": "mapped_keywords" if results else "none", "keywords": len(results)}


def cta_goal(cta: dict) -> str:
    label = str(cta.get("label") or "")[:120]
    try:
        target = urlsplit(str(cta.get("target") or "")[:500])
        if target.scheme in ("tel", "mailto"):
            return "transactional"
        segments = [part.casefold() for part in target.path.strip("/").split("/") if part]
        # Conversion endpoints are stronger than an ambiguous button label.
        for goal, paths in _ROUTE_GOALS.items():
            if segments and segments[-1] in paths:
                return goal
    except ValueError:
        pass
    matches = [goal for goal, pattern in _GOALS.items() if pattern.search(label)]
    return matches[0] if len(matches) == 1 else "unknown"


def intent_finding(profile: dict, measurements: dict) -> dict:
    intent = profile.get("intent", "unknown")
    first = measurements.get("ctas")
    goals = [cta_goal(c) for c in first or []]
    accepted = {"commercial": {"commercial", "transactional"}, "transactional": {"transactional"},
                "informational": {"informational"}}.get(intent)
    status = "unknown"
    if accepted and goals:
        if accepted.intersection(goals):
            status = "ok"
        # Purely informational destinations on a clear decision/purchase page are a
        # review hint. Never flag mixed/unknown intent, ambiguous CTAs or lack of a
        # particular CTA on an informational article.
        elif intent in ("commercial", "transactional") and set(goals) == {"informational"}:
            status = "issue"
    names = {"informational": "informational", "commercial": "commercial", "transactional": "transactional",
             "navigational": "navigational", "mixed": "gemischt", "unknown": "unbekannt"}
    source = {"manual": "manuelle Seitenzuordnung", "mapped_keywords": "lokal zugeordnete Keywords", "none": "keine Zuordnung"}
    title = {"issue": "CTA-Ziel passt möglicherweise nicht zur Suchintention",
             "ok": "Passendes CTA-Ziel erkannt", "unknown": "Intent-CTA-Abgleich nicht eindeutig"}[status]
    return {"code": "cta_intent_alignment", "status": status, "title": title, "basis": "heuristic",
            "detail": f"Suchintention: {names.get(intent, 'unbekannt')} ({source.get(profile.get('source'), 'unbekannt')}); "
                      f"erkannte CTA-Ziele: {', '.join(sorted(set(goals))) or 'keine'}. Nur Hinweissignal, keine Conversion-Messung.",
            "evidence": {"intent": intent, "source": profile.get("source"), "goals": sorted(set(goals))}}


def dynamic_findings(states: dict, wait: int) -> list[dict]:
    results = []
    for state, label in (("delayed", f"nach {wait} s"), ("scrolled", "nach Scrollen auf 50 %")):
        m = states.get(state)
        visible = [c for c in (m or {}).get("ctas", []) if c.get("in_first_view")]
        covered = [c for c in visible if c.get("covered")]
        if not visible:
            status = "unknown"
        else:
            status = "issue" if len(covered) == len(visible) or any(c.get("primary") for c in covered) else "ok"
        results.append({"code": "cta_overlay_" + state, "status": status, "basis": "heuristic",
                        "title": f"CTA-Verdeckung {label}" if status == "issue" else f"CTA-Verdeckung {label} geprüft",
                        "detail": f"Stichprobe {label}; {len(covered)} von {len(visible)} erkannten CTAs verdeckt. "
                                  "Keine Klicks oder Consent-Erteilung. Ohne sichtbare CTAs ist die Probe nicht prüfbar.",
                        "evidence": {"state": state, "wait_seconds": wait, "visible": len(visible),
                                     "covered_labels": [c.get("label", "") for c in covered[:5]]}})
    return results


def compare_findings(previous: dict, current: dict, *, same_dynamic: bool) -> dict:
    """Compare explicit issue/ok outcomes only; absent findings never count as fixed."""
    changes, comparable = [], 0
    for view in ("mobile", "desktop"):
        old = {f.get("code"): f for f in previous.get(view, [])}
        for f in current.get(view, []):
            code = f.get("code")
            before = old.get(code)
            if not before or before.get("status") not in ("ok", "issue") or f.get("status") not in ("ok", "issue"):
                continue
            if code in ("cta_overlay_delayed", "cta_overlay_scrolled") and not same_dynamic:
                continue
            if code == "cta_intent_alignment" and any(before.get("evidence", {}).get(k) != f.get("evidence", {}).get(k) for k in ("intent", "source")):
                continue
            comparable += 1
            if before["status"] != f["status"]:
                changes.append({"viewport": view, "code": code, "title": before.get("title") if f["status"] == "ok" else f.get("title"),
                                "change": "resolved" if f["status"] == "ok" else "new"})
    return {"comparable": comparable, "resolved": sum(c["change"] == "resolved" for c in changes),
            "new": sum(c["change"] == "new" for c in changes), "changes": changes}


def focus_matches(findings: dict, focus: str) -> bool:
    return focus in ("mobile", "desktop") and any(f.get("status") == "issue" for f in findings.get(focus, []))
