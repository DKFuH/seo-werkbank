"""Generate the audit rule reference from the catalogue. Run from repository root."""
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
from app.audit.rules import RULES, rule_dict  # noqa: E402

SOURCES = ("backend/app/audit/page_checks.py", "backend/app/audit/analysis.py", "backend/app/audit/geo.py", "backend/app/crawler/engine.py")
SPECIFIC = {
    "canonical_https_to_http": "Eine HTTPS-URL mit gültigem Canonical auf eine HTTP-URL wird gemeldet; ein Abruf des Ziels ist nicht nötig.",
    "tls_expiring": "Das Zertifikat der abgesicherten HTTPS-Verbindung zur Start-URL läuft in höchstens 30 Tagen ab. Nicht lesbare Zertifikate bleiben unbewertet.",
    "text_uncompressed": "Eine vollständige erfolgreiche HTML-Antwort ab 1.024 Bytes ohne Content-Encoding oder mit identity wird gemeldet. gzip und Brotli gelten beide als Kompression.",
    "placeholder_text": "Der sichtbare Haupttext enthält die Wortfolge Lorem ipsum, unabhängig von Groß- und Kleinschreibung.",
    "duplicate_paragraph": "Ein normalisierter Absatz mit mindestens 20 Wörtern kommt auf mindestens zwei indexierbaren Seiten vor; je Seite werden höchstens 100 Absätze mit höchstens 2.000 Zeichen erfasst.",
    "ambiguous_internal_anchor": "Ein normalisierter interner Ankertext mit mindestens drei Zeichen verweist auf mindestens zwei unterschiedliche Ziel-URLs.",
    "broken_js_resource": "Eingebundene JavaScript-Dateien werden begrenzt und unter Beachtung von robots.txt abgerufen. Ein bestätigter HTTP-Fehler löst den Befund aus; 401, 403, 405, 406, 429 und 999 bleiben unbewertet.",
    "broken_css_resource": "Eingebundene CSS-Dateien werden begrenzt und unter Beachtung von robots.txt abgerufen. Ein bestätigter HTTP-Fehler löst den Befund aus; 401, 403, 405, 406, 429 und 999 bleiben unbewertet.",
    "redirected_js_resource": "Eine geprüfte JavaScript-Datei erreicht nach mindestens einer Weiterleitung eine Antwort unter HTTP 400.",
    "redirected_css_resource": "Eine geprüfte CSS-Datei erreicht nach mindestens einer Weiterleitung eine Antwort unter HTTP 400.",
    "internal_https_to_http": "Eine gecrawlte HTTPS-Seite enthält einen internen Link auf eine HTTP-URL, auch wenn das Linkziel nicht gecrawlt wurde.",
    "redirect_https_to_http": "Eine gecrawlte HTTPS-URL leitet direkt auf eine HTTP-URL weiter.",
    "canonical_to_redirect": "Ein gecrawltes Canonical-Ziel antwortet mit 301, 302, 303, 307 oder 308 und hat ein Weiterleitungsziel.",
    "sitemap_multiple": "Eine gecrawlte URL steht in mehr als einer erfolgreich gelesenen Sitemap; wiederholte Einträge in derselben Datei zählen nur einmal.",
    "only_nofollow_inlinks": "Eine indexierbare URL hat mindestens einen internen Eingangslink und alle erfassten Eingangslinks sind nofollow. Nur der gecrawlte Linkgraph zählt.",
    "one_dofollow_inlink": "Eine indexierbare URL hat genau einen erfassten internen Eingangslink ohne nofollow. Nur der gecrawlte Linkgraph zählt.",
    "page_nofollow": "Das Robots-Meta-Tag oder der X-Robots-Tag enthält nofollow oder none; die Angabe kann absichtlich sein.",
    "hreflang_inconsistent_set": "Zwei abgerufene Sprachvarianten mit eigenen hreflang-Angaben nennen unterschiedliche Mengen aus Sprache und Ziel-URL.",
}
LIMITS = {
    "seo_heuristic": "Erfahrungswert: Der Befund belegt weder eine Suchmaschinenvorgabe noch eine Rankingwirkung; Kontext und Seitentyp prüfen.",
    "geo_experiment": "Experimentelle GEO-Heuristik: kein nachgewiesener Ranking- oder Zitierfaktor; die Einstellungen können beabsichtigt sein.",
    "technical_requirement": "Technischer Befund: Zweck und beabsichtigte Indexierung berücksichtigen; eine Meldung ist kein automatischer Richtlinienverstoß.",
    "google_recommendation": "Empfehlung mit Kontext: Der Befund belegt weder eine Indexierung noch eine konkrete Rankingwirkung.",
}

def render():
    lines = ["# Handbuch der Auditregeln", "", "Aus dem Regelkatalog erzeugt; Aktualisierung: `python scripts/generate_audit_rulebook.py`. Die Code-Fundstellen beschreiben die genaue Auswertung und Grenzwerte. Befunde gelten nur für erfasste Daten und können absichtlich gesetzt sein.", "", f"Der Katalog enthält {len(RULES)} Regeln. Neue Erfahrungswerte beeinflussen den Gesamtscore nach Schweregrad; Suchmaschinenprofile sind gesondert zugeordnet.", ""]
    for rule in sorted(RULES.values(), key=lambda r: (r.category, r.id)):
        data = rule_dict(rule.id)
        refs = []
        for path in SOURCES:
            text = (ROOT / path).read_text(encoding="utf-8")
            for n, line in enumerate(text.splitlines(), 1):
                if f'"{rule.id}"' in line or f"'{rule.id}'" in line:
                    if path.endswith("analysis.py") and n < 160:
                        continue
                    refs.append(f"[{Path(path).name}](../{path}#L{n})")
                    break
        method = SPECIFIC.get(rule.id, rule.description)
        profiles = ", ".join(data["profiles"]) or "keine"
        lines += [f"## {rule.title} (`{rule.id}`)", "", f"- **Prüfung und Auslöser:** {method}", f"- **Bereich:** {rule.category}; {'websiteweit' if rule.scope == 'site' else 'je URL'}; Schweregrad: {rule.severity}.", f"- **Einordnung:** {data['classification_label']}; Regelursprung: {data['rule_origin_label']}; Scoreprofile: {profiles}.", f"- **Grenzen:** {LIMITS[data['classification']]}", f"- **Vorgehen:** {rule.fix}", f"- **Implementierung:** {', '.join(refs) if refs else 'Im zusammengesetzten Crawl- oder Parser-Ergebnis; im Quellcode nach der Regel-ID suchen.'}", ""]
    return "\n".join(lines)

if __name__ == "__main__":
    (ROOT / "docs" / "AUDIT_REGELHANDBUCH.md").write_text(render(), encoding="utf-8")
