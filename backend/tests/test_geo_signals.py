"""robots.txt AI signals (Cloudflare managed block, Content-Signal), AI meta tags and llms.txt structure."""
from __future__ import annotations

from app.audit.geo import ai_meta, ai_meta_problems, analyse_geo, llms_validate, page_findings, robots_ai_signals
from app.crawler.parser import parse_html
from app.crawler.robots import RobotsRules

CF_ROBOTS = """# As a condition of accessing this website, you agree to abide by the following content signals:
User-agent: *
Content-Signal: search=yes, ai-train=no
Allow: /

# BEGIN Cloudflare Managed content
User-agent: GPTBot
Disallow: /

User-agent: ClaudeBot
Disallow: /

User-agent: Bytespider
Disallow: /
# END Cloudflare Managed Content
"""


def test_content_signal_is_no_syntax_error_and_cloudflare_block_is_found():
    rules = RobotsRules(CF_ROBOTS, 200)
    assert rules.errors == []  # Content-Signal must not be reported as unknown directive
    assert rules.content_signals == [(["*"], {"search": "yes", "ai-train": "no"})]
    signals = robots_ai_signals(rules)
    assert signals["cloudflare_managed"] and signals["cloudflare_blocks"] == ["claudebot", "gptbot"]
    assert signals["restrictive"] == []  # ai-train=no is a legitimate choice


def test_restrictive_content_signal():
    rules = RobotsRules("User-agent: *\nContent-Signal: search=no, ai-input=no\nAllow: /\n", 200)
    restrictive = robots_ai_signals(rules)["restrictive"]
    assert len(restrictive) == 2 and restrictive[0].startswith("search=no")
    assert robots_ai_signals(RobotsRules("User-agent: *\nAllow: /\n", 200))["cloudflare_blocks"] is None


def test_ai_meta_tags_and_header():
    from app.audit.geo import _doc
    doc = _doc(b'<html><head><meta name="GPTBot" content="noindex, nofollow"><meta name="robots" content="index, noai"></head></html>')
    meta = ai_meta(doc, "PerplexityBot: noindex", "index, noai")
    assert meta["blocked_search"] == ["PerplexityBot"]  # GPTBot is a training crawler, not a search crawler
    assert meta["per_agent"]["GPTBot"] == "noindex, nofollow" and meta["noai"] and not meta["noimageai"]
    problems = ai_meta_problems(meta)
    assert any("PerplexityBot" in p for p in problems) and "noai gesetzt" in problems
    clean = ai_meta(_doc(b"<html><head><meta name='robots' content='index'></head></html>"), "", "index")
    assert ai_meta_problems(clean) == []


def test_llms_validate():
    full = "# Muster\n\n> Tischlerei in Musterstadt\n\n## Leistungen\n- [Küchen](https://muster.de/kuechen): Planung\n"
    assert llms_validate(full)["issues"] == []
    bad = llms_validate("Muster Tischlerei\nhttps://muster.de")
    assert len(bad["issues"]) == 4


def test_content_usage_is_recorded_as_raw_provider_specific_evidence():
    text = ("User-agent: *\nContent-Usage: /articles/ ai-use=n, train-ai=n\nAllow: /\n"
            "\nUser-agent: BraveSearchBot\nContent-Usage: ai-use=disallowextended\nAllow: /\n")
    rules = RobotsRules(text, 200)
    assert rules.errors == []
    signals = robots_ai_signals(rules)
    assert signals["content_usage"] == [
        {"agents": ["*"], "value": "/articles/ ai-use=n, train-ai=n", "truncated": False},
        {"agents": ["bravesearchbot"], "value": "ai-use=disallowextended", "truncated": False},
    ]
    html = b"<html><body><main><p>Hello world</p></main></body></html>"
    parsed = parse_html(html, "https://example.test/", "text/html")
    result = analyse_geo("https://example.test/", html, parsed, robots_text=text, robots_status=200)
    check = next(check for check in result["checks"] if check["id"] == "content_usage")
    assert check["status"] == "info" and check["weight"] == 0
    assert check["evidence"] == signals["content_usage"]
    assert RobotsRules("Content-Usage: ai-use=n", 200).errors


def test_brave_uses_its_own_robots_group_or_googlebot_fallback():
    from app.audit.geo import robots_report, site_findings
    from app.crawler.robots import RobotsRules

    url = "https://x.example/private"
    text = "User-agent: *\nAllow: /\n\nUser-agent: Googlebot\nDisallow: /private\n"
    reports = {row["agent"]: row for row in robots_report(text, 200, url)}
    assert reports["BraveSearchBot"]["allowed"] is False
    assert reports["Bingbot"]["allowed"] is True
    assert "BraveSearchBot" in site_findings(RobotsRules(text, 200), url, 404, "")["blocked_search"]
    text += "\nUser-agent: BraveSearchBot\nAllow: /private\n"
    reports = {row["agent"]: row for row in robots_report(text, 200, url)}
    assert reports["BraveSearchBot"]["allowed"] is True and reports["Googlebot"]["allowed"] is False


def test_geo_check_reports_signals_and_crawl_rule():
    html = b'<html><head><meta name="ClaudeBot" content="noindex"></head><body><main><h1>X</h1><p>Text</p></main></body></html>'
    parsed = parse_html(html, "https://x.example/", "text/html")
    r = analyse_geo("https://x.example/", html, parsed, robots_text=CF_ROBOTS, robots_status=200,
                    llms_status=200, llms_text="# X", llms_full_status=404)
    c = {x["id"]: x for x in r["checks"]}
    assert c["robots_signals"]["status"] == "warn" and "Cloudflare" in c["robots_signals"]["detail"]
    assert "unterschiedlich" in c["robots_signals"]["recommendation"] and c["robots_signals"]["weight"] == 4
    assert c["llms_txt"]["status"] == "info" and c["llms_txt"]["weight"] == 0
    assert "llms-full.txt nicht vorhanden" in c["llms_txt"]["detail"]
    missing = analyse_geo("https://x.example/", html, parsed, robots_text=CF_ROBOTS, robots_status=200,
                          llms_status=404, llms_full_status=404)
    assert missing["score"] == r["score"] and missing["score_version"] == r["score_version"] == 2
    unavailable = analyse_geo("https://x.example/", html, parsed, robots_text=CF_ROBOTS, robots_status=200,
                              llms_status=403, llms_full_status=503)
    detail = next(check["detail"] for check in unavailable["checks"] if check["id"] == "llms_txt")
    assert "nicht auswertbar (HTTP 403)" in detail and "nicht auswertbar (HTTP 503)" in detail
    assert c["ai_meta"]["status"] == "pass"  # ClaudeBot is a training crawler, not a search crawler
    ids = {f[0] for f in page_findings("https://x.example/", html, parsed)}
    assert "geo_ai_meta_restricted" not in ids


def test_crawl_reports_site_level_signal_rules():
    from app.audit.geo import site_findings
    facts = site_findings(RobotsRules(CF_ROBOTS, 200), "https://x.example/", 200, "# X")
    assert facts["cloudflare_blocks"] == ["claudebot", "gptbot"] and facts["llms_issues"]


def test_build_llms_txt_groups_sorts_and_skips():
    from app.api.geo_access import build_llms_txt
    pages = [
        {"url": "https://m.de/", "title": "Start", "meta_description": "Tischlerei", "pagerank": 9},
        {"url": "https://m.de/kontakt", "title": "Kontakt", "meta_description": "", "pagerank": 5},
        {"url": "https://m.de/ratgeber/keramik", "title": "Keramik [Pflege]", "meta_description": "Wie man Keramik reinigt", "pagerank": 3},
        {"url": "https://m.de/ratgeber/holz", "title": "Holz", "meta_description": None, "pagerank": 4},
        {"url": "https://m.de/tag/kueche", "title": "Tag", "meta_description": "", "pagerank": 8},
        {"url": "https://m.de/ratgeber/?page=2", "title": "Seite 2", "meta_description": "", "pagerank": 7},
        {"url": "https://m.de/impressum", "title": "Impressum", "meta_description": "", "pagerank": 1},
        {"url": "https://m.de/ohne-titel", "title": "", "meta_description": "", "pagerank": 6},
    ]
    r = build_llms_txt("Muster", "Tischlerei in Musterstadt", pages)
    text = r["text"]
    assert text.startswith("# Muster\n\n> Tischlerei in Musterstadt\n")
    assert r["sections"] == ["Wichtige Seiten", "Ratgeber", "Rechtliches"] and r["pages"] == 4
    assert text.index("[Holz]") < text.index("[Keramik (Pflege)]")  # better linked first, brackets escaped
    assert "Tag" not in text and "Seite 2" not in text and "ohne-titel" not in text
    from app.audit.geo import llms_validate
    assert llms_validate(text)["issues"] == []


def test_llms_txt_draft_endpoint(client, auth, crawled):
    site_id = crawled["site"]["id"]
    r = client.get(f"/api/sites/{site_id}/geo/llms-txt-draft", headers=auth)
    assert r.status_code == 200, r.text
    data = r.json()
    assert data["text"].startswith("# ") and data["pages"] > 0 and data["crawl_id"]
    dl = client.get(f"/api/sites/{site_id}/geo/llms-txt-draft", headers=auth, params={"download": True})
    assert dl.status_code == 200 and "llms.txt" in dl.headers.get("content-disposition", "")
    other = client.post("/api/auth/register", json={"email": "llms-other@example.com", "password": "correct horse battery"}).json()
    assert client.get(f"/api/sites/{site_id}/geo/llms-txt-draft",
                      headers={"Authorization": "Bearer " + other["access_token"]}).status_code == 404
