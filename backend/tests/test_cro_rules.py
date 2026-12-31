"""CRO findings derived from browser measurements."""
from __future__ import annotations

import pytest

from app.services.cro_rules import evaluate, is_cta


def _cta(label="Termin buchen", target="/termin", first=True, covered=False):
    return {"label": label, "target": target, "in_first_view": first, "covered": covered}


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
