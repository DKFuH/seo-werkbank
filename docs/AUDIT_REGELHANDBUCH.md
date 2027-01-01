# Handbuch der Auditregeln

Aus dem Regelkatalog erzeugt; Aktualisierung: `python scripts/generate_audit_rulebook.py`. Die Code-Fundstellen beschreiben die genaue Auswertung und Grenzwerte. Befunde gelten nur für erfasste Daten und können absichtlich gesetzt sein.

Der Katalog enthält 140 Regeln. Neue Erfahrungswerte beeinflussen den Gesamtscore nach Schweregrad; Suchmaschinenprofile sind gesondert zugeordnet.

## Seite tief in der Struktur (mehr als 4 Klicks) (`deep_page`)

- **Prüfung und Auslöser:** Die Seite braucht von der Startseite aus mehr als vier Klicks.
- **Bereich:** architecture; je URL; Schweregrad: low.
- **Einordnung:** SEO-Erfahrungswert (keine Google-Vorgabe); Regelursprung: OpenSEOSuite (übernommen und ggf. angepasst); Scoreprofile: keine.
- **Grenzen:** Erfahrungswert: Der Befund belegt weder eine Suchmaschinenvorgabe noch eine Rankingwirkung; Kontext und Seitentyp prüfen.
- **Vorgehen:** Von übergeordneten Seiten, Hub-Seiten oder einer HTML-Sitemap aus verlinken.
- **Implementierung:** [analysis.py](../backend/app/audit/analysis.py#L338)

## Verwaiste Seite (`orphan_page`)

- **Prüfung und Auslöser:** Keine gecrawlte Seite verlinkt diese URL; die Fundquelle kann beispielsweise eine Sitemap sein.
- **Bereich:** architecture; je URL; Schweregrad: medium.
- **Einordnung:** SEO-Erfahrungswert (keine Google-Vorgabe); Regelursprung: OpenSEOSuite (übernommen und ggf. angepasst); Scoreprofile: keine.
- **Grenzen:** Erfahrungswert: Der Befund belegt weder eine Suchmaschinenvorgabe noch eine Rankingwirkung; Kontext und Seitentyp prüfen.
- **Vorgehen:** Von passenden Seiten aus verlinken oder aus der Sitemap nehmen, falls veraltet.
- **Implementierung:** [analysis.py](../backend/app/audit/analysis.py#L336)

## Indexierbare Seite mit nur einem internen Link (`single_inlink`)

- **Prüfung und Auslöser:** Nur eine interne Seite verlinkt hierher; die Seite erhält wenig interne Stärke.
- **Bereich:** architecture; je URL; Schweregrad: low.
- **Einordnung:** SEO-Erfahrungswert (keine Google-Vorgabe); Regelursprung: OpenSEOSuite (übernommen und ggf. angepasst); Scoreprofile: keine.
- **Grenzen:** Erfahrungswert: Der Befund belegt weder eine Suchmaschinenvorgabe noch eine Rankingwirkung; Kontext und Seitentyp prüfen.
- **Vorgehen:** Kontextuelle interne Links von verwandten Seiten ergänzen.
- **Implementierung:** [analysis.py](../backend/app/audit/analysis.py#L340)

## Seite nicht abrufbar (`fetch_error`)

- **Prüfung und Auslöser:** Zeitüberschreitung oder Verbindungsfehler: Die Seite konnte nicht analysiert werden.
- **Bereich:** availability; je URL; Schweregrad: critical.
- **Einordnung:** Technisches Problem (kontextabhängig); Regelursprung: OpenSEOSuite (übernommen und ggf. angepasst); Scoreprofile: google, bing.
- **Grenzen:** Technischer Befund: Zweck und beabsichtigte Indexierung berücksichtigen; eine Meldung ist kein automatischer Richtlinienverstoß.
- **Vorgehen:** Im Browser prüfen, ob die URL lädt; DNS/TLS-Konfiguration und Antwortzeiten prüfen.
- **Implementierung:** [engine.py](../backend/app/crawler/engine.py#L158)

## Defekte Seite (4xx) (`http_4xx`)

- **Prüfung und Auslöser:** Eine interne URL, die verlinkt oder in der Sitemap steht, liefert einen 4xx-Fehler.
- **Bereich:** availability; je URL; Schweregrad: critical.
- **Einordnung:** Technisches Problem (kontextabhängig); Regelursprung: OpenSEOSuite (übernommen und ggf. angepasst); Scoreprofile: google, bing.
- **Grenzen:** Technischer Befund: Zweck und beabsichtigte Indexierung berücksichtigen; eine Meldung ist kein automatischer Richtlinienverstoß.
- **Vorgehen:** Seite wiederherstellen, per 301 auf die passendste Seite weiterleiten oder alle Links darauf entfernen.
- **Implementierung:** [engine.py](../backend/app/crawler/engine.py#L210)

## Serverfehler (5xx) (`http_5xx`)

- **Prüfung und Auslöser:** Die URL antwortet mit einem 5xx-Status. Suchmaschinen können sie nicht indexieren, wiederholte Fehler bremsen das Crawling.
- **Bereich:** availability; je URL; Schweregrad: critical.
- **Einordnung:** Technisches Problem (kontextabhängig); Regelursprung: OpenSEOSuite (übernommen und ggf. angepasst); Scoreprofile: google, bing.
- **Grenzen:** Technischer Befund: Zweck und beabsichtigte Indexierung berücksichtigen; eine Meldung ist kein automatischer Richtlinienverstoß.
- **Vorgehen:** Serverlogs zur fehlgeschlagenen Anfrage prüfen, Anwendungs- oder Kapazitätsfehler beheben und neu crawlen.
- **Implementierung:** [engine.py](../backend/app/crawler/engine.py#L207)

## Doppelte Meta-Description (`description_duplicate`)

- **Prüfung und Auslöser:** Andere indexierbare Seiten haben genau dieselbe Meta-Description.
- **Bereich:** content; je URL; Schweregrad: low.
- **Einordnung:** Google-Empfehlung / Best Practice; Regelursprung: OpenSEOSuite (übernommen und ggf. angepasst); Scoreprofile: google, bing.
- **Grenzen:** Empfehlung mit Kontext: Der Befund belegt weder eine Indexierung noch eine konkrete Rankingwirkung.
- **Vorgehen:** Für jede Seite eine eigene Description schreiben.
- **Implementierung:** [analysis.py](../backend/app/audit/analysis.py#L359)

## Meta-Description fehlt (`description_missing`)

- **Prüfung und Auslöser:** Die Seite hat keine Meta-Description; Suchmaschinen bilden das Snippet selbst.
- **Bereich:** content; je URL; Schweregrad: medium.
- **Einordnung:** SEO-Erfahrungswert (keine Google-Vorgabe); Regelursprung: OpenSEOSuite (übernommen und ggf. angepasst); Scoreprofile: bing.
- **Grenzen:** Erfahrungswert: Der Befund belegt weder eine Suchmaschinenvorgabe noch eine Rankingwirkung; Kontext und Seitentyp prüfen.
- **Vorgehen:** Eindeutige Zusammenfassung mit etwa 70–160 Zeichen ergänzen.
- **Implementierung:** [page_checks.py](../backend/app/audit/page_checks.py#L160)

## Mehrere Meta-Descriptions (`description_multiple`)

- **Prüfung und Auslöser:** Es gibt mehr als ein Meta-Description-Tag.
- **Bereich:** content; je URL; Schweregrad: low.
- **Einordnung:** SEO-Erfahrungswert (keine Google-Vorgabe); Regelursprung: OpenSEOSuite (übernommen und ggf. angepasst); Scoreprofile: keine.
- **Grenzen:** Erfahrungswert: Der Befund belegt weder eine Suchmaschinenvorgabe noch eine Rankingwirkung; Kontext und Seitentyp prüfen.
- **Vorgehen:** Nur eines behalten.
- **Implementierung:** [page_checks.py](../backend/app/audit/page_checks.py#L166)

## Meta-Description zu lang (`description_too_long`)

- **Prüfung und Auslöser:** Die Description ist länger als 160 Zeichen und wird wahrscheinlich abgeschnitten.
- **Bereich:** content; je URL; Schweregrad: low.
- **Einordnung:** SEO-Erfahrungswert (keine Google-Vorgabe); Regelursprung: OpenSEOSuite (übernommen und ggf. angepasst); Scoreprofile: keine.
- **Grenzen:** Erfahrungswert: Der Befund belegt weder eine Suchmaschinenvorgabe noch eine Rankingwirkung; Kontext und Seitentyp prüfen.
- **Vorgehen:** Auf die Kernaussage kürzen.
- **Implementierung:** [page_checks.py](../backend/app/audit/page_checks.py#L162)

## Meta-Description zu kurz (`description_too_short`)

- **Prüfung und Auslöser:** Die Description ist kürzer als 50 Zeichen.
- **Bereich:** content; je URL; Schweregrad: low.
- **Einordnung:** SEO-Erfahrungswert (keine Google-Vorgabe); Regelursprung: OpenSEOSuite (übernommen und ggf. angepasst); Scoreprofile: bing.
- **Grenzen:** Erfahrungswert: Der Befund belegt weder eine Suchmaschinenvorgabe noch eine Rankingwirkung; Kontext und Seitentyp prüfen.
- **Vorgehen:** So erweitern, dass sie die Seite beschreibt.
- **Implementierung:** [page_checks.py](../backend/app/audit/page_checks.py#L164)

## Doppelter Inhalt (`duplicate_content`)

- **Prüfung und Auslöser:** Eine andere indexierbare Seite hat identischen Hauptinhalt, und kein Canonical führt sie zusammen.
- **Bereich:** content; je URL; Schweregrad: high.
- **Einordnung:** Google-Empfehlung / Best Practice; Regelursprung: OpenSEOSuite (übernommen und ggf. angepasst); Scoreprofile: google, bing.
- **Grenzen:** Empfehlung mit Kontext: Der Befund belegt weder eine Indexierung noch eine konkrete Rankingwirkung.
- **Vorgehen:** Per 301 oder Canonical zusammenführen oder die Inhalte unterscheidbar machen.
- **Implementierung:** [analysis.py](../backend/app/audit/analysis.py#L360)

## Wiederholter Absatz auf mehreren Seiten (`duplicate_paragraph`)

- **Prüfung und Auslöser:** Ein normalisierter Absatz mit mindestens 20 Wörtern kommt auf mindestens zwei indexierbaren Seiten vor; je Seite werden höchstens 100 Absätze mit höchstens 2.000 Zeichen erfasst.
- **Bereich:** content; je URL; Schweregrad: low.
- **Einordnung:** SEO-Erfahrungswert (keine Google-Vorgabe); Regelursprung: SEO-Werkbank (nach dem Fork ergänzt); Scoreprofile: keine.
- **Grenzen:** Erfahrungswert: Der Befund belegt weder eine Suchmaschinenvorgabe noch eine Rankingwirkung; Kontext und Seitentyp prüfen.
- **Vorgehen:** Fundstellen prüfen; gemeinsame rechtliche Hinweise oder Vorlagen können beabsichtigt sein.
- **Implementierung:** [analysis.py](../backend/app/audit/analysis.py#L423)

## Doppelte H1 (`h1_duplicate`)

- **Prüfung und Auslöser:** Andere indexierbare Seiten verwenden dieselbe H1.
- **Bereich:** content; je URL; Schweregrad: low.
- **Einordnung:** SEO-Erfahrungswert (keine Google-Vorgabe); Regelursprung: OpenSEOSuite (übernommen und ggf. angepasst); Scoreprofile: keine.
- **Grenzen:** Erfahrungswert: Der Befund belegt weder eine Suchmaschinenvorgabe noch eine Rankingwirkung; Kontext und Seitentyp prüfen.
- **Vorgehen:** Jeder Seite eine eigene H1 geben.
- **Implementierung:** [analysis.py](../backend/app/audit/analysis.py#L360)

## H1 fehlt (`h1_missing`)

- **Prüfung und Auslöser:** Die Seite hat keine <h1>.
- **Bereich:** content; je URL; Schweregrad: medium.
- **Einordnung:** SEO-Erfahrungswert (keine Google-Vorgabe); Regelursprung: OpenSEOSuite (übernommen und ggf. angepasst); Scoreprofile: bing.
- **Grenzen:** Erfahrungswert: Der Befund belegt weder eine Suchmaschinenvorgabe noch eine Rankingwirkung; Kontext und Seitentyp prüfen.
- **Vorgehen:** Eine H1 ergänzen, die das Thema benennt.
- **Implementierung:** [page_checks.py](../backend/app/audit/page_checks.py#L170)

## Mehrere H1-Überschriften (`h1_multiple`)

- **Prüfung und Auslöser:** Die Seite hat mehr als eine <h1>.
- **Bereich:** content; je URL; Schweregrad: low.
- **Einordnung:** SEO-Erfahrungswert (keine Google-Vorgabe); Regelursprung: OpenSEOSuite (übernommen und ggf. angepasst); Scoreprofile: keine.
- **Grenzen:** Erfahrungswert: Der Befund belegt weder eine Suchmaschinenvorgabe noch eine Rankingwirkung; Kontext und Seitentyp prüfen.
- **Vorgehen:** Möglichst eine H1 und für Abschnitte H2–H6 verwenden.
- **Implementierung:** [page_checks.py](../backend/app/audit/page_checks.py#L172)

## Übersprungene Überschriftenebene (`heading_skipped`)

- **Prüfung und Auslöser:** Die Gliederung überspringt eine Ebene (z. B. H2 auf H4).
- **Bereich:** content; je URL; Schweregrad: low.
- **Einordnung:** SEO-Erfahrungswert (keine Google-Vorgabe); Regelursprung: OpenSEOSuite (übernommen und ggf. angepasst); Scoreprofile: bing.
- **Grenzen:** Erfahrungswert: Der Befund belegt weder eine Suchmaschinenvorgabe noch eine Rankingwirkung; Kontext und Seitentyp prüfen.
- **Vorgehen:** Überschriftenebenen fortlaufend verwenden.
- **Implementierung:** [page_checks.py](../backend/app/audit/page_checks.py#L176)

## Nahezu doppelter Inhalt (`near_duplicate_content`)

- **Prüfung und Auslöser:** Eine andere indexierbare Seite hat fast denselben Hauptinhalt (SimHash-Abstand höchstens 3 Bit).
- **Bereich:** content; je URL; Schweregrad: medium.
- **Einordnung:** SEO-Erfahrungswert (keine Google-Vorgabe); Regelursprung: OpenSEOSuite (übernommen und ggf. angepasst); Scoreprofile: keine.
- **Grenzen:** Erfahrungswert: Der Befund belegt weder eine Suchmaschinenvorgabe noch eine Rankingwirkung; Kontext und Seitentyp prüfen.
- **Vorgehen:** Seiten unterscheidbar machen oder zusammenführen.
- **Implementierung:** [analysis.py](../backend/app/audit/analysis.py#L382)

## Möglicher Platzhaltertext (`placeholder_text`)

- **Prüfung und Auslöser:** Der sichtbare Haupttext enthält die Wortfolge Lorem ipsum, unabhängig von Groß- und Kleinschreibung.
- **Bereich:** content; je URL; Schweregrad: low.
- **Einordnung:** SEO-Erfahrungswert (keine Google-Vorgabe); Regelursprung: SEO-Werkbank (nach dem Fork ergänzt); Scoreprofile: keine.
- **Grenzen:** Erfahrungswert: Der Befund belegt weder eine Suchmaschinenvorgabe noch eine Rankingwirkung; Kontext und Seitentyp prüfen.
- **Vorgehen:** Fundstelle prüfen und unbeabsichtigt veröffentlichte Platzhalter ersetzen.
- **Implementierung:** [page_checks.py](../backend/app/audit/page_checks.py#L131)

## Vorlagenseiten mit überwiegend gleichem Text (`template_content`)

- **Prüfung und Auslöser:** Mindestens die Hälfte der Wortfolgen dieser Seite steht auch auf einer anderen indexierbaren Seite. Typisch für Seiten aus einer Vorlage, in der nur Orts- oder Produktnamen getauscht sind (Doorway-Seiten).
- **Bereich:** content; je URL; Schweregrad: medium.
- **Einordnung:** SEO-Erfahrungswert (keine Google-Vorgabe); Regelursprung: SEO-Werkbank (nach dem Fork ergänzt); Scoreprofile: keine.
- **Grenzen:** Erfahrungswert: Der Befund belegt weder eine Suchmaschinenvorgabe noch eine Rankingwirkung; Kontext und Seitentyp prüfen.
- **Vorgehen:** Jeder Seite eigenen Inhalt geben (konkrete Beispiele, Fakten, Bilder), sie zusammenlegen oder die schwächeren auf noindex setzen.
- **Implementierung:** [analysis.py](../backend/app/audit/analysis.py#L396)

## Wenig Inhalt (`thin_content`)

- **Prüfung und Auslöser:** Die indexierbare Seite hat weniger als 200 Wörter Hauptinhalt.
- **Bereich:** content; je URL; Schweregrad: medium.
- **Einordnung:** SEO-Erfahrungswert (keine Google-Vorgabe); Regelursprung: OpenSEOSuite (übernommen und ggf. angepasst); Scoreprofile: keine.
- **Grenzen:** Erfahrungswert: Der Befund belegt weder eine Suchmaschinenvorgabe noch eine Rankingwirkung; Kontext und Seitentyp prüfen.
- **Vorgehen:** Mit nützlichen Informationen ausbauen, mit einer anderen Seite zusammenlegen oder auf noindex setzen.
- **Implementierung:** [page_checks.py](../backend/app/audit/page_checks.py#L180)

## Doppelter Title (`title_duplicate`)

- **Prüfung und Auslöser:** Andere indexierbare Seiten haben genau denselben Title und sind schwer zu unterscheiden.
- **Bereich:** content; je URL; Schweregrad: medium.
- **Einordnung:** Google-Empfehlung / Best Practice; Regelursprung: OpenSEOSuite (übernommen und ggf. angepasst); Scoreprofile: google, bing.
- **Grenzen:** Empfehlung mit Kontext: Der Befund belegt weder eine Indexierung noch eine konkrete Rankingwirkung.
- **Vorgehen:** Für jede indexierbare Seite einen eigenen Title schreiben.
- **Implementierung:** [analysis.py](../backend/app/audit/analysis.py#L359)

## Title-Tag fehlt (`title_missing`)

- **Prüfung und Auslöser:** Die Seite hat kein oder ein leeres <title>. Der Title ist die Hauptzeile im Suchergebnis.
- **Bereich:** content; je URL; Schweregrad: high.
- **Einordnung:** Google-Empfehlung / Best Practice; Regelursprung: OpenSEOSuite (übernommen und ggf. angepasst); Scoreprofile: google, bing.
- **Grenzen:** Empfehlung mit Kontext: Der Befund belegt weder eine Indexierung noch eine konkrete Rankingwirkung.
- **Vorgehen:** Eindeutigen, beschreibenden Title mit etwa 30–60 Zeichen ergänzen.
- **Implementierung:** [page_checks.py](../backend/app/audit/page_checks.py#L150)

## Mehrere Title-Tags (`title_multiple`)

- **Prüfung und Auslöser:** Es gibt mehr als ein <title>-Element.
- **Bereich:** content; je URL; Schweregrad: medium.
- **Einordnung:** SEO-Erfahrungswert (keine Google-Vorgabe); Regelursprung: OpenSEOSuite (übernommen und ggf. angepasst); Scoreprofile: keine.
- **Grenzen:** Erfahrungswert: Der Befund belegt weder eine Suchmaschinenvorgabe noch eine Rankingwirkung; Kontext und Seitentyp prüfen.
- **Vorgehen:** Nur ein <title> im <head> behalten.
- **Implementierung:** [page_checks.py](../backend/app/audit/page_checks.py#L157)

## Title zu lang (`title_too_long`)

- **Prüfung und Auslöser:** Der Title ist länger als 60 Zeichen und wird im Suchergebnis wahrscheinlich abgeschnitten.
- **Bereich:** content; je URL; Schweregrad: low.
- **Einordnung:** SEO-Erfahrungswert (keine Google-Vorgabe); Regelursprung: OpenSEOSuite (übernommen und ggf. angepasst); Scoreprofile: keine.
- **Grenzen:** Erfahrungswert: Der Befund belegt weder eine Suchmaschinenvorgabe noch eine Rankingwirkung; Kontext und Seitentyp prüfen.
- **Vorgehen:** Kürzen und die wichtigen Wörter nach vorn stellen.
- **Implementierung:** [page_checks.py](../backend/app/audit/page_checks.py#L153)

## Title zu kurz (`title_too_short`)

- **Prüfung und Auslöser:** Der Title ist kürzer als 15 Zeichen und vermutlich nicht aussagekräftig genug.
- **Bereich:** content; je URL; Schweregrad: low.
- **Einordnung:** SEO-Erfahrungswert (keine Google-Vorgabe); Regelursprung: OpenSEOSuite (übernommen und ggf. angepasst); Scoreprofile: bing.
- **Grenzen:** Erfahrungswert: Der Befund belegt weder eine Suchmaschinenvorgabe noch eine Rankingwirkung; Kontext und Seitentyp prüfen.
- **Vorgehen:** Um das Hauptthema der Seite ergänzen.
- **Implementierung:** [page_checks.py](../backend/app/audit/page_checks.py#L155)

## KI-Crawler per Meta-Tag oder Header ausgeschlossen (`geo_ai_meta_restricted`)

- **Prüfung und Auslöser:** Ein Meta-Tag oder X-Robots-Tag schließt einen KI-Such-Crawler aus (z. B. <meta name="GPTBot" content="noindex">), oder noai/noimageai ist gesetzt. noai ist kein Standard, zeigt aber den Wunsch, nicht von KI genutzt zu werden.
- **Bereich:** geo; je URL; Schweregrad: medium.
- **Einordnung:** GEO-Hypothese (nicht als Rankingfaktor belegt); Regelursprung: SEO-Werkbank (nach dem Fork ergänzt); Scoreprofile: bing, geo.
- **Grenzen:** Experimentelle GEO-Heuristik: kein nachgewiesener Ranking- oder Zitierfaktor; die Einstellungen können beabsichtigt sein.
- **Vorgehen:** Crawler-spezifische Sperren und noai entfernen, wenn die Seite in KI-Antworten erscheinen soll.
- **Implementierung:** [geo.py](../backend/app/audit/geo.py#L775)

## KI-Such-Crawler in robots.txt gesperrt (`geo_ai_search_blocked`)

- **Prüfung und Auslöser:** robots.txt sperrt mindestens einen Such-Crawler von ChatGPT, Claude, Perplexity, Google oder Bing. Die Website kann dort nicht als Quelle erscheinen.
- **Bereich:** geo; websiteweit; Schweregrad: high.
- **Einordnung:** GEO-Hypothese (nicht als Rankingfaktor belegt); Regelursprung: SEO-Werkbank (nach dem Fork ergänzt); Scoreprofile: geo.
- **Grenzen:** Experimentelle GEO-Heuristik: kein nachgewiesener Ranking- oder Zitierfaktor; die Einstellungen können beabsichtigt sein.
- **Vorgehen:** Die genannten Crawler in robots.txt für die Website freigeben.
- **Implementierung:** [analysis.py](../backend/app/audit/analysis.py#L570)

## Nutzer-Abrufe der KI-Dienste gesperrt (`geo_ai_user_blocked`)

- **Prüfung und Auslöser:** ChatGPT-User, Claude-User oder Perplexity-User sind gesperrt. Antworten können die Seite dann nicht live lesen, wenn Nutzer danach fragen.
- **Bereich:** geo; websiteweit; Schweregrad: low.
- **Einordnung:** GEO-Hypothese (nicht als Rankingfaktor belegt); Regelursprung: SEO-Werkbank (nach dem Fork ergänzt); Scoreprofile: geo.
- **Grenzen:** Experimentelle GEO-Heuristik: kein nachgewiesener Ranking- oder Zitierfaktor; die Einstellungen können beabsichtigt sein.
- **Vorgehen:** Diese Nutzer-Abrufe zulassen, sofern es keinen bewussten Grund für die Sperre gibt.
- **Implementierung:** [analysis.py](../backend/app/audit/analysis.py#L572)

## Markenname uneinheitlich (`geo_brand_inconsistent`)

- **Prüfung und Auslöser:** Der Markenname aus dem Organization-Schema bzw. og:site_name steht nicht im Title oder in Open Graph, oder beide Namen weichen voneinander ab. KI-Systeme ordnen die Marke dann schwerer als eine Entität zu.
- **Bereich:** geo; je URL; Schweregrad: low.
- **Einordnung:** GEO-Hypothese (nicht als Rankingfaktor belegt); Regelursprung: SEO-Werkbank (nach dem Fork ergänzt); Scoreprofile: bing, geo.
- **Grenzen:** Experimentelle GEO-Heuristik: kein nachgewiesener Ranking- oder Zitierfaktor; die Einstellungen können beabsichtigt sein.
- **Vorgehen:** Denselben Markennamen in Title, og:site_name und Organization-Schema verwenden.
- **Implementierung:** [geo.py](../backend/app/audit/geo.py#L799)

## Cloudflare sperrt KI-Crawler in robots.txt (`geo_cloudflare_ai_block`)

- **Prüfung und Auslöser:** robots.txt enthält einen von Cloudflare verwalteten Abschnitt („Cloudflare Managed content“), der KI-Crawler komplett ausschließt. Cloudflare fügt ihn über die KI-Crawler-Einstellungen ein, oft ohne dass die Datei bewusst bearbeitet wurde.
- **Bereich:** geo; websiteweit; Schweregrad: medium.
- **Einordnung:** GEO-Hypothese (nicht als Rankingfaktor belegt); Regelursprung: SEO-Werkbank (nach dem Fork ergänzt); Scoreprofile: geo.
- **Grenzen:** Experimentelle GEO-Heuristik: kein nachgewiesener Ranking- oder Zitierfaktor; die Einstellungen können beabsichtigt sein.
- **Vorgehen:** In Cloudflare unter Security → Bots bzw. AI Crawl Control prüfen, welche Crawler gesperrt sein sollen.
- **Implementierung:** [analysis.py](../backend/app/audit/analysis.py#L578)

## Content-Signal schließt KI-Suche oder KI-Antworten aus (`geo_content_signal_restrictive`)

- **Prüfung und Auslöser:** Eine Content-Signal-Zeile in robots.txt setzt search=no oder ai-input=no für alle oder für KI-Crawler. Das signalisiert, die Inhalte nicht für Suchergebnisse bzw. KI-Antworten zu verwenden. ai-train=no allein wird nicht gemeldet.
- **Bereich:** geo; websiteweit; Schweregrad: medium.
- **Einordnung:** GEO-Hypothese (nicht als Rankingfaktor belegt); Regelursprung: SEO-Werkbank (nach dem Fork ergänzt); Scoreprofile: geo.
- **Grenzen:** Experimentelle GEO-Heuristik: kein nachgewiesener Ranking- oder Zitierfaktor; die Einstellungen können beabsichtigt sein.
- **Vorgehen:** search=yes und ai-input=yes setzen, wenn die Website in KI-Antworten erscheinen soll; ai-train=no kann bleiben.
- **Implementierung:** [analysis.py](../backend/app/audit/analysis.py#L580)

## Widersprüchliche Datumsangaben (`geo_date_inconsistent`)

- **Prüfung und Auslöser:** Im Artikel-Schema liegt ein Datum in der Zukunft, dateModified vor datePublished, oder das sichtbare Datum weicht über 30 Tage ab.
- **Bereich:** geo; je URL; Schweregrad: low.
- **Einordnung:** GEO-Hypothese (nicht als Rankingfaktor belegt); Regelursprung: SEO-Werkbank (nach dem Fork ergänzt); Scoreprofile: geo.
- **Grenzen:** Experimentelle GEO-Heuristik: kein nachgewiesener Ranking- oder Zitierfaktor; die Einstellungen können beabsichtigt sein.
- **Vorgehen:** datePublished, dateModified und das sichtbare Datum aufeinander abstimmen.
- **Implementierung:** [geo.py](../backend/app/audit/geo.py#L795)

## Startseite ohne Organisation/Person in strukturierten Daten (`geo_entity_missing`)

- **Prüfung und Auslöser:** Auf der Startseite fehlt ein Organization-, LocalBusiness- oder Person-Knoten. KI-Systeme erkennen die Marke so schlechter als Entität.
- **Bereich:** geo; je URL; Schweregrad: medium.
- **Einordnung:** GEO-Hypothese (nicht als Rankingfaktor belegt); Regelursprung: SEO-Werkbank (nach dem Fork ergänzt); Scoreprofile: bing, geo.
- **Grenzen:** Experimentelle GEO-Heuristik: kein nachgewiesener Ranking- oder Zitierfaktor; die Einstellungen können beabsichtigt sein.
- **Vorgehen:** Organization bzw. LocalBusiness mit Name, Adresse, Logo und sameAs-Profilen auszeichnen.
- **Implementierung:** [geo.py](../backend/app/audit/geo.py#L770)

## Mögliche versteckte Anweisungen an KI-Systeme (`geo_hidden_instructions`)

- **Prüfung und Auslöser:** Im HTML stehen Formulierungen, die sich an Sprachmodelle richten (etwa „ignore previous instructions“), in Kommentaren, Attributen oder verstecktem Text, oder auffällig viele unsichtbare Steuerzeichen. Das gilt als Manipulation und kann auf eine gehackte Seite hindeuten.
- **Bereich:** geo; je URL; Schweregrad: high.
- **Einordnung:** GEO-Hypothese (nicht als Rankingfaktor belegt); Regelursprung: SEO-Werkbank (nach dem Fork ergänzt); Scoreprofile: bing, geo.
- **Grenzen:** Experimentelle GEO-Heuristik: kein nachgewiesener Ranking- oder Zitierfaktor; die Einstellungen können beabsichtigt sein.
- **Vorgehen:** Fundstellen prüfen und entfernen; bei unbekannter Herkunft die Website auf Schadcode untersuchen.
- **Implementierung:** [geo.py](../backend/app/audit/geo.py#L787)

## llms.txt unvollständig (`geo_llms_incomplete`)

- **Prüfung und Auslöser:** /llms.txt ist vorhanden, folgt aber nicht dem Aufbau aus llmstxt.org: H1-Titel, Kurzbeschreibung mit „>“, Abschnitte mit „##“ und Links im Format „- [Titel](URL)“.
- **Bereich:** geo; websiteweit; Schweregrad: low.
- **Einordnung:** GEO-Hypothese (nicht als Rankingfaktor belegt); Regelursprung: SEO-Werkbank (nach dem Fork ergänzt); Scoreprofile: geo.
- **Grenzen:** Experimentelle GEO-Heuristik: kein nachgewiesener Ranking- oder Zitierfaktor; die Einstellungen können beabsichtigt sein.
- **Vorgehen:** Datei ergänzen; einen Entwurf aus dem letzten Crawl erzeugt der GEO-Check unter „llms.txt-Entwurf“.
- **Implementierung:** [analysis.py](../backend/app/audit/analysis.py#L576)

## Keine llms.txt (`geo_llms_missing`)

- **Prüfung und Auslöser:** Unter /llms.txt liegt keine Markdown-Übersicht. Der Vorschlag (llmstxt.org) ist kein offizieller Standard der großen Anbieter, schadet aber nicht.
- **Bereich:** geo; websiteweit; Schweregrad: low.
- **Einordnung:** GEO-Hypothese (nicht als Rankingfaktor belegt); Regelursprung: SEO-Werkbank (nach dem Fork ergänzt); Scoreprofile: geo.
- **Grenzen:** Experimentelle GEO-Heuristik: kein nachgewiesener Ranking- oder Zitierfaktor; die Einstellungen können beabsichtigt sein.
- **Vorgehen:** Kurze Markdown-Datei /llms.txt mit den wichtigsten Seiten anlegen.
- **Implementierung:** [analysis.py](../backend/app/audit/analysis.py#L574)

## Sehr lange Absätze (`geo_long_paragraphs`)

- **Prüfung und Auslöser:** Mindestens ein Absatz hat über 120 Wörter. Lange Blöcke lassen sich schlecht als Antwort herauslösen.
- **Bereich:** geo; je URL; Schweregrad: low.
- **Einordnung:** GEO-Hypothese (nicht als Rankingfaktor belegt); Regelursprung: SEO-Werkbank (nach dem Fork ergänzt); Scoreprofile: geo.
- **Grenzen:** Experimentelle GEO-Heuristik: kein nachgewiesener Ranking- oder Zitierfaktor; die Einstellungen können beabsichtigt sein.
- **Vorgehen:** Lange Absätze teilen; jeder Absatz sollte für sich verständlich sein.
- **Implementierung:** [geo.py](../backend/app/audit/geo.py#L755)

## Keine direkte Antwort am Anfang (`geo_no_answer_first`)

- **Prüfung und Auslöser:** Der erste Absatz ist zu kurz oder zu lang für eine eigenständige Antwort. Kompakte Antwortabsätze werden in KI-Antworten leichter zitiert.
- **Bereich:** geo; je URL; Schweregrad: low.
- **Einordnung:** GEO-Hypothese (nicht als Rankingfaktor belegt); Regelursprung: SEO-Werkbank (nach dem Fork ergänzt); Scoreprofile: bing, geo.
- **Grenzen:** Experimentelle GEO-Heuristik: kein nachgewiesener Ranking- oder Zitierfaktor; die Einstellungen können beabsichtigt sein.
- **Vorgehen:** Den ersten Absatz als eigenständige Antwort in etwa 40–60 Wörtern formulieren.
- **Implementierung:** [geo.py](../backend/app/audit/geo.py#L746)

## Artikel ohne Autor (`geo_no_author`)

- **Prüfung und Auslöser:** Ein Article/BlogPosting nennt keinen author.
- **Bereich:** geo; je URL; Schweregrad: low.
- **Einordnung:** GEO-Hypothese (nicht als Rankingfaktor belegt); Regelursprung: SEO-Werkbank (nach dem Fork ergänzt); Scoreprofile: geo.
- **Grenzen:** Experimentelle GEO-Heuristik: kein nachgewiesener Ranking- oder Zitierfaktor; die Einstellungen können beabsichtigt sein.
- **Vorgehen:** Autor mit Name und möglichst Profilseite angeben.
- **Implementierung:** [geo.py](../backend/app/audit/geo.py#L768)

## Artikel ohne Datum (`geo_no_date`)

- **Prüfung und Auslöser:** Ein Article/BlogPosting hat weder dateModified noch datePublished.
- **Bereich:** geo; je URL; Schweregrad: low.
- **Einordnung:** GEO-Hypothese (nicht als Rankingfaktor belegt); Regelursprung: SEO-Werkbank (nach dem Fork ergänzt); Scoreprofile: geo.
- **Grenzen:** Experimentelle GEO-Heuristik: kein nachgewiesener Ranking- oder Zitierfaktor; die Einstellungen können beabsichtigt sein.
- **Vorgehen:** dateModified und datePublished im Schema angeben und sichtbar auf der Seite zeigen.
- **Implementierung:** [geo.py](../backend/app/audit/geo.py#L764)

## Längerer Text ohne Listen oder Tabellen (`geo_no_lists_tables`)

- **Prüfung und Auslöser:** Der Text hat über 600 Wörter, aber keine Liste und keine Tabelle.
- **Bereich:** geo; je URL; Schweregrad: low.
- **Einordnung:** GEO-Hypothese (nicht als Rankingfaktor belegt); Regelursprung: SEO-Werkbank (nach dem Fork ergänzt); Scoreprofile: geo.
- **Grenzen:** Experimentelle GEO-Heuristik: kein nachgewiesener Ranking- oder Zitierfaktor; die Einstellungen können beabsichtigt sein.
- **Vorgehen:** Schritte, Vergleiche und Kennzahlen als Liste oder Tabelle aufbereiten.
- **Implementierung:** [geo.py](../backend/app/audit/geo.py#L750)

## Längerer Text ohne Frage-Überschriften (`geo_no_question_headings`)

- **Prüfung und Auslöser:** Der Text hat über 600 Wörter, aber weder H2/H3 in Frageform noch einen FAQ-Block.
- **Bereich:** geo; je URL; Schweregrad: low.
- **Einordnung:** GEO-Hypothese (nicht als Rankingfaktor belegt); Regelursprung: SEO-Werkbank (nach dem Fork ergänzt); Scoreprofile: geo.
- **Grenzen:** Experimentelle GEO-Heuristik: kein nachgewiesener Ranking- oder Zitierfaktor; die Einstellungen können beabsichtigt sein.
- **Vorgehen:** Einige Zwischenüberschriften als echte Nutzerfragen formulieren und direkt darunter beantworten.
- **Implementierung:** [geo.py](../backend/app/audit/geo.py#L748)

## Längerer Text ohne externe Quellen (`geo_no_sources`)

- **Prüfung und Auslöser:** Der Text hat über 800 Wörter, verlinkt aber keine externe Quelle.
- **Bereich:** geo; je URL; Schweregrad: low.
- **Einordnung:** GEO-Hypothese (nicht als Rankingfaktor belegt); Regelursprung: SEO-Werkbank (nach dem Fork ergänzt); Scoreprofile: geo.
- **Grenzen:** Experimentelle GEO-Heuristik: kein nachgewiesener Ranking- oder Zitierfaktor; die Einstellungen können beabsichtigt sein.
- **Vorgehen:** Aussagen mit Herstellerangaben, Normen oder Studien belegen und verlinken.
- **Implementierung:** [geo.py](../backend/app/audit/geo.py#L752)

## Strukturierte Daten nicht sichtbar (`geo_schema_not_visible`)

- **Prüfung und Auslöser:** Überschrift, Produktname, Preis oder FAQ-Fragen aus dem JSON-LD stehen nicht im sichtbaren Text. Google verlangt, dass ausgezeichnete Inhalte für Nutzer sichtbar sind.
- **Bereich:** geo; je URL; Schweregrad: medium.
- **Einordnung:** GEO-Hypothese (nicht als Rankingfaktor belegt); Regelursprung: SEO-Werkbank (nach dem Fork ergänzt); Scoreprofile: bing, geo.
- **Grenzen:** Experimentelle GEO-Heuristik: kein nachgewiesener Ranking- oder Zitierfaktor; die Einstellungen können beabsichtigt sein.
- **Vorgehen:** Die Werte sichtbar auf der Seite zeigen oder aus dem Markup entfernen.
- **Implementierung:** [geo.py](../backend/app/audit/geo.py#L790)

## Textauszüge für Suche und KI eingeschränkt (`geo_snippet_limited`)

- **Prüfung und Auslöser:** Seitenweite Snippet-Grenze, größerer ausgeschlossener Textanteil oder data-nosnippet auf nicht unterstützten HTML-Elementen.
- **Bereich:** geo; je URL; Schweregrad: medium.
- **Einordnung:** GEO-Hypothese (nicht als Rankingfaktor belegt); Regelursprung: SEO-Werkbank (nach dem Fork ergänzt); Scoreprofile: bing, geo.
- **Grenzen:** Experimentelle GEO-Heuristik: kein nachgewiesener Ranking- oder Zitierfaktor; die Einstellungen können beabsichtigt sein.
- **Vorgehen:** Fundstellen und beabsichtigte Snippet-Grenzen prüfen. Gewollt geschützte Nebeninhalte beibehalten.
- **Implementierung:** [geo.py](../backend/app/audit/geo.py#L779)

## Artikel seit über 18 Monaten nicht aktualisiert (`geo_stale`)

- **Prüfung und Auslöser:** Das jüngste Datum im Article-Schema ist älter als 18 Monate. KI-Antworten bevorzugen aktuelle Quellen.
- **Bereich:** geo; je URL; Schweregrad: low.
- **Einordnung:** GEO-Hypothese (nicht als Rankingfaktor belegt); Regelursprung: SEO-Werkbank (nach dem Fork ergänzt); Scoreprofile: bing, geo.
- **Grenzen:** Experimentelle GEO-Heuristik: kein nachgewiesener Ranking- oder Zitierfaktor; die Einstellungen können beabsichtigt sein.
- **Vorgehen:** Inhalt prüfen, aktualisieren und dateModified anpassen.
- **Implementierung:** [geo.py](../backend/app/audit/geo.py#L766)

## Zeichenkodierung nicht angegeben (`charset_missing`)

- **Prüfung und Auslöser:** Weder HTTP-Header noch Meta-Tag geben den Zeichensatz an.
- **Bereich:** html; je URL; Schweregrad: low.
- **Einordnung:** SEO-Erfahrungswert (keine Google-Vorgabe); Regelursprung: OpenSEOSuite (übernommen und ggf. angepasst); Scoreprofile: keine.
- **Grenzen:** Erfahrungswert: Der Befund belegt weder eine Suchmaschinenvorgabe noch eine Rankingwirkung; Kontext und Seitentyp prüfen.
- **Vorgehen:** <meta charset="utf-8"> ergänzen.
- **Implementierung:** [page_checks.py](../backend/app/audit/page_checks.py#L233)

## HTML-Doctype fehlt (`doctype_missing`)

- **Prüfung und Auslöser:** Das Dokument beginnt nicht mit <!DOCTYPE html> und läuft im Quirks-Modus.
- **Bereich:** html; je URL; Schweregrad: low.
- **Einordnung:** SEO-Erfahrungswert (keine Google-Vorgabe); Regelursprung: OpenSEOSuite (übernommen und ggf. angepasst); Scoreprofile: keine.
- **Grenzen:** Erfahrungswert: Der Befund belegt weder eine Suchmaschinenvorgabe noch eine Rankingwirkung; Kontext und Seitentyp prüfen.
- **Vorgehen:** Doctype als erste Zeile ergänzen.
- **Implementierung:** [page_checks.py](../backend/app/audit/page_checks.py#L227)

## Doppelte Element-IDs (`duplicate_ids`)

- **Prüfung und Auslöser:** Mehrere Elemente haben dasselbe id-Attribut.
- **Bereich:** html; je URL; Schweregrad: low.
- **Einordnung:** SEO-Erfahrungswert (keine Google-Vorgabe); Regelursprung: OpenSEOSuite (übernommen und ggf. angepasst); Scoreprofile: keine.
- **Grenzen:** Erfahrungswert: Der Befund belegt weder eine Suchmaschinenvorgabe noch eine Rankingwirkung; Kontext und Seitentyp prüfen.
- **Vorgehen:** IDs eindeutig machen.
- **Implementierung:** [page_checks.py](../backend/app/audit/page_checks.py#L231)

## Kein Favicon angegeben (`favicon_missing`)

- **Prüfung und Auslöser:** Die Startseite gibt kein Icon an.
- **Bereich:** html; websiteweit; Schweregrad: low.
- **Einordnung:** SEO-Erfahrungswert (keine Google-Vorgabe); Regelursprung: OpenSEOSuite (übernommen und ggf. angepasst); Scoreprofile: keine.
- **Grenzen:** Erfahrungswert: Der Befund belegt weder eine Suchmaschinenvorgabe noch eine Rankingwirkung; Kontext und Seitentyp prüfen.
- **Vorgehen:** <link rel="icon" href="/favicon.ico"> ergänzen.
- **Implementierung:** [analysis.py](../backend/app/audit/analysis.py#L585)

## Ungültige Dokumentstruktur (`html_structure`)

- **Prüfung und Auslöser:** Das Dokument enthält mehr als ein <head>- oder <body>-Element.
- **Bereich:** html; je URL; Schweregrad: low.
- **Einordnung:** SEO-Erfahrungswert (keine Google-Vorgabe); Regelursprung: OpenSEOSuite (übernommen und ggf. angepasst); Scoreprofile: keine.
- **Grenzen:** Erfahrungswert: Der Befund belegt weder eine Suchmaschinenvorgabe noch eine Rankingwirkung; Kontext und Seitentyp prüfen.
- **Vorgehen:** Vorlage so korrigieren, dass beide genau einmal vorkommen.
- **Implementierung:** [page_checks.py](../backend/app/audit/page_checks.py#L229)

## Defekte Bilder (`broken_image`)

- **Prüfung und Auslöser:** Die Seite bindet Bilder ein, die einen Fehler liefern.
- **Bereich:** images; je URL; Schweregrad: high.
- **Einordnung:** Technisches Problem (kontextabhängig); Regelursprung: OpenSEOSuite (übernommen und ggf. angepasst); Scoreprofile: google.
- **Grenzen:** Technischer Befund: Zweck und beabsichtigte Indexierung berücksichtigen; eine Meldung ist kein automatischer Richtlinienverstoß.
- **Vorgehen:** Bild-URLs korrigieren oder Bilder entfernen.
- **Implementierung:** [analysis.py](../backend/app/audit/analysis.py#L482)

## Bilder ohne alt-Attribut (`img_alt_missing`)

- **Prüfung und Auslöser:** Einige Bilder haben kein alt-Attribut; das schadet Barrierefreiheit und Bildersuche.
- **Bereich:** images; je URL; Schweregrad: medium.
- **Einordnung:** Google-Empfehlung / Best Practice; Regelursprung: OpenSEOSuite (übernommen und ggf. angepasst); Scoreprofile: google, bing.
- **Grenzen:** Empfehlung mit Kontext: Der Befund belegt weder eine Indexierung noch eine konkrete Rankingwirkung.
- **Vorgehen:** Beschreibenden Alt-Text ergänzen (alt="" nur für Schmuckbilder).
- **Implementierung:** [page_checks.py](../backend/app/audit/page_checks.py#L211)

## Große Bilddateien (`img_large`)

- **Prüfung und Auslöser:** Einige Bilder sind größer als 300 KB.
- **Bereich:** images; je URL; Schweregrad: medium.
- **Einordnung:** Google-Empfehlung / Best Practice; Regelursprung: OpenSEOSuite (übernommen und ggf. angepasst); Scoreprofile: google.
- **Grenzen:** Empfehlung mit Kontext: Der Befund belegt weder eine Indexierung noch eine konkrete Rankingwirkung.
- **Vorgehen:** Komprimieren, auf Anzeigegröße skalieren und WebP/AVIF nutzen.
- **Implementierung:** [analysis.py](../backend/app/audit/analysis.py#L484)

## Nur Bilder in alten Formaten (`img_legacy_format`)

- **Prüfung und Auslöser:** Die Seite nutzt nur JPEG/PNG/GIF; moderne Formate sind deutlich kleiner.
- **Bereich:** images; je URL; Schweregrad: low.
- **Einordnung:** SEO-Erfahrungswert (keine Google-Vorgabe); Regelursprung: OpenSEOSuite (übernommen und ggf. angepasst); Scoreprofile: keine.
- **Grenzen:** Erfahrungswert: Der Befund belegt weder eine Suchmaschinenvorgabe noch eine Rankingwirkung; Kontext und Seitentyp prüfen.
- **Vorgehen:** WebP oder AVIF mit Fallback ausliefern.
- **Implementierung:** [page_checks.py](../backend/app/audit/page_checks.py#L218)

## Bilder ohne width und height (`img_no_dimensions`)

- **Prüfung und Auslöser:** Bilder ohne feste Maße verursachen Layoutverschiebungen (CLS).
- **Bereich:** images; je URL; Schweregrad: low.
- **Einordnung:** SEO-Erfahrungswert (keine Google-Vorgabe); Regelursprung: OpenSEOSuite (übernommen und ggf. angepasst); Scoreprofile: keine.
- **Grenzen:** Erfahrungswert: Der Befund belegt weder eine Suchmaschinenvorgabe noch eine Rankingwirkung; Kontext und Seitentyp prüfen.
- **Vorgehen:** width- und height-Attribute setzen.
- **Implementierung:** [page_checks.py](../backend/app/audit/page_checks.py#L214)

## noarchive/nocache: Bing ersetzt sie durch AI-Preferences (`bing_legacy_ai_directives`)

- **Prüfung und Auslöser:** Die Seite nutzt noarchive oder nocache. Microsoft ersetzt sie für KI-Training und Grounding durch ai-training und ai-grounding (wirksam ab 1.2.2027, Frist zur Umstellung 1.3.2027). Wer Inhalte vom Grounding ausnehmen will, muss die neuen Angaben veröffentlichen und ab 15.12.2026 eine befristete Einstellung in den Bing Webmaster Tools setzen.
- **Bereich:** indexability; je URL; Schweregrad: low.
- **Einordnung:** SEO-Erfahrungswert (keine Google-Vorgabe); Regelursprung: SEO-Werkbank (nach dem Fork ergänzt); Scoreprofile: bing.
- **Grenzen:** Erfahrungswert: Der Befund belegt weder eine Suchmaschinenvorgabe noch eine Rankingwirkung; Kontext und Seitentyp prüfen.
- **Vorgehen:** Prüfen, ob die Angabe bewusst gesetzt ist, und in der Seite <meta name="Bingbot" content="ai-grounding:disallow"> (oder allow) ergänzen; Training lässt sich auch in robots.txt steuern.
- **Implementierung:** [page_checks.py](../backend/app/audit/page_checks.py#L120)

## Verlinkte URL durch robots.txt gesperrt (`blocked_by_robots`)

- **Prüfung und Auslöser:** Die Website verlinkt diese URL, robots.txt verbietet aber das Crawlen.
- **Bereich:** indexability; je URL; Schweregrad: low.
- **Einordnung:** Technisches Problem (kontextabhängig); Regelursprung: OpenSEOSuite (übernommen und ggf. angepasst); Scoreprofile: google, bing, brave.
- **Grenzen:** Technischer Befund: Zweck und beabsichtigte Indexierung berücksichtigen; eine Meldung ist kein automatischer Richtlinienverstoß.
- **Vorgehen:** URL in robots.txt freigeben, wenn sie gecrawlt werden soll, oder nicht mehr verlinken.
- **Implementierung:** [engine.py](../backend/app/crawler/engine.py#L181)

## Canonical zeigt auf nicht indexierbare URL (`canonical_broken`)

- **Prüfung und Auslöser:** Das Canonical-Ziel leitet weiter, liefert einen Fehler oder ist selbst nicht indexierbar.
- **Bereich:** indexability; je URL; Schweregrad: high.
- **Einordnung:** Technisches Problem (kontextabhängig); Regelursprung: OpenSEOSuite (übernommen und ggf. angepasst); Scoreprofile: google, bing.
- **Grenzen:** Technischer Befund: Zweck und beabsichtigte Indexierung berücksichtigen; eine Meldung ist kein automatischer Richtlinienverstoß.
- **Vorgehen:** Canonical auf eine endgültige, indexierbare 200-URL setzen.
- **Implementierung:** [analysis.py](../backend/app/audit/analysis.py#L435)

## Canonical-Kette (`canonical_chain`)

- **Prüfung und Auslöser:** Das Canonical-Ziel verweist selbst auf eine andere Canonical-URL.
- **Bereich:** indexability; je URL; Schweregrad: medium.
- **Einordnung:** Google-Empfehlung / Best Practice; Regelursprung: OpenSEOSuite (übernommen und ggf. angepasst); Scoreprofile: google.
- **Grenzen:** Empfehlung mit Kontext: Der Befund belegt weder eine Indexierung noch eine konkrete Rankingwirkung.
- **Vorgehen:** Jedes Duplikat direkt auf die endgültige Canonical-URL verweisen.
- **Implementierung:** [analysis.py](../backend/app/audit/analysis.py#L437)

## HTTPS-Seite verweist per Canonical auf HTTP (`canonical_https_to_http`)

- **Prüfung und Auslöser:** Eine HTTPS-URL mit gültigem Canonical auf eine HTTP-URL wird gemeldet; ein Abruf des Ziels ist nicht nötig.
- **Bereich:** indexability; je URL; Schweregrad: medium.
- **Einordnung:** SEO-Erfahrungswert (keine Google-Vorgabe); Regelursprung: SEO-Werkbank (nach dem Fork ergänzt); Scoreprofile: keine.
- **Grenzen:** Erfahrungswert: Der Befund belegt weder eine Suchmaschinenvorgabe noch eine Rankingwirkung; Kontext und Seitentyp prüfen.
- **Vorgehen:** Prüfe, ob die sichere Zieladresse verfügbar und als bevorzugte Version vorgesehen ist.
- **Implementierung:** [page_checks.py](../backend/app/audit/page_checks.py#L123)

## Ungültige Canonical-URL (`canonical_invalid`)

- **Prüfung und Auslöser:** Der Canonical-href ist leer oder keine gültige http(s)-URL.
- **Bereich:** indexability; je URL; Schweregrad: high.
- **Einordnung:** Technisches Problem (kontextabhängig); Regelursprung: OpenSEOSuite (übernommen und ggf. angepasst); Scoreprofile: google, bing.
- **Grenzen:** Technischer Befund: Zweck und beabsichtigte Indexierung berücksichtigen; eine Meldung ist kein automatischer Richtlinienverstoß.
- **Vorgehen:** Absolute, gültige URL verwenden.
- **Implementierung:** [page_checks.py](../backend/app/audit/page_checks.py#L140)

## Canonical-Tag fehlt (`canonical_missing`)

- **Prüfung und Auslöser:** Die Seite hat kein rel=canonical. Ohne Canonical können Parameter- oder Doppelversionen konkurrieren.
- **Bereich:** indexability; je URL; Schweregrad: low.
- **Einordnung:** SEO-Erfahrungswert (keine Google-Vorgabe); Regelursprung: OpenSEOSuite (übernommen und ggf. angepasst); Scoreprofile: bing.
- **Grenzen:** Erfahrungswert: Der Befund belegt weder eine Suchmaschinenvorgabe noch eine Rankingwirkung; Kontext und Seitentyp prüfen.
- **Vorgehen:** Selbstreferenzierende Canonical-URL ergänzen.
- **Implementierung:** [page_checks.py](../backend/app/audit/page_checks.py#L138)

## Mehrere Canonical-Tags (`canonical_multiple`)

- **Prüfung und Auslöser:** Es gibt mehr als ein rel=canonical; Suchmaschinen ignorieren dann womöglich alle.
- **Bereich:** indexability; je URL; Schweregrad: high.
- **Einordnung:** Google-Empfehlung / Best Practice; Regelursprung: OpenSEOSuite (übernommen und ggf. angepasst); Scoreprofile: google, bing.
- **Grenzen:** Empfehlung mit Kontext: Der Befund belegt weder eine Indexierung noch eine konkrete Rankingwirkung.
- **Vorgehen:** Genau ein Canonical-Tag behalten.
- **Implementierung:** [page_checks.py](../backend/app/audit/page_checks.py#L135)

## Canonical verweist auf Weiterleitung (`canonical_to_redirect`)

- **Prüfung und Auslöser:** Ein gecrawltes Canonical-Ziel antwortet mit 301, 302, 303, 307 oder 308 und hat ein Weiterleitungsziel.
- **Bereich:** indexability; je URL; Schweregrad: low.
- **Einordnung:** SEO-Erfahrungswert (keine Google-Vorgabe); Regelursprung: SEO-Werkbank (nach dem Fork ergänzt); Scoreprofile: keine.
- **Grenzen:** Erfahrungswert: Der Befund belegt weder eine Suchmaschinenvorgabe noch eine Rankingwirkung; Kontext und Seitentyp prüfen.
- **Vorgehen:** Das beabsichtigte Canonical-Ziel prüfen und gegebenenfalls direkt angeben.
- **Implementierung:** [analysis.py](../backend/app/audit/analysis.py#L433)

## Seite per Canonical auf andere URL verwiesen (`canonicalised`)

- **Prüfung und Auslöser:** Das Canonical zeigt auf eine andere URL; diese Seite wird voraussichtlich nicht indexiert. In Ordnung, wenn gewollt.
- **Bereich:** indexability; je URL; Schweregrad: low.
- **Einordnung:** SEO-Erfahrungswert (keine Google-Vorgabe); Regelursprung: OpenSEOSuite (übernommen und ggf. angepasst); Scoreprofile: keine.
- **Grenzen:** Erfahrungswert: Der Befund belegt weder eine Suchmaschinenvorgabe noch eine Rankingwirkung; Kontext und Seitentyp prüfen.
- **Vorgehen:** Prüfen, ob das Canonical-Ziel die bevorzugte Version ist.
- **Implementierung:** [page_checks.py](../backend/app/audit/page_checks.py#L70)

## www und ohne www liefern beide Inhalte (`host_variants`)

- **Prüfung und Auslöser:** Beide Host-Varianten antworten mit 200 ohne Weiterleitung; die Website existiert doppelt.
- **Bereich:** indexability; websiteweit; Schweregrad: medium.
- **Einordnung:** SEO-Erfahrungswert (keine Google-Vorgabe); Regelursprung: OpenSEOSuite (übernommen und ggf. angepasst); Scoreprofile: keine.
- **Grenzen:** Erfahrungswert: Der Befund belegt weder eine Suchmaschinenvorgabe noch eine Rankingwirkung; Kontext und Seitentyp prüfen.
- **Vorgehen:** Eine Variante per 301 auf die andere weiterleiten.
- **Implementierung:** [analysis.py](../backend/app/audit/analysis.py#L567)

## Seite steht auf noindex (`noindex`)

- **Prüfung und Auslöser:** Ein Robots-Meta-Tag oder X-Robots-Tag-Header verbietet die Indexierung. In Ordnung, wenn gewollt.
- **Bereich:** indexability; je URL; Schweregrad: low.
- **Einordnung:** Technisches Problem (kontextabhängig); Regelursprung: OpenSEOSuite (übernommen und ggf. angepasst); Scoreprofile: google, bing, brave.
- **Grenzen:** Technischer Befund: Zweck und beabsichtigte Indexierung berücksichtigen; eine Meldung ist kein automatischer Richtlinienverstoß.
- **Vorgehen:** noindex entfernen, wenn die Seite in der Suche erscheinen soll.
- **Implementierung:** [page_checks.py](../backend/app/audit/page_checks.py#L31), [analysis.py](../backend/app/audit/analysis.py#L434), [geo.py](../backend/app/audit/geo.py#L135)

## Seite mit nofollow-Direktive (`page_nofollow`)

- **Prüfung und Auslöser:** Das Robots-Meta-Tag oder der X-Robots-Tag enthält nofollow oder none; die Angabe kann absichtlich sein.
- **Bereich:** indexability; je URL; Schweregrad: low.
- **Einordnung:** SEO-Erfahrungswert (keine Google-Vorgabe); Regelursprung: SEO-Werkbank (nach dem Fork ergänzt); Scoreprofile: keine.
- **Grenzen:** Erfahrungswert: Der Befund belegt weder eine Suchmaschinenvorgabe noch eine Rankingwirkung; Kontext und Seitentyp prüfen.
- **Vorgehen:** Prüfen, ob die Direktive absichtlich für diese Seite gesetzt ist.
- **Implementierung:** [page_checks.py](../backend/app/audit/page_checks.py#L117)

## Paginierte Seite per Canonical auf andere Seite (`pagination_canonical`)

- **Prüfung und Auslöser:** Eine paginierte URL (Seite 2+) verweist ihr Canonical woandershin; tiefere Einträge bleiben so evtl. unsichtbar.
- **Bereich:** indexability; je URL; Schweregrad: low.
- **Einordnung:** SEO-Erfahrungswert (keine Google-Vorgabe); Regelursprung: OpenSEOSuite (übernommen und ggf. angepasst); Scoreprofile: keine.
- **Grenzen:** Erfahrungswert: Der Befund belegt weder eine Suchmaschinenvorgabe noch eine Rankingwirkung; Kontext und Seitentyp prüfen.
- **Vorgehen:** Auf paginierten Seiten selbstreferenzierende Canonicals verwenden.
- **Implementierung:** [page_checks.py](../backend/app/audit/page_checks.py#L144)

## robots.txt sperrt Bingbot, den Crawler dieser Werkbank aber nicht (`robots_bingbot_blocked`)

- **Prüfung und Auslöser:** Die Startseite ist für Bingbot gesperrt, für den Crawler der Werkbank aber erreichbar. Bing kann die Website dann nicht crawlen.
- **Bereich:** indexability; websiteweit; Schweregrad: high.
- **Einordnung:** SEO-Erfahrungswert (keine Google-Vorgabe); Regelursprung: SEO-Werkbank (nach dem Fork ergänzt); Scoreprofile: bing.
- **Grenzen:** Erfahrungswert: Der Befund belegt weder eine Suchmaschinenvorgabe noch eine Rankingwirkung; Kontext und Seitentyp prüfen.
- **Vorgehen:** Die Bingbot-spezifische Disallow-Regel prüfen und entfernen, wenn die Seite in Bing und Copilot erscheinen soll.
- **Implementierung:** [analysis.py](../backend/app/audit/analysis.py#L545)

## Bingbot-Gruppe in robots.txt ohne die allgemeinen Sperren (`robots_bingbot_group_incomplete`)

- **Prüfung und Auslöser:** robots.txt hat eine eigene Bingbot-Gruppe, in der Disallow-Regeln der allgemeinen Gruppe (User-agent: *) fehlen. Laut Bing ignoriert Bingbot die allgemeine Gruppe, sobald es eine eigene findet, und crawlt diese Pfade dann.
- **Bereich:** indexability; websiteweit; Schweregrad: medium.
- **Einordnung:** SEO-Erfahrungswert (keine Google-Vorgabe); Regelursprung: SEO-Werkbank (nach dem Fork ergänzt); Scoreprofile: bing.
- **Grenzen:** Erfahrungswert: Der Befund belegt weder eine Suchmaschinenvorgabe noch eine Rankingwirkung; Kontext und Seitentyp prüfen.
- **Vorgehen:** Alle gewünschten Disallow-Regeln auch in die Bingbot-Gruppe übernehmen oder die Bingbot-Gruppe entfernen.
- **Implementierung:** [analysis.py](../backend/app/audit/analysis.py#L547)

## robots.txt sperrt die ganze Website (`robots_blocks_site`)

- **Prüfung und Auslöser:** robots.txt verbietet das Crawlen der Startseite; Suchmaschinen können die Website nicht crawlen.
- **Bereich:** indexability; websiteweit; Schweregrad: critical.
- **Einordnung:** Technisches Problem (kontextabhängig); Regelursprung: OpenSEOSuite (übernommen und ggf. angepasst); Scoreprofile: google, bing, brave.
- **Grenzen:** Technischer Befund: Zweck und beabsichtigte Indexierung berücksichtigen; eine Meldung ist kein automatischer Richtlinienverstoß.
- **Vorgehen:** Die pauschale Regel 'Disallow: /' entfernen (oft ein Überbleibsel aus der Testumgebung).
- **Implementierung:** [analysis.py](../backend/app/audit/analysis.py#L533)

## robots.txt sperrt Googlebot, den Crawler dieser Werkbank aber nicht (`robots_googlebot_blocked`)

- **Prüfung und Auslöser:** Die Startseite ist für Googlebot gesperrt, für den Crawler der Werkbank aber erreichbar. Brave Search crawlt nur, was Googlebot crawlen darf, und folgt damit der Googlebot-Sperre; dieser Crawl zeigt die Sperre sonst nicht.
- **Bereich:** indexability; websiteweit; Schweregrad: high.
- **Einordnung:** SEO-Erfahrungswert (keine Google-Vorgabe); Regelursprung: SEO-Werkbank (nach dem Fork ergänzt); Scoreprofile: brave.
- **Grenzen:** Erfahrungswert: Der Befund belegt weder eine Suchmaschinenvorgabe noch eine Rankingwirkung; Kontext und Seitentyp prüfen.
- **Vorgehen:** Die Googlebot-spezifische Disallow-Regel prüfen und entfernen, wenn die Seite in Google und Brave Search erscheinen soll.
- **Implementierung:** [analysis.py](../backend/app/audit/analysis.py#L543)

## robots.txt nicht gefunden (`robots_missing`)

- **Prüfung und Auslöser:** Es gibt keine robots.txt. Sie ist optional, aber der übliche Ort für Sitemap-Angaben.
- **Bereich:** indexability; websiteweit; Schweregrad: low.
- **Einordnung:** SEO-Erfahrungswert (keine Google-Vorgabe); Regelursprung: OpenSEOSuite (übernommen und ggf. angepasst); Scoreprofile: keine.
- **Grenzen:** Erfahrungswert: Der Befund belegt weder eine Suchmaschinenvorgabe noch eine Rankingwirkung; Kontext und Seitentyp prüfen.
- **Vorgehen:** /robots.txt anlegen und die XML-Sitemap darin angeben.
- **Implementierung:** [analysis.py](../backend/app/audit/analysis.py#L537)

## robots.txt mit Syntaxfehlern (`robots_syntax`)

- **Prüfung und Auslöser:** Einige Zeilen in robots.txt sind keine gültigen Anweisungen und werden ignoriert.
- **Bereich:** indexability; websiteweit; Schweregrad: low.
- **Einordnung:** SEO-Erfahrungswert (keine Google-Vorgabe); Regelursprung: OpenSEOSuite (übernommen und ggf. angepasst); Scoreprofile: keine.
- **Grenzen:** Erfahrungswert: Der Befund belegt weder eine Suchmaschinenvorgabe noch eine Rankingwirkung; Kontext und Seitentyp prüfen.
- **Vorgehen:** Die in den Details genannten Zeilen korrigieren.
- **Implementierung:** [analysis.py](../backend/app/audit/analysis.py#L539)

## robots.txt liefert Serverfehler (`robots_unreachable`)

- **Prüfung und Auslöser:** robots.txt antwortet mit 5xx. Suchmaschinen werten das als 'nichts crawlen'.
- **Bereich:** indexability; websiteweit; Schweregrad: high.
- **Einordnung:** Technisches Problem (kontextabhängig); Regelursprung: OpenSEOSuite (übernommen und ggf. angepasst); Scoreprofile: google, bing.
- **Grenzen:** Technischer Befund: Zweck und beabsichtigte Indexierung berücksichtigen; eine Meldung ist kein automatischer Richtlinienverstoß.
- **Vorgehen:** /robots.txt mit 200 ausliefern (oder 404, wenn es keine Regeln gibt).
- **Implementierung:** [analysis.py](../backend/app/audit/analysis.py#L535)

## hreflang zeigt auf nicht indexierbare URL (`hreflang_broken`)

- **Prüfung und Auslöser:** Eine alternative URL leitet weiter, liefert einen Fehler oder ist noindex/anders kanonisiert.
- **Bereich:** international; je URL; Schweregrad: high.
- **Einordnung:** Google-Empfehlung / Best Practice; Regelursprung: OpenSEOSuite (übernommen und ggf. angepasst); Scoreprofile: google.
- **Grenzen:** Empfehlung mit Kontext: Der Befund belegt weder eine Indexierung noch eine konkrete Rankingwirkung.
- **Vorgehen:** hreflang nur auf indexierbare 200-URLs setzen.
- **Implementierung:** [analysis.py](../backend/app/audit/analysis.py#L506)

## Widersprüchliche hreflang-Angaben (`hreflang_conflict`)

- **Prüfung und Auslöser:** Derselbe Sprachcode zeigt auf mehrere URLs.
- **Bereich:** international; je URL; Schweregrad: medium.
- **Einordnung:** Google-Empfehlung / Best Practice; Regelursprung: OpenSEOSuite (übernommen und ggf. angepasst); Scoreprofile: google.
- **Grenzen:** Empfehlung mit Kontext: Der Befund belegt weder eine Indexierung noch eine konkrete Rankingwirkung.
- **Vorgehen:** Eine URL pro Sprache/Region verwenden.
- **Implementierung:** [page_checks.py](../backend/app/audit/page_checks.py#L254)

## Abweichende hreflang-Alternativen (`hreflang_inconsistent_set`)

- **Prüfung und Auslöser:** Zwei abgerufene Sprachvarianten mit eigenen hreflang-Angaben nennen unterschiedliche Mengen aus Sprache und Ziel-URL.
- **Bereich:** international; je URL; Schweregrad: low.
- **Einordnung:** SEO-Erfahrungswert (keine Google-Vorgabe); Regelursprung: SEO-Werkbank (nach dem Fork ergänzt); Scoreprofile: keine.
- **Grenzen:** Erfahrungswert: Der Befund belegt weder eine Suchmaschinenvorgabe noch eine Rankingwirkung; Kontext und Seitentyp prüfen.
- **Vorgehen:** Die Sprachvarianten vergleichen und fehlende oder abweichende Zuordnungen prüfen.
- **Implementierung:** [analysis.py](../backend/app/audit/analysis.py#L518)

## Ungültiger hreflang-Wert (`hreflang_invalid`)

- **Prüfung und Auslöser:** Ein hreflang-Wert ist keine gültige Sprache (ISO 639-1) mit optionaler Region (ISO 3166-1).
- **Bereich:** international; je URL; Schweregrad: high.
- **Einordnung:** Google-Empfehlung / Best Practice; Regelursprung: OpenSEOSuite (übernommen und ggf. angepasst); Scoreprofile: google.
- **Grenzen:** Empfehlung mit Kontext: Der Befund belegt weder eine Indexierung noch eine konkrete Rankingwirkung.
- **Vorgehen:** Werte wie de, de-AT oder x-default verwenden.
- **Implementierung:** [page_checks.py](../backend/app/audit/page_checks.py#L248)

## html lang weicht von hreflang ab (`hreflang_lang_mismatch`)

- **Prüfung und Auslöser:** Das lang-Attribut der Seite passt nicht zu ihrer eigenen hreflang-Sprache.
- **Bereich:** international; je URL; Schweregrad: low.
- **Einordnung:** SEO-Erfahrungswert (keine Google-Vorgabe); Regelursprung: OpenSEOSuite (übernommen und ggf. angepasst); Scoreprofile: keine.
- **Grenzen:** Erfahrungswert: Der Befund belegt weder eine Suchmaschinenvorgabe noch eine Rankingwirkung; Kontext und Seitentyp prüfen.
- **Vorgehen:** Beide Werte angleichen.
- **Implementierung:** [page_checks.py](../backend/app/audit/page_checks.py#L259)

## hreflang-Rückverweis fehlt (`hreflang_no_return`)

- **Prüfung und Auslöser:** Die Seite verweist auf eine Alternative, die nicht zurückverlinkt. Angaben müssen gegenseitig sein.
- **Bereich:** international; je URL; Schweregrad: medium.
- **Einordnung:** Google-Empfehlung / Best Practice; Regelursprung: OpenSEOSuite (übernommen und ggf. angepasst); Scoreprofile: google.
- **Grenzen:** Empfehlung mit Kontext: Der Befund belegt weder eine Indexierung noch eine konkrete Rankingwirkung.
- **Vorgehen:** Passenden hreflang-Link auf der alternativen Seite ergänzen.
- **Implementierung:** [analysis.py](../backend/app/audit/analysis.py#L504)

## Selbstreferenzierendes hreflang fehlt (`hreflang_no_self`)

- **Prüfung und Auslöser:** Die Seite nennt Alternativen, aber nicht sich selbst.
- **Bereich:** international; je URL; Schweregrad: low.
- **Einordnung:** SEO-Erfahrungswert (keine Google-Vorgabe); Regelursprung: OpenSEOSuite (übernommen und ggf. angepasst); Scoreprofile: keine.
- **Grenzen:** Erfahrungswert: Der Befund belegt weder eine Suchmaschinenvorgabe noch eine Rankingwirkung; Kontext und Seitentyp prüfen.
- **Vorgehen:** hreflang-Eintrag für die eigene URL ergänzen.
- **Implementierung:** [page_checks.py](../backend/app/audit/page_checks.py#L257)

## hreflang x-default fehlt (`hreflang_no_x_default`)

- **Prüfung und Auslöser:** Für Nutzer mit nicht passender Sprache ist kein x-default angegeben.
- **Bereich:** international; je URL; Schweregrad: low.
- **Einordnung:** SEO-Erfahrungswert (keine Google-Vorgabe); Regelursprung: OpenSEOSuite (übernommen und ggf. angepasst); Scoreprofile: keine.
- **Grenzen:** Erfahrungswert: Der Befund belegt weder eine Suchmaschinenvorgabe noch eine Rankingwirkung; Kontext und Seitentyp prüfen.
- **Vorgehen:** hreflang="x-default" ergänzen.
- **Implementierung:** [page_checks.py](../backend/app/audit/page_checks.py#L261)

## Doppelte Seiten über Sprachversionen (`intl_duplicate`)

- **Prüfung und Auslöser:** Seiten in verschiedenen Sprachbereichen haben denselben Inhalt und sind nicht per hreflang verbunden.
- **Bereich:** international; je URL; Schweregrad: medium.
- **Einordnung:** SEO-Erfahrungswert (keine Google-Vorgabe); Regelursprung: OpenSEOSuite (übernommen und ggf. angepasst); Scoreprofile: keine.
- **Grenzen:** Erfahrungswert: Der Befund belegt weder eine Suchmaschinenvorgabe noch eine Rankingwirkung; Kontext und Seitentyp prüfen.
- **Vorgehen:** Inhalte übersetzen oder die Versionen per hreflang verbinden.
- **Implementierung:** [analysis.py](../backend/app/audit/analysis.py#L527)

## lang-Attribut fehlt (`lang_missing`)

- **Prüfung und Auslöser:** Das <html>-Element hat kein lang-Attribut.
- **Bereich:** international; je URL; Schweregrad: low.
- **Einordnung:** SEO-Erfahrungswert (keine Google-Vorgabe); Regelursprung: OpenSEOSuite (übernommen und ggf. angepasst); Scoreprofile: keine.
- **Grenzen:** Erfahrungswert: Der Befund belegt weder eine Suchmaschinenvorgabe noch eine Rankingwirkung; Kontext und Seitentyp prüfen.
- **Vorgehen:** Z. B. <html lang="de"> ergänzen.
- **Implementierung:** [page_checks.py](../backend/app/audit/page_checks.py#L237)

## Gleicher Ankertext für verschiedene Ziele (`ambiguous_internal_anchor`)

- **Prüfung und Auslöser:** Ein normalisierter interner Ankertext mit mindestens drei Zeichen verweist auf mindestens zwei unterschiedliche Ziel-URLs.
- **Bereich:** links; je URL; Schweregrad: low.
- **Einordnung:** SEO-Erfahrungswert (keine Google-Vorgabe); Regelursprung: SEO-Werkbank (nach dem Fork ergänzt); Scoreprofile: keine.
- **Grenzen:** Erfahrungswert: Der Befund belegt weder eine Suchmaschinenvorgabe noch eine Rankingwirkung; Kontext und Seitentyp prüfen.
- **Vorgehen:** Ankertexte im Kontext prüfen; identische Navigationsbegriffe können beabsichtigt sein.
- **Implementierung:** [analysis.py](../backend/app/audit/analysis.py#L291)

## Defekte externe Links (`broken_external_link`)

- **Prüfung und Auslöser:** Die Seite verlinkt externe URLs mit Fehler. Manche Websites sperren automatische Prüfungen; manuell gegenprüfen.
- **Bereich:** links; je URL; Schweregrad: medium.
- **Einordnung:** SEO-Erfahrungswert (keine Google-Vorgabe); Regelursprung: OpenSEOSuite (übernommen und ggf. angepasst); Scoreprofile: keine.
- **Grenzen:** Erfahrungswert: Der Befund belegt weder eine Suchmaschinenvorgabe noch eine Rankingwirkung; Kontext und Seitentyp prüfen.
- **Vorgehen:** Tote Links aktualisieren oder entfernen.
- **Implementierung:** [analysis.py](../backend/app/audit/analysis.py#L297)

## Defekte interne Links (`broken_internal_link`)

- **Prüfung und Auslöser:** Die Seite verlinkt interne URLs, die einen Fehler liefern (4xx/5xx oder nicht erreichbar).
- **Bereich:** links; je URL; Schweregrad: critical.
- **Einordnung:** Technisches Problem (kontextabhängig); Regelursprung: OpenSEOSuite (übernommen und ggf. angepasst); Scoreprofile: google, bing.
- **Grenzen:** Technischer Befund: Zweck und beabsichtigte Indexierung berücksichtigen; eine Meldung ist kein automatischer Richtlinienverstoß.
- **Vorgehen:** Aufgeführte Links korrigieren oder entfernen bzw. Zielseiten wiederherstellen/weiterleiten.
- **Implementierung:** [analysis.py](../backend/app/audit/analysis.py#L294)

## Links ohne Ankertext (`empty_anchor`)

- **Prüfung und Auslöser:** Einige Links haben weder Text noch Bild-Alt-Text und liefern keinen Kontext.
- **Bereich:** links; je URL; Schweregrad: low.
- **Einordnung:** Google-Empfehlung / Best Practice; Regelursprung: OpenSEOSuite (übernommen und ggf. angepasst); Scoreprofile: google, bing.
- **Grenzen:** Empfehlung mit Kontext: Der Befund belegt weder eine Indexierung noch eine konkrete Rankingwirkung.
- **Vorgehen:** Beschreibenden Ankertext oder Alt-Text ergänzen.
- **Implementierung:** [page_checks.py](../backend/app/audit/page_checks.py#L242)

## Interner Link von HTTPS auf HTTP (`internal_https_to_http`)

- **Prüfung und Auslöser:** Eine gecrawlte HTTPS-Seite enthält einen internen Link auf eine HTTP-URL, auch wenn das Linkziel nicht gecrawlt wurde.
- **Bereich:** links; je URL; Schweregrad: low.
- **Einordnung:** SEO-Erfahrungswert (keine Google-Vorgabe); Regelursprung: SEO-Werkbank (nach dem Fork ergänzt); Scoreprofile: keine.
- **Grenzen:** Erfahrungswert: Der Befund belegt weder eine Suchmaschinenvorgabe noch eine Rankingwirkung; Kontext und Seitentyp prüfen.
- **Vorgehen:** Prüfen, ob ein direkter Link auf die gewünschte HTTPS-Adresse möglich ist.
- **Implementierung:** [analysis.py](../backend/app/audit/analysis.py#L277)

## Interne Links auf Weiterleitungen (`link_to_redirect`)

- **Prüfung und Auslöser:** Die Seite verlinkt interne URLs, die weiterleiten. Der Link funktioniert, kostet aber einen Umweg.
- **Bereich:** links; je URL; Schweregrad: low.
- **Einordnung:** Google-Empfehlung / Best Practice; Regelursprung: OpenSEOSuite (übernommen und ggf. angepasst); Scoreprofile: google.
- **Grenzen:** Empfehlung mit Kontext: Der Befund belegt weder eine Indexierung noch eine konkrete Rankingwirkung.
- **Vorgehen:** Links direkt auf die End-URL setzen.
- **Implementierung:** [analysis.py](../backend/app/audit/analysis.py#L299)

## Interne Links mit rel=nofollow (`nofollow_internal`)

- **Prüfung und Auslöser:** Interne Links sind nofollow und geben innerhalb der eigenen Website keine Signale weiter.
- **Bereich:** links; je URL; Schweregrad: low.
- **Einordnung:** SEO-Erfahrungswert (keine Google-Vorgabe); Regelursprung: OpenSEOSuite (übernommen und ggf. angepasst); Scoreprofile: keine.
- **Grenzen:** Erfahrungswert: Der Befund belegt weder eine Suchmaschinenvorgabe noch eine Rankingwirkung; Kontext und Seitentyp prüfen.
- **Vorgehen:** rel=nofollow bei internen Links entfernen, sofern es keinen besonderen Grund gibt.
- **Implementierung:** [engine.py](../backend/app/crawler/engine.py#L273)

## Ein interner dofollow-Eingangslink (`one_dofollow_inlink`)

- **Prüfung und Auslöser:** Eine indexierbare URL hat genau einen erfassten internen Eingangslink ohne nofollow. Nur der gecrawlte Linkgraph zählt.
- **Bereich:** links; je URL; Schweregrad: low.
- **Einordnung:** SEO-Erfahrungswert (keine Google-Vorgabe); Regelursprung: SEO-Werkbank (nach dem Fork ergänzt); Scoreprofile: keine.
- **Grenzen:** Erfahrungswert: Der Befund belegt weder eine Suchmaschinenvorgabe noch eine Rankingwirkung; Kontext und Seitentyp prüfen.
- **Vorgehen:** Verlinkung im Kontext prüfen; ein einzelner Link ist nicht automatisch ein Fehler.
- **Implementierung:** [analysis.py](../backend/app/audit/analysis.py#L284)

## Nur interne nofollow-Eingangslinks (`only_nofollow_inlinks`)

- **Prüfung und Auslöser:** Eine indexierbare URL hat mindestens einen internen Eingangslink und alle erfassten Eingangslinks sind nofollow. Nur der gecrawlte Linkgraph zählt.
- **Bereich:** links; je URL; Schweregrad: low.
- **Einordnung:** SEO-Erfahrungswert (keine Google-Vorgabe); Regelursprung: SEO-Werkbank (nach dem Fork ergänzt); Scoreprofile: keine.
- **Grenzen:** Erfahrungswert: Der Befund belegt weder eine Suchmaschinenvorgabe noch eine Rankingwirkung; Kontext und Seitentyp prüfen.
- **Vorgehen:** Prüfen, ob die Auszeichnung beabsichtigt ist; Crawl-Abdeckung beachten.
- **Implementierung:** [analysis.py](../backend/app/audit/analysis.py#L282)

## Viewport-Meta-Tag fehlt (`viewport_missing`)

- **Prüfung und Auslöser:** Ohne Viewport-Tag erscheint die Seite auf Smartphones als verkleinerte Desktopseite.
- **Bereich:** mobile; je URL; Schweregrad: high.
- **Einordnung:** Google-Empfehlung / Best Practice; Regelursprung: OpenSEOSuite (übernommen und ggf. angepasst); Scoreprofile: google.
- **Grenzen:** Empfehlung mit Kontext: Der Befund belegt weder eine Indexierung noch eine konkrete Rankingwirkung.
- **Vorgehen:** <meta name="viewport" content="width=device-width, initial-scale=1"> ergänzen.
- **Implementierung:** [page_checks.py](../backend/app/audit/page_checks.py#L223)

## Viewport nicht mobilfreundlich (`viewport_not_responsive`)

- **Prüfung und Auslöser:** Das Viewport-Tag nutzt eine feste Breite oder verhindert Zoomen.
- **Bereich:** mobile; je URL; Schweregrad: medium.
- **Einordnung:** Google-Empfehlung / Best Practice; Regelursprung: OpenSEOSuite (übernommen und ggf. angepasst); Scoreprofile: google.
- **Grenzen:** Empfehlung mit Kontext: Der Befund belegt weder eine Indexierung noch eine konkrete Rankingwirkung.
- **Vorgehen:** width=device-width verwenden und user-scalable=no nicht setzen.
- **Implementierung:** [page_checks.py](../backend/app/audit/page_checks.py#L225)

## Sehr großes HTML-Dokument (`html_too_large`)

- **Prüfung und Auslöser:** Das HTML-Dokument ist größer als 1 MB; das bremst das Parsen und verschwendet Crawl-Budget.
- **Bereich:** performance; je URL; Schweregrad: medium.
- **Einordnung:** SEO-Erfahrungswert (keine Google-Vorgabe); Regelursprung: OpenSEOSuite (übernommen und ggf. angepasst); Scoreprofile: keine.
- **Grenzen:** Erfahrungswert: Der Befund belegt weder eine Suchmaschinenvorgabe noch eine Rankingwirkung; Kontext und Seitentyp prüfen.
- **Vorgehen:** Inline-Daten/Skripte entfernen, lange Listen paginieren und ungenutztes Markup streichen.
- **Implementierung:** [page_checks.py](../backend/app/audit/page_checks.py#L105)

## Viele renderblockierende Skripte (`render_blocking`)

- **Prüfung und Auslöser:** Mehr als drei synchrone Skripte im <head> verzögern die erste Darstellung.
- **Bereich:** performance; je URL; Schweregrad: low.
- **Einordnung:** SEO-Erfahrungswert (keine Google-Vorgabe); Regelursprung: OpenSEOSuite (übernommen und ggf. angepasst); Scoreprofile: keine.
- **Grenzen:** Erfahrungswert: Der Befund belegt weder eine Suchmaschinenvorgabe noch eine Rankingwirkung; Kontext und Seitentyp prüfen.
- **Vorgehen:** defer/async ergänzen oder Skripte ans Ende von <body> verschieben.
- **Implementierung:** [page_checks.py](../backend/app/audit/page_checks.py#L235)

## Langsame Serverantwort (`slow_response`)

- **Prüfung und Auslöser:** Die Zeit bis zum ersten Byte lag beim Crawl über 1,5 Sekunden (von diesem Rechner aus gemessen).
- **Bereich:** performance; je URL; Schweregrad: medium.
- **Einordnung:** SEO-Erfahrungswert (keine Google-Vorgabe); Regelursprung: OpenSEOSuite (übernommen und ggf. angepasst); Scoreprofile: keine.
- **Grenzen:** Erfahrungswert: Der Befund belegt weder eine Suchmaschinenvorgabe noch eine Rankingwirkung; Kontext und Seitentyp prüfen.
- **Vorgehen:** Caching ergänzen, Datenbankabfragen optimieren oder ein CDN nutzen. Mit dem PageSpeed-Modul gegenprüfen.
- **Implementierung:** [page_checks.py](../backend/app/audit/page_checks.py#L103)

## HTML-Antwort ohne Textkompression (`text_uncompressed`)

- **Prüfung und Auslöser:** Eine vollständige erfolgreiche HTML-Antwort ab 1.024 Bytes ohne Content-Encoding oder mit identity wird gemeldet. gzip und Brotli gelten beide als Kompression.
- **Bereich:** performance; je URL; Schweregrad: low.
- **Einordnung:** SEO-Erfahrungswert (keine Google-Vorgabe); Regelursprung: SEO-Werkbank (nach dem Fork ergänzt); Scoreprofile: keine.
- **Grenzen:** Erfahrungswert: Der Befund belegt weder eine Suchmaschinenvorgabe noch eine Rankingwirkung; Kontext und Seitentyp prüfen.
- **Vorgehen:** Kompression für geeignete Textantworten prüfen; gzip und Brotli sind mögliche Verfahren.
- **Implementierung:** [page_checks.py](../backend/app/audit/page_checks.py#L127)

## Meta-Refresh-Weiterleitung (`meta_refresh`)

- **Prüfung und Auslöser:** Die Seite nutzt <meta http-equiv="refresh">; das ist langsamer und unzuverlässiger als eine HTTP-Weiterleitung.
- **Bereich:** redirects; je URL; Schweregrad: medium.
- **Einordnung:** SEO-Erfahrungswert (keine Google-Vorgabe); Regelursprung: OpenSEOSuite (übernommen und ggf. angepasst); Scoreprofile: keine.
- **Grenzen:** Erfahrungswert: Der Befund belegt weder eine Suchmaschinenvorgabe noch eine Rankingwirkung; Kontext und Seitentyp prüfen.
- **Vorgehen:** Durch eine serverseitige 301-Weiterleitung ersetzen.
- **Implementierung:** [page_checks.py](../backend/app/audit/page_checks.py#L113)

## Weiterleitung auf defekte URL (`redirect_broken`)

- **Prüfung und Auslöser:** Die Weiterleitung endet auf einer URL, die einen Fehler liefert.
- **Bereich:** redirects; je URL; Schweregrad: high.
- **Einordnung:** Technisches Problem (kontextabhängig); Regelursprung: OpenSEOSuite (übernommen und ggf. angepasst); Scoreprofile: google.
- **Grenzen:** Technischer Befund: Zweck und beabsichtigte Indexierung berücksichtigen; eine Meldung ist kein automatischer Richtlinienverstoß.
- **Vorgehen:** Weiterleitungsziel auf eine funktionierende Seite ändern.
- **Implementierung:** [analysis.py](../backend/app/audit/analysis.py#L224)

## Weiterleitungskette (`redirect_chain`)

- **Prüfung und Auslöser:** Die URL leitet mehrfach weiter, bevor sie ihr Ziel erreicht. Jeder Schritt bremst Nutzer und Crawler.
- **Bereich:** redirects; je URL; Schweregrad: medium.
- **Einordnung:** Google-Empfehlung / Best Practice; Regelursprung: OpenSEOSuite (übernommen und ggf. angepasst); Scoreprofile: google.
- **Grenzen:** Empfehlung mit Kontext: Der Befund belegt weder eine Indexierung noch eine konkrete Rankingwirkung.
- **Vorgehen:** Die erste URL direkt auf das endgültige Ziel weiterleiten.
- **Implementierung:** [analysis.py](../backend/app/audit/analysis.py#L222)

## Weiterleitung von HTTPS auf HTTP (`redirect_https_to_http`)

- **Prüfung und Auslöser:** Eine gecrawlte HTTPS-URL leitet direkt auf eine HTTP-URL weiter.
- **Bereich:** redirects; je URL; Schweregrad: medium.
- **Einordnung:** SEO-Erfahrungswert (keine Google-Vorgabe); Regelursprung: SEO-Werkbank (nach dem Fork ergänzt); Scoreprofile: keine.
- **Grenzen:** Erfahrungswert: Der Befund belegt weder eine Suchmaschinenvorgabe noch eine Rankingwirkung; Kontext und Seitentyp prüfen.
- **Vorgehen:** Weiterleitungsziel und beabsichtigtes Protokoll prüfen.
- **Implementierung:** [analysis.py](../backend/app/audit/analysis.py#L307)

## Weiterleitungsschleife (`redirect_loop`)

- **Prüfung und Auslöser:** Die Weiterleitung führt zurück zu einer bereits besuchten URL und endet nie.
- **Bereich:** redirects; je URL; Schweregrad: critical.
- **Einordnung:** Technisches Problem (kontextabhängig); Regelursprung: OpenSEOSuite (übernommen und ggf. angepasst); Scoreprofile: google.
- **Grenzen:** Technischer Befund: Zweck und beabsichtigte Indexierung berücksichtigen; eine Meldung ist kein automatischer Richtlinienverstoß.
- **Vorgehen:** Weiterleitungsregeln so korrigieren, dass die URL in einem Schritt auf einer 200-Seite endet.
- **Implementierung:** [analysis.py](../backend/app/audit/analysis.py#L219)

## Temporäre Weiterleitung (302/303/307) (`redirect_temporary`)

- **Prüfung und Auslöser:** Eine temporäre Weiterleitung überträgt Signale nicht zuverlässig auf das Ziel.
- **Bereich:** redirects; je URL; Schweregrad: low.
- **Einordnung:** SEO-Erfahrungswert (keine Google-Vorgabe); Regelursprung: OpenSEOSuite (übernommen und ggf. angepasst); Scoreprofile: bing.
- **Grenzen:** Erfahrungswert: Der Befund belegt weder eine Suchmaschinenvorgabe noch eine Rankingwirkung; Kontext und Seitentyp prüfen.
- **Vorgehen:** 301 oder 308 verwenden, wenn der Umzug dauerhaft ist.
- **Implementierung:** [engine.py](../backend/app/crawler/engine.py#L204)

## Nicht erreichbare CSS-Datei (`broken_css_resource`)

- **Prüfung und Auslöser:** Eingebundene CSS-Dateien werden begrenzt und unter Beachtung von robots.txt abgerufen. Ein bestätigter HTTP-Fehler löst den Befund aus; 401, 403, 405, 406, 429 und 999 bleiben unbewertet.
- **Bereich:** resources; je URL; Schweregrad: medium.
- **Einordnung:** SEO-Erfahrungswert (keine Google-Vorgabe); Regelursprung: SEO-Werkbank (nach dem Fork ergänzt); Scoreprofile: keine.
- **Grenzen:** Erfahrungswert: Der Befund belegt weder eine Suchmaschinenvorgabe noch eine Rankingwirkung; Kontext und Seitentyp prüfen.
- **Vorgehen:** Datei und Einbindung prüfen; automatische Abrufe können blockiert werden.
- **Implementierung:** Im zusammengesetzten Crawl- oder Parser-Ergebnis; im Quellcode nach der Regel-ID suchen.

## Nicht erreichbare JavaScript-Datei (`broken_js_resource`)

- **Prüfung und Auslöser:** Eingebundene JavaScript-Dateien werden begrenzt und unter Beachtung von robots.txt abgerufen. Ein bestätigter HTTP-Fehler löst den Befund aus; 401, 403, 405, 406, 429 und 999 bleiben unbewertet.
- **Bereich:** resources; je URL; Schweregrad: medium.
- **Einordnung:** SEO-Erfahrungswert (keine Google-Vorgabe); Regelursprung: SEO-Werkbank (nach dem Fork ergänzt); Scoreprofile: keine.
- **Grenzen:** Erfahrungswert: Der Befund belegt weder eine Suchmaschinenvorgabe noch eine Rankingwirkung; Kontext und Seitentyp prüfen.
- **Vorgehen:** Datei und Einbindung prüfen; automatische Abrufe können blockiert werden.
- **Implementierung:** Im zusammengesetzten Crawl- oder Parser-Ergebnis; im Quellcode nach der Regel-ID suchen.

## CSS-Datei leitet weiter (`redirected_css_resource`)

- **Prüfung und Auslöser:** Eine geprüfte CSS-Datei erreicht nach mindestens einer Weiterleitung eine Antwort unter HTTP 400.
- **Bereich:** resources; je URL; Schweregrad: low.
- **Einordnung:** SEO-Erfahrungswert (keine Google-Vorgabe); Regelursprung: SEO-Werkbank (nach dem Fork ergänzt); Scoreprofile: keine.
- **Grenzen:** Erfahrungswert: Der Befund belegt weder eine Suchmaschinenvorgabe noch eine Rankingwirkung; Kontext und Seitentyp prüfen.
- **Vorgehen:** Die endgültige Ressource und ihren Zweck prüfen.
- **Implementierung:** Im zusammengesetzten Crawl- oder Parser-Ergebnis; im Quellcode nach der Regel-ID suchen.

## JavaScript-Datei leitet weiter (`redirected_js_resource`)

- **Prüfung und Auslöser:** Eine geprüfte JavaScript-Datei erreicht nach mindestens einer Weiterleitung eine Antwort unter HTTP 400.
- **Bereich:** resources; je URL; Schweregrad: low.
- **Einordnung:** SEO-Erfahrungswert (keine Google-Vorgabe); Regelursprung: SEO-Werkbank (nach dem Fork ergänzt); Scoreprofile: keine.
- **Grenzen:** Erfahrungswert: Der Befund belegt weder eine Suchmaschinenvorgabe noch eine Rankingwirkung; Kontext und Seitentyp prüfen.
- **Vorgehen:** Die endgültige Ressource und ihren Zweck prüfen.
- **Implementierung:** Im zusammengesetzten Crawl- oder Parser-Ergebnis; im Quellcode nach der Regel-ID suchen.

## Kein HSTS-Header (`hsts_missing`)

- **Prüfung und Auslöser:** Die HTTPS-Startseite sendet kein Strict-Transport-Security.
- **Bereich:** security; websiteweit; Schweregrad: low.
- **Einordnung:** SEO-Erfahrungswert (keine Google-Vorgabe); Regelursprung: OpenSEOSuite (übernommen und ggf. angepasst); Scoreprofile: keine.
- **Grenzen:** Erfahrungswert: Der Befund belegt weder eine Suchmaschinenvorgabe noch eine Rankingwirkung; Kontext und Seitentyp prüfen.
- **Vorgehen:** Strict-Transport-Security senden, sobald HTTPS überall funktioniert.
- **Implementierung:** [analysis.py](../backend/app/audit/analysis.py#L583)

## HTTP-Version leitet nicht auf HTTPS weiter (`https_not_enforced`)

- **Prüfung und Auslöser:** Die http://-Version der Website antwortet ohne Weiterleitung auf https://.
- **Bereich:** security; websiteweit; Schweregrad: high.
- **Einordnung:** Google-Empfehlung / Best Practice; Regelursprung: OpenSEOSuite (übernommen und ggf. angepasst); Scoreprofile: google.
- **Grenzen:** Empfehlung mit Kontext: Der Befund belegt weder eine Indexierung noch eine konkrete Rankingwirkung.
- **Vorgehen:** Websiteweite 301-Weiterleitung von HTTP auf HTTPS einrichten.
- **Implementierung:** [analysis.py](../backend/app/audit/analysis.py#L564)

## Formular sendet an HTTP (`insecure_form`)

- **Prüfung und Auslöser:** Ein Formular auf dieser HTTPS-Seite sendet an eine unsichere HTTP-URL.
- **Bereich:** security; je URL; Schweregrad: high.
- **Einordnung:** Technisches Problem (kontextabhängig); Regelursprung: OpenSEOSuite (übernommen und ggf. angepasst); Scoreprofile: google.
- **Grenzen:** Technischer Befund: Zweck und beabsichtigte Indexierung berücksichtigen; eine Meldung ist kein automatischer Richtlinienverstoß.
- **Vorgehen:** HTTPS als Formular-Action verwenden.
- **Implementierung:** [page_checks.py](../backend/app/audit/page_checks.py#L111)

## Gemischte Inhalte (`mixed_content`)

- **Prüfung und Auslöser:** Die HTTPS-Seite lädt Ressourcen über unsicheres HTTP; Browser blockieren oder warnen.
- **Bereich:** security; je URL; Schweregrad: high.
- **Einordnung:** Technisches Problem (kontextabhängig); Regelursprung: OpenSEOSuite (übernommen und ggf. angepasst); Scoreprofile: google.
- **Grenzen:** Technischer Befund: Zweck und beabsichtigte Indexierung berücksichtigen; eine Meldung ist kein automatischer Richtlinienverstoß.
- **Vorgehen:** Alle Ressourcen über HTTPS laden.
- **Implementierung:** [page_checks.py](../backend/app/audit/page_checks.py#L109)

## Seite über HTTP ausgeliefert (`not_https`)

- **Prüfung und Auslöser:** Die Seite wird nicht über HTTPS ausgeliefert.
- **Bereich:** security; je URL; Schweregrad: high.
- **Einordnung:** Technisches Problem (kontextabhängig); Regelursprung: OpenSEOSuite (übernommen und ggf. angepasst); Scoreprofile: google.
- **Grenzen:** Technischer Befund: Zweck und beabsichtigte Indexierung berücksichtigen; eine Meldung ist kein automatischer Richtlinienverstoß.
- **Vorgehen:** TLS-Zertifikat einrichten und HTTP auf HTTPS weiterleiten.
- **Implementierung:** [page_checks.py](../backend/app/audit/page_checks.py#L107)

## TLS-Zertifikat läuft bald ab (`tls_expiring`)

- **Prüfung und Auslöser:** Das Zertifikat der abgesicherten HTTPS-Verbindung zur Start-URL läuft in höchstens 30 Tagen ab. Nicht lesbare Zertifikate bleiben unbewertet.
- **Bereich:** security; websiteweit; Schweregrad: high.
- **Einordnung:** SEO-Erfahrungswert (keine Google-Vorgabe); Regelursprung: SEO-Werkbank (nach dem Fork ergänzt); Scoreprofile: keine.
- **Grenzen:** Erfahrungswert: Der Befund belegt weder eine Suchmaschinenvorgabe noch eine Rankingwirkung; Kontext und Seitentyp prüfen.
- **Vorgehen:** Zertifikat rechtzeitig erneuern und die vollständige Zertifikatskette prüfen.
- **Implementierung:** [analysis.py](../backend/app/audit/analysis.py#L550)

## Indexierbare Seite fehlt in der Sitemap (`not_in_sitemap`)

- **Prüfung und Auslöser:** Die Seite ist indexierbar, steht aber in keiner Sitemap.
- **Bereich:** sitemap; je URL; Schweregrad: low.
- **Einordnung:** SEO-Erfahrungswert (keine Google-Vorgabe); Regelursprung: OpenSEOSuite (übernommen und ggf. angepasst); Scoreprofile: bing.
- **Grenzen:** Erfahrungswert: Der Befund belegt weder eine Suchmaschinenvorgabe noch eine Rankingwirkung; Kontext und Seitentyp prüfen.
- **Vorgehen:** In die Sitemap aufnehmen.
- **Implementierung:** [analysis.py](../backend/app/audit/analysis.py#L342)

## XML-Sitemap fehlerhaft (`sitemap_invalid`)

- **Prüfung und Auslöser:** Eine Sitemap ist nicht abrufbar oder verletzt das Sitemap-Protokoll.
- **Bereich:** sitemap; websiteweit; Schweregrad: high.
- **Einordnung:** Technisches Problem (kontextabhängig); Regelursprung: OpenSEOSuite (übernommen und ggf. angepasst); Scoreprofile: google, bing.
- **Grenzen:** Technischer Befund: Zweck und beabsichtigte Indexierung berücksichtigen; eine Meldung ist kein automatischer Richtlinienverstoß.
- **Vorgehen:** Die aufgeführten Fehler beheben.
- **Implementierung:** [analysis.py](../backend/app/audit/analysis.py#L560)

## Sitemap ohne lastmod-Angaben (`sitemap_lastmod_missing`)

- **Prüfung und Auslöser:** Keine URL der Sitemap hat ein lastmod-Datum. Bing nennt lastmod ausdrücklich als Aktualitätssignal; ein erfundener Wert wäre schlechter als gar keiner.
- **Bereich:** sitemap; websiteweit; Schweregrad: low.
- **Einordnung:** SEO-Erfahrungswert (keine Google-Vorgabe); Regelursprung: SEO-Werkbank (nach dem Fork ergänzt); Scoreprofile: bing.
- **Grenzen:** Erfahrungswert: Der Befund belegt weder eine Suchmaschinenvorgabe noch eine Rankingwirkung; Kontext und Seitentyp prüfen.
- **Vorgehen:** Nur tatsächliche Änderungsdaten als lastmod ausgeben (aus dem CMS), nicht das Abrufdatum.
- **Implementierung:** [analysis.py](../backend/app/audit/analysis.py#L557)

## Keine XML-Sitemap gefunden (`sitemap_missing`)

- **Prüfung und Auslöser:** Weder in robots.txt angegeben noch unter /sitemap.xml gefunden.
- **Bereich:** sitemap; websiteweit; Schweregrad: medium.
- **Einordnung:** SEO-Erfahrungswert (keine Google-Vorgabe); Regelursprung: OpenSEOSuite (übernommen und ggf. angepasst); Scoreprofile: bing.
- **Grenzen:** Erfahrungswert: Der Befund belegt weder eine Suchmaschinenvorgabe noch eine Rankingwirkung; Kontext und Seitentyp prüfen.
- **Vorgehen:** Sitemap erzeugen (kann der Sitemap-Manager) und in robots.txt angeben.
- **Implementierung:** [analysis.py](../backend/app/audit/analysis.py#L553)

## URL in mehreren Sitemaps (`sitemap_multiple`)

- **Prüfung und Auslöser:** Eine gecrawlte URL steht in mehr als einer erfolgreich gelesenen Sitemap; wiederholte Einträge in derselben Datei zählen nur einmal.
- **Bereich:** sitemap; je URL; Schweregrad: low.
- **Einordnung:** SEO-Erfahrungswert (keine Google-Vorgabe); Regelursprung: SEO-Werkbank (nach dem Fork ergänzt); Scoreprofile: keine.
- **Grenzen:** Erfahrungswert: Der Befund belegt weder eine Suchmaschinenvorgabe noch eine Rankingwirkung; Kontext und Seitentyp prüfen.
- **Vorgehen:** Mehrfachnennung prüfen; sie ist nicht automatisch ein Indexierungsfehler.
- **Implementierung:** [analysis.py](../backend/app/audit/analysis.py#L346)

## Nicht indexierbare URL in der Sitemap (`sitemap_non_indexable`)

- **Prüfung und Auslöser:** Die Sitemap enthält eine URL, die weiterleitet, fehlerhaft, noindex, gesperrt oder anders kanonisiert ist.
- **Bereich:** sitemap; je URL; Schweregrad: high.
- **Einordnung:** Google-Empfehlung / Best Practice; Regelursprung: OpenSEOSuite (übernommen und ggf. angepasst); Scoreprofile: google, bing.
- **Grenzen:** Empfehlung mit Kontext: Der Befund belegt weder eine Indexierung noch eine konkrete Rankingwirkung.
- **Vorgehen:** Nur indexierbare, kanonische 200-URLs in die Sitemap aufnehmen.
- **Implementierung:** [analysis.py](../backend/app/audit/analysis.py#L348)

## Sitemap nicht in robots.txt angegeben (`sitemap_not_in_robots`)

- **Prüfung und Auslöser:** Es gibt eine Sitemap, aber robots.txt hat keine Sitemap:-Zeile.
- **Bereich:** sitemap; websiteweit; Schweregrad: low.
- **Einordnung:** SEO-Erfahrungswert (keine Google-Vorgabe); Regelursprung: OpenSEOSuite (übernommen und ggf. angepasst); Scoreprofile: keine.
- **Grenzen:** Erfahrungswert: Der Befund belegt weder eine Suchmaschinenvorgabe noch eine Rankingwirkung; Kontext und Seitentyp prüfen.
- **Vorgehen:** 'Sitemap: <url>' in robots.txt ergänzen.
- **Implementierung:** [analysis.py](../backend/app/audit/analysis.py#L555)

## Open-Graph-Tags unvollständig (`og_incomplete`)

- **Prüfung und Auslöser:** Einige von og:title, og:description, og:image oder og:url fehlen.
- **Bereich:** social; je URL; Schweregrad: low.
- **Einordnung:** SEO-Erfahrungswert (keine Google-Vorgabe); Regelursprung: OpenSEOSuite (übernommen und ggf. angepasst); Scoreprofile: keine.
- **Grenzen:** Erfahrungswert: Der Befund belegt weder eine Suchmaschinenvorgabe noch eine Rankingwirkung; Kontext und Seitentyp prüfen.
- **Vorgehen:** Fehlende Tags ergänzen.
- **Implementierung:** [page_checks.py](../backend/app/audit/page_checks.py#L187)

## Open-Graph-Tags fehlen (`og_missing`)

- **Prüfung und Auslöser:** Die Seite hat keine og:title/og:description/og:image-Tags; geteilte Links sehen schwach aus.
- **Bereich:** social; je URL; Schweregrad: low.
- **Einordnung:** SEO-Erfahrungswert (keine Google-Vorgabe); Regelursprung: OpenSEOSuite (übernommen und ggf. angepasst); Scoreprofile: keine.
- **Grenzen:** Erfahrungswert: Der Befund belegt weder eine Suchmaschinenvorgabe noch eine Rankingwirkung; Kontext und Seitentyp prüfen.
- **Vorgehen:** Open-Graph-Tags ergänzen.
- **Implementierung:** [page_checks.py](../backend/app/audit/page_checks.py#L183)

## Twitter-Card fehlt (`twitter_card_missing`)

- **Prüfung und Auslöser:** Kein twitter:card-Tag gefunden (X greift sonst auf Open Graph zurück).
- **Bereich:** social; je URL; Schweregrad: low.
- **Einordnung:** SEO-Erfahrungswert (keine Google-Vorgabe); Regelursprung: OpenSEOSuite (übernommen und ggf. angepasst); Scoreprofile: keine.
- **Grenzen:** Erfahrungswert: Der Befund belegt weder eine Suchmaschinenvorgabe noch eine Rankingwirkung; Kontext und Seitentyp prüfen.
- **Vorgehen:** <meta name="twitter:card" content="summary_large_image"> ergänzen.
- **Implementierung:** [page_checks.py](../backend/app/audit/page_checks.py#L189)

## Ungültiges JSON-LD (`schema_invalid_json`)

- **Prüfung und Auslöser:** Ein JSON-LD-Block lässt sich nicht parsen und wird von Suchmaschinen ignoriert.
- **Bereich:** structured_data; je URL; Schweregrad: high.
- **Einordnung:** Technisches Problem (kontextabhängig); Regelursprung: OpenSEOSuite (übernommen und ggf. angepasst); Scoreprofile: google, bing.
- **Grenzen:** Technischer Befund: Zweck und beabsichtigte Indexierung berücksichtigen; eine Meldung ist kein automatischer Richtlinienverstoß.
- **Vorgehen:** Den angezeigten JSON-Syntaxfehler beheben.
- **Implementierung:** [page_checks.py](../backend/app/audit/page_checks.py#L195)

## Strukturierte Daten: empfohlene Angaben fehlen (`schema_missing_recommended`)

- **Prüfung und Auslöser:** Einem schema.org-Element fehlen empfohlene Eigenschaften.
- **Bereich:** structured_data; je URL; Schweregrad: low.
- **Einordnung:** Google-Empfehlung / Best Practice; Regelursprung: OpenSEOSuite (übernommen und ggf. angepasst); Scoreprofile: google.
- **Grenzen:** Empfehlung mit Kontext: Der Befund belegt weder eine Indexierung noch eine konkrete Rankingwirkung.
- **Vorgehen:** Ergänzen, soweit die Information vorhanden ist.
- **Implementierung:** [page_checks.py](../backend/app/audit/page_checks.py#L206)

## Strukturierte Daten: Pflichtangaben fehlen (`schema_missing_required`)

- **Prüfung und Auslöser:** Einem schema.org-Element fehlen Eigenschaften, die Google für Rich Results verlangt.
- **Bereich:** structured_data; je URL; Schweregrad: medium.
- **Einordnung:** Google-Empfehlung / Best Practice; Regelursprung: OpenSEOSuite (übernommen und ggf. angepasst); Scoreprofile: google, bing.
- **Grenzen:** Empfehlung mit Kontext: Der Befund belegt weder eine Indexierung noch eine konkrete Rankingwirkung.
- **Vorgehen:** Die in den Details genannten Eigenschaften ergänzen.
- **Implementierung:** [page_checks.py](../backend/app/audit/page_checks.py#L202)

## Keine strukturierten Daten (`schema_none`)

- **Prüfung und Auslöser:** Die Seite hat weder JSON-LD noch Microdata.
- **Bereich:** structured_data; je URL; Schweregrad: low.
- **Einordnung:** SEO-Erfahrungswert (keine Google-Vorgabe); Regelursprung: OpenSEOSuite (übernommen und ggf. angepasst); Scoreprofile: keine.
- **Grenzen:** Erfahrungswert: Der Befund belegt weder eine Suchmaschinenvorgabe noch eine Rankingwirkung; Kontext und Seitentyp prüfen.
- **Vorgehen:** schema.org-Markup passend zum Seitentyp ergänzen.
- **Implementierung:** [page_checks.py](../backend/app/audit/page_checks.py#L191)

## Strukturierte Daten: Strukturfehler (`schema_structure`)

- **Prüfung und Auslöser:** Einem JSON-LD-Element fehlt @type, der @context ist falsch oder ein Wert fehlerhaft.
- **Bereich:** structured_data; je URL; Schweregrad: medium.
- **Einordnung:** Google-Empfehlung / Best Practice; Regelursprung: OpenSEOSuite (übernommen und ggf. angepasst); Scoreprofile: google.
- **Grenzen:** Empfehlung mit Kontext: Der Befund belegt weder eine Indexierung noch eine konkrete Rankingwirkung.
- **Vorgehen:** Markup korrigieren.
- **Implementierung:** [page_checks.py](../backend/app/audit/page_checks.py#L204)

## URL-Pfad mit doppeltem Schrägstrich (`url_double_slash`)

- **Prüfung und Auslöser:** Ein doppelter Schrägstrich im Pfad deutet meist auf einen Fehler beim Linkaufbau hin.
- **Bereich:** url; je URL; Schweregrad: low.
- **Einordnung:** SEO-Erfahrungswert (keine Google-Vorgabe); Regelursprung: OpenSEOSuite (übernommen und ggf. angepasst); Scoreprofile: keine.
- **Grenzen:** Erfahrungswert: Der Befund belegt weder eine Suchmaschinenvorgabe noch eine Rankingwirkung; Kontext und Seitentyp prüfen.
- **Vorgehen:** Die erzeugenden Links korrigieren.
- **Implementierung:** [page_checks.py](../backend/app/audit/page_checks.py#L92)

## URL mit vielen Parametern (`url_many_params`)

- **Prüfung und Auslöser:** Die URL hat drei oder mehr Query-Parameter, eine häufige Quelle für doppelten Inhalt.
- **Bereich:** url; je URL; Schweregrad: low.
- **Einordnung:** SEO-Erfahrungswert (keine Google-Vorgabe); Regelursprung: OpenSEOSuite (übernommen und ggf. angepasst); Scoreprofile: bing.
- **Grenzen:** Erfahrungswert: Der Befund belegt weder eine Suchmaschinenvorgabe noch eine Rankingwirkung; Kontext und Seitentyp prüfen.
- **Vorgehen:** Parameter reduzieren oder per Canonical auf eine saubere URL verweisen.
- **Implementierung:** [page_checks.py](../backend/app/audit/page_checks.py#L88)

## URL mit Sonderzeichen oder kodierten Zeichen (`url_non_ascii`)

- **Prüfung und Auslöser:** Sonderzeichen können beim Teilen von URLs verfälscht werden.
- **Bereich:** url; je URL; Schweregrad: low.
- **Einordnung:** SEO-Erfahrungswert (keine Google-Vorgabe); Regelursprung: OpenSEOSuite (übernommen und ggf. angepasst); Scoreprofile: keine.
- **Grenzen:** Erfahrungswert: Der Befund belegt weder eine Suchmaschinenvorgabe noch eine Rankingwirkung; Kontext und Seitentyp prüfen.
- **Vorgehen:** Wo möglich reine ASCII-Pfade verwenden.
- **Implementierung:** [page_checks.py](../backend/app/audit/page_checks.py#L90)

## URL zu lang (`url_too_long`)

- **Prüfung und Auslöser:** Die URL ist länger als 115 Zeichen.
- **Bereich:** url; je URL; Schweregrad: low.
- **Einordnung:** SEO-Erfahrungswert (keine Google-Vorgabe); Regelursprung: OpenSEOSuite (übernommen und ggf. angepasst); Scoreprofile: keine.
- **Grenzen:** Erfahrungswert: Der Befund belegt weder eine Suchmaschinenvorgabe noch eine Rankingwirkung; Kontext und Seitentyp prüfen.
- **Vorgehen:** Kürzere, beschreibende Pfade verwenden.
- **Implementierung:** [page_checks.py](../backend/app/audit/page_checks.py#L82)

## URL enthält Unterstriche (`url_underscores`)

- **Prüfung und Auslöser:** Bindestriche sind der empfohlene Worttrenner.
- **Bereich:** url; je URL; Schweregrad: low.
- **Einordnung:** SEO-Erfahrungswert (keine Google-Vorgabe); Regelursprung: OpenSEOSuite (übernommen und ggf. angepasst); Scoreprofile: keine.
- **Grenzen:** Erfahrungswert: Der Befund belegt weder eine Suchmaschinenvorgabe noch eine Rankingwirkung; Kontext und Seitentyp prüfen.
- **Vorgehen:** In neuen URLs Bindestriche verwenden.
- **Implementierung:** [page_checks.py](../backend/app/audit/page_checks.py#L86)

## URL enthält Großbuchstaben (`url_uppercase`)

- **Prüfung und Auslöser:** URLs unterscheiden Groß-/Kleinschreibung; gemischte Schreibweise erzeugt Duplikate.
- **Bereich:** url; je URL; Schweregrad: low.
- **Einordnung:** SEO-Erfahrungswert (keine Google-Vorgabe); Regelursprung: OpenSEOSuite (übernommen und ggf. angepasst); Scoreprofile: keine.
- **Grenzen:** Erfahrungswert: Der Befund belegt weder eine Suchmaschinenvorgabe noch eine Rankingwirkung; Kontext und Seitentyp prüfen.
- **Vorgehen:** Kleingeschriebene Pfade verwenden und Varianten weiterleiten.
- **Implementierung:** [page_checks.py](../backend/app/audit/page_checks.py#L84)
