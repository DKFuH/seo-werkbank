"""Business weighting: transparent signals, project terms and editorial ordering."""
from __future__ import annotations

from app.services.business_value import assess, clean_profile
from app.services.content_gap import analyze
from app.services.content_refresh import build_refresh_pages

PROFILE = {"local_terms": ["Sohren", "Hunsrück"], "brand_terms": ["Klas Küchen"],
           "priority_terms": ["Küchenstudio"]}


def test_german_signals_without_profile():
    assert assess("küche kaufen")["intent"] == "transactional"
    assert assess("Kosten Kücheninsel")["intent_signals"] == ["kosten"]
    assert assess("einbauküche vergleich")["intent"] == "commercial"
    assert assess("küchenideen")["intent"] == "informational"
    assert assess("küchenideen")["weight"] == 1.0
    assert assess("küchenstudio in der nähe")["local"] is True


def test_profile_terms_match_words_and_compounds_not_inside_words():
    x = assess("küchenstudio sohren", PROFILE)
    assert x["local"] and x["local_signals"] == ["Sohren"]
    assert x["priority"] and x["priority_signals"] == ["Küchenstudio"]
    assert x["weight"] == 2.25
    # Umlaut folding and word starts: 'kuechenstudios' matches, 'hunsrueck' matches 'Hunsrück'.
    assert assess("kuechenstudios hunsrueck", PROFILE)["weight"] == 2.25
    # A place inside another word is no match.
    assert assess("asohrenweg", PROFILE)["local"] is False
    assert assess("klas küchen sohren", PROFILE)["intent"] == "brand"


def test_weight_is_capped():
    x = assess("küchenstudio sohren preise kaufen", PROFILE)
    assert x["weight"] == 4.0


def test_clean_profile_dedupes_and_bounds():
    p = clean_profile({"local_terms": ["Sohren", "sohren", " ", "x", "A" * 90], "brand_terms": "nope"})
    assert p["local_terms"] == ["Sohren", "A" * 60]
    assert p["brand_terms"] == [] and p["priority_terms"] == []
    assert clean_profile(None) == {"local_terms": [], "brand_terms": [], "priority_terms": []}


def _row(page: str, query: str, impressions: int, position: float = 8) -> dict:
    return {"page": page, "query": query, "clicks": 1, "impressions": impressions, "position": position}


def test_refresh_business_sort_puts_local_purchase_queries_first():
    rows = [_row("https://example.de/ideen/", "küchenideen", 900),
            _row("https://example.de/studio/", "küchenstudio sohren", 500)]
    by_potential = build_refresh_pages(rows)
    assert by_potential["pages"][0]["url"].endswith("/ideen/")
    by_business = build_refresh_pages(rows, profile=PROFILE, sort="business")
    assert by_business["sort"] == "business"
    # Weighting reorders, it does not outvote much larger measured demand: 2.25 x 300 < 900.
    small = build_refresh_pages([rows[0], _row("https://example.de/studio/", "küchenstudio sohren", 300)],
                                profile=PROFILE, sort="business")
    assert small["pages"][0]["url"].endswith("/ideen/")
    first = by_business["pages"][0]
    assert first["url"].endswith("/studio/")
    q = first["queries"][0]
    assert q["business"]["local"] and q["weighted_extra_clicks"] > q["estimated_extra_clicks"]
    # Measured numbers are untouched by the weighting.
    assert q["impressions"] == 500
    assert "Annahme" in by_business["method"]


def _page(url: str, title: str) -> dict:
    return {"url": url, "title": title, "h1": title, "headings": [], "text": title}


def test_gap_business_sort_and_position_range():
    pages = [_page("https://example.de/ideen/", "Ideen"), _page("https://example.de/studio/", "Studio")]
    pairs = [_row(pages[0]["url"], "küchenideen modern", 900, 7),
             _row(pages[1]["url"], "küchenstudio sohren", 500, 6),
             _row(pages[0]["url"], "küche planen", 400, 65)]
    plain = analyze(pairs, pages)
    assert plain["sort"] == "impressions"
    assert plain["clusters"][0]["query"] == "küchenideen modern"
    weighted = analyze(pairs, pages, profile=PROFILE, sort="business")
    top = weighted["clusters"][0]
    assert top["query"] == "küchenstudio sohren"
    assert top["local"] and top["priority"] and top["business_score"] == 1125
    assert top["impressions"] == 500
    ranged = analyze(pairs, pages, min_position=4, max_position=30)
    assert {c["query"] for c in ranged["clusters"]} == {"küchenideen modern", "küchenstudio sohren"}
