"""Provider-independent CRO evidence, safe comparisons and device preference."""
from app.services.cro_context import compare_findings, cta_goal, dynamic_findings, focus_matches, intent_finding, intent_profile


def test_manual_mapping_overrides_and_mixed_is_not_a_problem():
    assert intent_profile([{"intent": "commercial"}], "transactional")["intent"] == "transactional"
    profile = intent_profile([{"intent": "commercial"}, {"intent": "transactional"}])
    assert profile["intent"] == "mixed"
    assert intent_finding(profile, {"ctas": [{"label": "Download", "target": "/guide"}]})["status"] == "unknown"
    assert intent_profile([{"intent": "unknown"}, {"intent": "commercial"}])["intent"] == "unknown"
    assert intent_profile([{"intent": "commercial", "secondary": ["informational"]}])["intent"] == "mixed"


def test_cta_goal_matches_local_action_path():
    assert cta_goal({"label": "Passt das bei mir?", "target": "/kontakt/?from=page"}) == "transactional"
    assert cta_goal({"label": "Informationen", "target": "/guide"}) == "informational"
    assert cta_goal({"label": "Mehr", "target": "/compare"}) == "commercial"


def test_only_clear_intent_and_clear_incompatible_goals_warn():
    p = intent_profile([], "transactional")
    assert intent_finding(p, {"ctas": [{"label": "Download", "target": "/guide"}]})["status"] == "issue"
    assert intent_finding(p, {"ctas": [{"label": "Termin buchen", "target": "/booking"}]})["status"] == "ok"
    assert intent_finding(p, {"ctas": [{"label": "Mehr", "target": "/abc"}]})["status"] == "unknown"
    assert intent_finding(p, {"ctas": []})["status"] == "unknown"
    p = intent_profile([], "informational")
    assert intent_finding(p, {"ctas": [{"label": "Termin buchen", "target": "/booking"}]})["status"] == "unknown"


def test_dynamic_only_flags_measured_covered_ctas():
    cta = {"label": "Book", "in_first_view": True, "covered": True, "primary": True}
    findings = dynamic_findings({"delayed": {"ctas": [cta]}}, 45)
    assert [f["status"] for f in findings] == ["issue", "unknown"]
    assert findings[0]["evidence"]["covered_labels"] == ["Book"]
    assert dynamic_findings({"scrolled": {"ctas": [{**cta, "covered": False}]}}, 10)[1]["status"] == "ok"
    assert dynamic_findings({"scrolled": {"ctas": [{**cta, "in_first_view": False}]}}, 10)[1]["status"] == "unknown"


def test_compare_explicit_compatible_outcomes_only():
    def f(code, status, **evidence):
        return {"code": code, "status": status, "title": code, "evidence": evidence}
    prev = {"mobile": [f("a", "issue"), f("b", "ok"), f("absent", "issue"), f("unknown", "unknown"),
                       f("cta_overlay_delayed", "issue"), f("cta_intent_alignment", "issue", intent="commercial", source="manual")]}
    curr = {"mobile": [f("a", "ok"), f("b", "issue"), f("unknown", "ok"),
                       f("cta_overlay_delayed", "ok"), f("cta_intent_alignment", "ok", intent="transactional", source="manual")]}
    out = compare_findings(prev, curr, same_dynamic=False)
    assert (out["comparable"], out["resolved"], out["new"]) == (2, 1, 1)
    assert compare_findings(prev, curr, same_dynamic=True)["resolved"] == 2


def test_device_focus_neutral_never_assumes_visits():
    findings = {"mobile": [{"status": "issue"}], "desktop": [{"status": "ok"}]}
    assert focus_matches(findings, "mobile")
    assert not focus_matches(findings, "desktop")
    assert not focus_matches(findings, "neutral")
