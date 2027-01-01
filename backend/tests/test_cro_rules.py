"""CRO findings derived from browser measurements."""
from __future__ import annotations

import pytest

from app.services.cro_rules import action_cta, evaluate, is_cta


def _cta(label="Termin buchen", target="/termin", first=True, covered=False):
    return {"label": label, "target": target, "in_first_view": first, "covered": covered,
            "touch_target": True, "width": 100, "height": 44}


def _m(**changes):
    return {"ctas": [_cta()], "forms": [{"required_visible": 3, "unlabeled": 0}],
            "phone": {"visible_numbers": 1, "tel_links": 1},
            "trust": {"reviews": True, "contact_person": False, "references": False},
            "first_view_text": "Text", **changes}


def _status(m, viewport="mobile"):
    return {f["code"]: f["status"] for f in evaluate(m, viewport)}


def test_healthy_page_has_no_issues():
    assert set(_status(_m()).values()) == {"ok"}


@pytest.mark.parametrize(("code", "changes"), [
    ("cta_missing", {"ctas": []}),
    ("cta_not_in_first_view", {"ctas": [_cta(first=False)]}),
    ("cta_covered", {"ctas": [_cta(covered=True)]}),
    ("cta_competing", {"ctas": [_cta(target=f"/{i}") for i in range(4)]}),
    ("form_too_long", {"forms": [{"required_visible": 7, "unlabeled": 0}]}),
    ("form_unlabeled", {"forms": [{"required_visible": 1, "unlabeled": 1}]}),
    ("phone_not_clickable", {"phone": {"visible_numbers": 1, "tel_links": 0}}),
    ("trust_not_detected", {"trust": {"reviews": False, "contact_person": False, "references": False}}),
])
def test_each_problem_is_the_only_issue(code, changes):
    assert [c for c, s in _status(_m(**changes)).items() if s == "issue"] == [code]


def test_limits_are_inclusive():
    status = _status(_m(ctas=[_cta(target=f"/{i}") for i in range(3)],
                        forms=[{"required_visible": 6, "unlabeled": 0}]))
    assert status["cta_competing"] == status["form_too_long"] == "ok"


def test_repeated_target_counts_once():
    assert _status(_m(ctas=[_cta() for _ in range(6)]))["cta_competing"] == "ok"


def test_covered_cta_is_not_reported_missing():
    status = _status(_m(ctas=[_cta(covered=True)]))
    assert (status["cta_covered"], status["cta_missing"], status["cta_not_in_first_view"]) == ("issue", "ok", "ok")


def test_one_uncovered_cta_is_enough():
    assert _status(_m(ctas=[_cta(covered=True), _cta(target="/b")]))["cta_covered"] == "ok"


def test_phone_rule_is_mobile_only():
    assert "phone_not_clickable" not in _status(_m(), "desktop")


def test_missing_measurement_is_unknown():
    assert set(_status({"ctas": None}).values()) == {"unknown"}


def test_findings_are_labelled_heuristics():
    assert all(f["basis"] == "heuristic" and f["title"] and f["detail"] for f in evaluate(_m(), "mobile"))


def test_cta_terms_match_whole_words():
    assert is_cta("Jetzt Termin buchen") and is_cta("ANGEBOT anfordern") and is_cta("Get started")
    assert not is_cta("Facebook") and not is_cta("Impressum") and not is_cta("")


@pytest.mark.parametrize("label", [
    "Kontakt aufnehmen", "In den Warenkorb", "Kostenlos testen", "Registrieren", "Add to cart", "Sign up",
    "Request a quote", "Order now", "Schedule a call"])
def test_common_cta_labels_are_recognised(label):
    assert is_cta(label)


def test_plain_menu_links_are_no_cta():
    assert not is_cta("Kontakt") and not is_cta("Warenkorb")


def test_page_without_cta_gets_no_verdict_on_its_position():
    status = _status(_m(ctas=[]))
    assert status["cta_missing"] == "issue"
    assert "cta_not_in_first_view" not in status and "cta_covered" not in status


@pytest.mark.parametrize(("action", "expected"), [
    ({"label": "Passt das bei mir?", "target": "/kontakt/?service=x"}, "action_target"),
    ({"label": "Projekt starten", "target": "/projekt/"}, "label"),
    ({"label": "Mehr erfahren", "target": "/about", "primary": True}, "primary_marker"),
    ({"label": "Kontakt", "target": "/kontakt", "navigation": True}, None),
    ({"label": "Jetzt zustimmen", "target": "/consent", "primary": True}, None),
    ({"label": "Jetzt buchen", "consent": True}, None),
    ({"label": "Details", "target": "/blog/kontakt-tipps"}, None),
    ({"label": "Details", "target": "http://[invalid"}, None),
    ({"label": "Details", "target": "javascript:alert(1)"}, None),
])
def test_action_context(action, expected):
    assert action_cta(action) == expected


def test_primary_cta_covered_despite_secondary_action():
    first = {**_cta(covered=True), "primary": True}
    status = _status(_m(ctas=[first, _cta(target="/second")]))
    assert status["cta_covered"] == "ok"
    assert status["cta_primary_covered"] == "issue"


@pytest.mark.parametrize(("width", "height", "expected"), [
    (23, 50, "issue"), (100, 19, "issue"), (24, 24, "ok"), (44, 44, "ok"),
])
def test_mobile_touch_target_threshold(width, height, expected):
    cta = {**_cta(), "width": width, "height": height}
    findings = evaluate(_m(ctas=[cta]), "mobile")
    found = next(f for f in findings if f["code"] == "cta_touch_target_small")
    assert found["status"] == expected
    assert found["evidence"]["threshold_px"] == 24
    assert ("cta_touch_target_comfort" in {f["code"] for f in findings}) == (24 <= min(width, height) < 44)
    assert "cta_touch_target_small" not in _status(_m(ctas=[cta]), "desktop")


@pytest.mark.parametrize("changes", [
    {"touch_target": False}, {"width": None}, {"width": float("nan")},
    {"covered": True}, {"in_first_view": False},
])
def test_mobile_touch_measurement_not_assumed(changes):
    assert _status(_m(ctas=[{**_cta(), **changes}]))["cta_touch_target_small"] == "unknown"
