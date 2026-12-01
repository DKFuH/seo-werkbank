"""Catalogue of audit rules: severity, category, plain-language explanation and recommended fix."""
from __future__ import annotations

from dataclasses import dataclass

from .engine_guidance import engine_guidance

SEVERITIES = ("critical", "high", "medium", "low")
# Points removed from a page's score (0-100) for each rule that fires on it.
PAGE_PENALTY = {"critical": 25, "high": 10, "medium": 4, "low": 1}
# Points removed from the site score for each site-wide rule that fires.
SITE_PENALTY = {"critical": 10, "high": 5, "medium": 2, "low": 0.5}


@dataclass(frozen=True)
class Rule:
    id: str
    title: str
    severity: str
    category: str
    description: str
    fix: str
    scope: str = "page"  # page | site


_R = [
    ('http_5xx', 'Serverfehler (5xx)', 'critical', 'availability',
     'Die URL antwortet mit einem 5xx-Status. Suchmaschinen können sie nicht indexieren, wiederholte Fehler bremsen das Crawling.',
     'Serverlogs zur fehlgeschlagenen Anfrage prüfen, Anwendungs- oder Kapazitätsfehler beheben und neu crawlen.'),
    ('http_4xx', 'Defekte Seite (4xx)', 'critical', 'availability',
     'Eine interne URL, die verlinkt oder in der Sitemap steht, liefert einen 4xx-Fehler.',
     'Seite wiederherstellen, per 301 auf die passendste Seite weiterleiten oder alle Links darauf entfernen.'),
    ('fetch_error', 'Seite nicht abrufbar', 'critical', 'availability',
     'Zeitüberschreitung oder Verbindungsfehler: Die Seite konnte nicht analysiert werden.',
     'Im Browser prüfen, ob die URL lädt; DNS/TLS-Konfiguration und Antwortzeiten prüfen.'),
    ('slow_response', 'Langsame Serverantwort', 'medium', 'performance',
     'Die Zeit bis zum ersten Byte lag beim Crawl über 1,5 Sekunden (von diesem Rechner aus gemessen).',
     'Caching ergänzen, Datenbankabfragen optimieren oder ein CDN nutzen. Mit dem PageSpeed-Modul gegenprüfen.'),
    ('html_too_large', 'Sehr großes HTML-Dokument', 'medium', 'performance',
     'Das HTML-Dokument ist größer als 1 MB; das bremst das Parsen und verschwendet Crawl-Budget.',
     'Inline-Daten/Skripte entfernen, lange Listen paginieren und ungenutztes Markup streichen.'),
    ('redirect_loop', 'Weiterleitungsschleife', 'critical', 'redirects',
     'Die Weiterleitung führt zurück zu einer bereits besuchten URL und endet nie.',
     'Weiterleitungsregeln so korrigieren, dass die URL in einem Schritt auf einer 200-Seite endet.'),
    ('redirect_chain', 'Weiterleitungskette', 'medium', 'redirects',
     'Die URL leitet mehrfach weiter, bevor sie ihr Ziel erreicht. Jeder Schritt bremst Nutzer und Crawler.',
     'Die erste URL direkt auf das endgültige Ziel weiterleiten.'),
    ('redirect_temporary', 'Temporäre Weiterleitung (302/303/307)', 'low', 'redirects',
     'Eine temporäre Weiterleitung überträgt Signale nicht zuverlässig auf das Ziel.',
     '301 oder 308 verwenden, wenn der Umzug dauerhaft ist.'),
    ('redirect_broken', 'Weiterleitung auf defekte URL', 'high', 'redirects',
     'Die Weiterleitung endet auf einer URL, die einen Fehler liefert.',
     'Weiterleitungsziel auf eine funktionierende Seite ändern.'),
    ('link_to_redirect', 'Interne Links auf Weiterleitungen', 'low', 'links',
     'Die Seite verlinkt interne URLs, die weiterleiten. Der Link funktioniert, kostet aber einen Umweg.',
     'Links direkt auf die End-URL setzen.'),
    ('meta_refresh', 'Meta-Refresh-Weiterleitung', 'medium', 'redirects',
     'Die Seite nutzt <meta http-equiv="refresh">; das ist langsamer und unzuverlässiger als eine HTTP-Weiterleitung.',
     'Durch eine serverseitige 301-Weiterleitung ersetzen.'),
    ('broken_internal_link', 'Defekte interne Links', 'critical', 'links',
     'Die Seite verlinkt interne URLs, die einen Fehler liefern (4xx/5xx oder nicht erreichbar).',
     'Aufgeführte Links korrigieren oder entfernen bzw. Zielseiten wiederherstellen/weiterleiten.'),
    ('broken_external_link', 'Defekte externe Links', 'medium', 'links',
     'Die Seite verlinkt externe URLs mit Fehler. Manche Websites sperren automatische Prüfungen; manuell gegenprüfen.',
     'Tote Links aktualisieren oder entfernen.'),
    ('broken_image', 'Defekte Bilder', 'high', 'images',
     'Die Seite bindet Bilder ein, die einen Fehler liefern.',
     'Bild-URLs korrigieren oder Bilder entfernen.'),
    ('nofollow_internal', 'Interne Links mit rel=nofollow', 'low', 'links',
     'Interne Links sind nofollow und geben innerhalb der eigenen Website keine Signale weiter.',
     'rel=nofollow bei internen Links entfernen, sofern es keinen besonderen Grund gibt.'),
    ('empty_anchor', 'Links ohne Ankertext', 'low', 'links',
     'Einige Links haben weder Text noch Bild-Alt-Text und liefern keinen Kontext.',
     'Beschreibenden Ankertext oder Alt-Text ergänzen.'),
    ('orphan_page', 'Verwaiste Seite', 'medium', 'architecture',
     'Keine gecrawlte Seite verlinkt diese URL. Sie wurde nur über die Sitemap gefunden und ist schwer erreichbar.',
     'Von passenden Seiten aus verlinken oder aus der Sitemap nehmen, falls veraltet.'),
    ('deep_page', 'Seite tief in der Struktur (mehr als 4 Klicks)', 'low', 'architecture',
     'Die Seite braucht von der Startseite aus mehr als vier Klicks.',
     'Von übergeordneten Seiten, Hub-Seiten oder einer HTML-Sitemap aus verlinken.'),
    ('single_inlink', 'Indexierbare Seite mit nur einem internen Link', 'low', 'architecture',
     'Nur eine interne Seite verlinkt hierher; die Seite erhält wenig interne Stärke.',
     'Kontextuelle interne Links von verwandten Seiten ergänzen.'),
    ('noindex', 'Seite steht auf noindex', 'low', 'indexability',
     'Ein Robots-Meta-Tag oder X-Robots-Tag-Header verbietet die Indexierung. In Ordnung, wenn gewollt.',
     'noindex entfernen, wenn die Seite in der Suche erscheinen soll.'),
    ('blocked_by_robots', 'Verlinkte URL durch robots.txt gesperrt', 'low', 'indexability',
     'Die Website verlinkt diese URL, robots.txt verbietet aber das Crawlen.',
     'URL in robots.txt freigeben, wenn sie gecrawlt werden soll, oder nicht mehr verlinken.'),
    ('robots_blocks_site', 'robots.txt sperrt die ganze Website', 'critical', 'indexability',
     'robots.txt verbietet das Crawlen der Startseite; Suchmaschinen können die Website nicht crawlen.',
     "Die pauschale Regel 'Disallow: /' entfernen (oft ein Überbleibsel aus der Testumgebung).", 'site'),
    ('robots_missing', 'robots.txt nicht gefunden', 'low', 'indexability',
     'Es gibt keine robots.txt. Sie ist optional, aber der übliche Ort für Sitemap-Angaben.',
     '/robots.txt anlegen und die XML-Sitemap darin angeben.', 'site'),
    ('robots_unreachable', 'robots.txt liefert Serverfehler', 'high', 'indexability',
     "robots.txt antwortet mit 5xx. Suchmaschinen werten das als 'nichts crawlen'.",
     '/robots.txt mit 200 ausliefern (oder 404, wenn es keine Regeln gibt).', 'site'),
    ('robots_syntax', 'robots.txt mit Syntaxfehlern', 'low', 'indexability',
     'Einige Zeilen in robots.txt sind keine gültigen Anweisungen und werden ignoriert.',
     'Die in den Details genannten Zeilen korrigieren.', 'site'),
    ('canonical_missing', 'Canonical-Tag fehlt', 'low', 'indexability',
     'Die Seite hat kein rel=canonical. Ohne Canonical können Parameter- oder Doppelversionen konkurrieren.',
     'Selbstreferenzierende Canonical-URL ergänzen.'),
    ('canonical_multiple', 'Mehrere Canonical-Tags', 'high', 'indexability',
     'Es gibt mehr als ein rel=canonical; Suchmaschinen ignorieren dann womöglich alle.',
     'Genau ein Canonical-Tag behalten.'),
    ('canonical_broken', 'Canonical zeigt auf nicht indexierbare URL', 'high', 'indexability',
     'Das Canonical-Ziel leitet weiter, liefert einen Fehler oder ist selbst nicht indexierbar.',
     'Canonical auf eine endgültige, indexierbare 200-URL setzen.'),
    ('canonical_invalid', 'Ungültige Canonical-URL', 'high', 'indexability',
     'Der Canonical-href ist leer oder keine gültige http(s)-URL.',
     'Absolute, gültige URL verwenden.'),
    ('canonicalised', 'Seite per Canonical auf andere URL verwiesen', 'low', 'indexability',
     'Das Canonical zeigt auf eine andere URL; diese Seite wird voraussichtlich nicht indexiert. In Ordnung, wenn gewollt.',
     'Prüfen, ob das Canonical-Ziel die bevorzugte Version ist.'),
    ('canonical_chain', 'Canonical-Kette', 'medium', 'indexability',
     'Das Canonical-Ziel verweist selbst auf eine andere Canonical-URL.',
     'Jedes Duplikat direkt auf die endgültige Canonical-URL verweisen.'),
    ('pagination_canonical', 'Paginierte Seite per Canonical auf andere Seite', 'low', 'indexability',
     'Eine paginierte URL (Seite 2+) verweist ihr Canonical woandershin; tiefere Einträge bleiben so evtl. unsichtbar.',
     'Auf paginierten Seiten selbstreferenzierende Canonicals verwenden.'),
    ('title_missing', 'Title-Tag fehlt', 'high', 'content',
     'Die Seite hat kein oder ein leeres <title>. Der Title ist die Hauptzeile im Suchergebnis.',
     'Eindeutigen, beschreibenden Title mit etwa 30–60 Zeichen ergänzen.'),
    ('title_multiple', 'Mehrere Title-Tags', 'medium', 'content',
     'Es gibt mehr als ein <title>-Element.',
     'Nur ein <title> im <head> behalten.'),
    ('title_too_long', 'Title zu lang', 'low', 'content',
     'Der Title ist länger als 60 Zeichen und wird im Suchergebnis wahrscheinlich abgeschnitten.',
     'Kürzen und die wichtigen Wörter nach vorn stellen.'),
    ('title_too_short', 'Title zu kurz', 'low', 'content',
     'Der Title ist kürzer als 15 Zeichen und vermutlich nicht aussagekräftig genug.',
     'Um das Hauptthema der Seite ergänzen.'),
    ('title_duplicate', 'Doppelter Title', 'medium', 'content',
     'Andere indexierbare Seiten haben genau denselben Title und sind schwer zu unterscheiden.',
     'Für jede indexierbare Seite einen eigenen Title schreiben.'),
    ('description_missing', 'Meta-Description fehlt', 'medium', 'content',
     'Die Seite hat keine Meta-Description; Suchmaschinen bilden das Snippet selbst.',
     'Eindeutige Zusammenfassung mit etwa 70–160 Zeichen ergänzen.'),
    ('description_multiple', 'Mehrere Meta-Descriptions', 'low', 'content',
     'Es gibt mehr als ein Meta-Description-Tag.',
     'Nur eines behalten.'),
    ('description_too_long', 'Meta-Description zu lang', 'low', 'content',
     'Die Description ist länger als 160 Zeichen und wird wahrscheinlich abgeschnitten.',
     'Auf die Kernaussage kürzen.'),
    ('description_too_short', 'Meta-Description zu kurz', 'low', 'content',
     'Die Description ist kürzer als 50 Zeichen.',
     'So erweitern, dass sie die Seite beschreibt.'),
    ('description_duplicate', 'Doppelte Meta-Description', 'low', 'content',
     'Andere indexierbare Seiten haben genau dieselbe Meta-Description.',
     'Für jede Seite eine eigene Description schreiben.'),
    ('h1_missing', 'H1 fehlt', 'medium', 'content',
     'Die Seite hat keine <h1>.',
     'Eine H1 ergänzen, die das Thema benennt.'),
    ('h1_multiple', 'Mehrere H1-Überschriften', 'low', 'content',
     'Die Seite hat mehr als eine <h1>.',
     'Möglichst eine H1 und für Abschnitte H2–H6 verwenden.'),
    ('h1_duplicate', 'Doppelte H1', 'low', 'content',
     'Andere indexierbare Seiten verwenden dieselbe H1.',
     'Jeder Seite eine eigene H1 geben.'),
    ('heading_skipped', 'Übersprungene Überschriftenebene', 'low', 'content',
     'Die Gliederung überspringt eine Ebene (z. B. H2 auf H4).',
     'Überschriftenebenen fortlaufend verwenden.'),
    ('thin_content', 'Wenig Inhalt', 'medium', 'content',
     'Die indexierbare Seite hat weniger als 200 Wörter Hauptinhalt.',
     'Mit nützlichen Informationen ausbauen, mit einer anderen Seite zusammenlegen oder auf noindex setzen.'),
    ('duplicate_content', 'Doppelter Inhalt', 'high', 'content',
     'Eine andere indexierbare Seite hat identischen Hauptinhalt, und kein Canonical führt sie zusammen.',
     'Per 301 oder Canonical zusammenführen oder die Inhalte unterscheidbar machen.'),
    ('template_content', 'Vorlagenseiten mit überwiegend gleichem Text', 'medium', 'content',
     'Mindestens die Hälfte der Wortfolgen dieser Seite steht auch auf einer anderen indexierbaren Seite. Typisch für Seiten aus einer Vorlage, in der nur Orts- oder Produktnamen getauscht sind (Doorway-Seiten).',
     'Jeder Seite eigenen Inhalt geben (konkrete Beispiele, Fakten, Bilder), sie zusammenlegen oder die schwächeren auf noindex setzen.'),
    ('near_duplicate_content', 'Nahezu doppelter Inhalt', 'medium', 'content',
     'Eine andere indexierbare Seite hat fast denselben Hauptinhalt (SimHash-Abstand höchstens 3 Bit).',
     'Seiten unterscheidbar machen oder zusammenführen.'),
    ('lang_missing', 'lang-Attribut fehlt', 'low', 'international',
     'Das <html>-Element hat kein lang-Attribut.',
     'Z. B. <html lang="de"> ergänzen.'),
    ('url_too_long', 'URL zu lang', 'low', 'url',
     'Die URL ist länger als 115 Zeichen.',
     'Kürzere, beschreibende Pfade verwenden.'),
    ('url_uppercase', 'URL enthält Großbuchstaben', 'low', 'url',
     'URLs unterscheiden Groß-/Kleinschreibung; gemischte Schreibweise erzeugt Duplikate.',
     'Kleingeschriebene Pfade verwenden und Varianten weiterleiten.'),
    ('url_underscores', 'URL enthält Unterstriche', 'low', 'url',
     'Bindestriche sind der empfohlene Worttrenner.',
     'In neuen URLs Bindestriche verwenden.'),
    ('url_many_params', 'URL mit vielen Parametern', 'low', 'url',
     'Die URL hat drei oder mehr Query-Parameter, eine häufige Quelle für doppelten Inhalt.',
     'Parameter reduzieren oder per Canonical auf eine saubere URL verweisen.'),
    ('url_non_ascii', 'URL mit Sonderzeichen oder kodierten Zeichen', 'low', 'url',
     'Sonderzeichen können beim Teilen von URLs verfälscht werden.',
     'Wo möglich reine ASCII-Pfade verwenden.'),
    ('url_double_slash', 'URL-Pfad mit doppeltem Schrägstrich', 'low', 'url',
     'Ein doppelter Schrägstrich im Pfad deutet meist auf einen Fehler beim Linkaufbau hin.',
     'Die erzeugenden Links korrigieren.'),
    ('not_https', 'Seite über HTTP ausgeliefert', 'high', 'security',
     'Die Seite wird nicht über HTTPS ausgeliefert.',
     'TLS-Zertifikat einrichten und HTTP auf HTTPS weiterleiten.'),
    ('mixed_content', 'Gemischte Inhalte', 'high', 'security',
     'Die HTTPS-Seite lädt Ressourcen über unsicheres HTTP; Browser blockieren oder warnen.',
     'Alle Ressourcen über HTTPS laden.'),
    ('insecure_form', 'Formular sendet an HTTP', 'high', 'security',
     'Ein Formular auf dieser HTTPS-Seite sendet an eine unsichere HTTP-URL.',
     'HTTPS als Formular-Action verwenden.'),
    ('https_not_enforced', 'HTTP-Version leitet nicht auf HTTPS weiter', 'high', 'security',
     'Die http://-Version der Website antwortet ohne Weiterleitung auf https://.',
     'Websiteweite 301-Weiterleitung von HTTP auf HTTPS einrichten.', 'site'),
    ('host_variants', 'www und ohne www liefern beide Inhalte', 'medium', 'indexability',
     'Beide Host-Varianten antworten mit 200 ohne Weiterleitung; die Website existiert doppelt.',
     'Eine Variante per 301 auf die andere weiterleiten.', 'site'),
    ('hsts_missing', 'Kein HSTS-Header', 'low', 'security',
     'Die HTTPS-Startseite sendet kein Strict-Transport-Security.',
     'Strict-Transport-Security senden, sobald HTTPS überall funktioniert.', 'site'),
    ('img_alt_missing', 'Bilder ohne alt-Attribut', 'medium', 'images',
     'Einige Bilder haben kein alt-Attribut; das schadet Barrierefreiheit und Bildersuche.',
     'Beschreibenden Alt-Text ergänzen (alt="" nur für Schmuckbilder).'),
    ('img_no_dimensions', 'Bilder ohne width und height', 'low', 'images',
     'Bilder ohne feste Maße verursachen Layoutverschiebungen (CLS).',
     'width- und height-Attribute setzen.'),
    ('img_large', 'Große Bilddateien', 'medium', 'images',
     'Einige Bilder sind größer als 300 KB.',
     'Komprimieren, auf Anzeigegröße skalieren und WebP/AVIF nutzen.'),
    ('img_legacy_format', 'Nur Bilder in alten Formaten', 'low', 'images',
     'Die Seite nutzt nur JPEG/PNG/GIF; moderne Formate sind deutlich kleiner.',
     'WebP oder AVIF mit Fallback ausliefern.'),
    ('viewport_missing', 'Viewport-Meta-Tag fehlt', 'high', 'mobile',
     'Ohne Viewport-Tag erscheint die Seite auf Smartphones als verkleinerte Desktopseite.',
     '<meta name="viewport" content="width=device-width, initial-scale=1"> ergänzen.'),
    ('viewport_not_responsive', 'Viewport nicht mobilfreundlich', 'medium', 'mobile',
     'Das Viewport-Tag nutzt eine feste Breite oder verhindert Zoomen.',
     'width=device-width verwenden und user-scalable=no nicht setzen.'),
    ('doctype_missing', 'HTML-Doctype fehlt', 'low', 'html',
     'Das Dokument beginnt nicht mit <!DOCTYPE html> und läuft im Quirks-Modus.',
     'Doctype als erste Zeile ergänzen.'),
    ('html_structure', 'Ungültige Dokumentstruktur', 'low', 'html',
     'Das Dokument enthält mehr als ein <head>- oder <body>-Element.',
     'Vorlage so korrigieren, dass beide genau einmal vorkommen.'),
    ('duplicate_ids', 'Doppelte Element-IDs', 'low', 'html',
     'Mehrere Elemente haben dasselbe id-Attribut.',
     'IDs eindeutig machen.'),
    ('charset_missing', 'Zeichenkodierung nicht angegeben', 'low', 'html',
     'Weder HTTP-Header noch Meta-Tag geben den Zeichensatz an.',
     '<meta charset="utf-8"> ergänzen.'),
    ('render_blocking', 'Viele renderblockierende Skripte', 'low', 'performance',
     'Mehr als drei synchrone Skripte im <head> verzögern die erste Darstellung.',
     'defer/async ergänzen oder Skripte ans Ende von <body> verschieben.'),
    ('favicon_missing', 'Kein Favicon angegeben', 'low', 'html',
     'Die Startseite gibt kein Icon an.',
     '<link rel="icon" href="/favicon.ico"> ergänzen.', 'site'),
    ('og_missing', 'Open-Graph-Tags fehlen', 'low', 'social',
     'Die Seite hat keine og:title/og:description/og:image-Tags; geteilte Links sehen schwach aus.',
     'Open-Graph-Tags ergänzen.'),
    ('og_incomplete', 'Open-Graph-Tags unvollständig', 'low', 'social',
     'Einige von og:title, og:description, og:image oder og:url fehlen.',
     'Fehlende Tags ergänzen.'),
    ('twitter_card_missing', 'Twitter-Card fehlt', 'low', 'social',
     'Kein twitter:card-Tag gefunden (X greift sonst auf Open Graph zurück).',
     '<meta name="twitter:card" content="summary_large_image"> ergänzen.'),
    ('schema_invalid_json', 'Ungültiges JSON-LD', 'high', 'structured_data',
     'Ein JSON-LD-Block lässt sich nicht parsen und wird von Suchmaschinen ignoriert.',
     'Den angezeigten JSON-Syntaxfehler beheben.'),
    ('schema_missing_required', 'Strukturierte Daten: Pflichtangaben fehlen', 'medium', 'structured_data',
     'Einem schema.org-Element fehlen Eigenschaften, die Google für Rich Results verlangt.',
     'Die in den Details genannten Eigenschaften ergänzen.'),
    ('schema_missing_recommended', 'Strukturierte Daten: empfohlene Angaben fehlen', 'low', 'structured_data',
     'Einem schema.org-Element fehlen empfohlene Eigenschaften.',
     'Ergänzen, soweit die Information vorhanden ist.'),
    ('schema_structure', 'Strukturierte Daten: Strukturfehler', 'medium', 'structured_data',
     'Einem JSON-LD-Element fehlt @type, der @context ist falsch oder ein Wert fehlerhaft.',
     'Markup korrigieren.'),
    ('schema_none', 'Keine strukturierten Daten', 'low', 'structured_data',
     'Die Seite hat weder JSON-LD noch Microdata.',
     'schema.org-Markup passend zum Seitentyp ergänzen.'),
    ('hreflang_invalid', 'Ungültiger hreflang-Wert', 'high', 'international',
     'Ein hreflang-Wert ist keine gültige Sprache (ISO 639-1) mit optionaler Region (ISO 3166-1).',
     'Werte wie de, de-AT oder x-default verwenden.'),
    ('hreflang_no_return', 'hreflang-Rückverweis fehlt', 'medium', 'international',
     'Die Seite verweist auf eine Alternative, die nicht zurückverlinkt. Angaben müssen gegenseitig sein.',
     'Passenden hreflang-Link auf der alternativen Seite ergänzen.'),
    ('hreflang_no_self', 'Selbstreferenzierendes hreflang fehlt', 'low', 'international',
     'Die Seite nennt Alternativen, aber nicht sich selbst.',
     'hreflang-Eintrag für die eigene URL ergänzen.'),
    ('hreflang_no_x_default', 'hreflang x-default fehlt', 'low', 'international',
     'Für Nutzer mit nicht passender Sprache ist kein x-default angegeben.',
     'hreflang="x-default" ergänzen.'),
    ('hreflang_broken', 'hreflang zeigt auf nicht indexierbare URL', 'high', 'international',
     'Eine alternative URL leitet weiter, liefert einen Fehler oder ist noindex/anders kanonisiert.',
     'hreflang nur auf indexierbare 200-URLs setzen.'),
    ('hreflang_conflict', 'Widersprüchliche hreflang-Angaben', 'medium', 'international',
     'Derselbe Sprachcode zeigt auf mehrere URLs.',
     'Eine URL pro Sprache/Region verwenden.'),
    ('hreflang_lang_mismatch', 'html lang weicht von hreflang ab', 'low', 'international',
     'Das lang-Attribut der Seite passt nicht zu ihrer eigenen hreflang-Sprache.',
     'Beide Werte angleichen.'),
    ('intl_duplicate', 'Doppelte Seiten über Sprachversionen', 'medium', 'international',
     'Seiten in verschiedenen Sprachbereichen haben denselben Inhalt und sind nicht per hreflang verbunden.',
     'Inhalte übersetzen oder die Versionen per hreflang verbinden.'),
    ('sitemap_missing', 'Keine XML-Sitemap gefunden', 'medium', 'sitemap',
     'Weder in robots.txt angegeben noch unter /sitemap.xml gefunden.',
     'Sitemap erzeugen (kann der Sitemap-Manager) und in robots.txt angeben.', 'site'),
    ('sitemap_invalid', 'XML-Sitemap fehlerhaft', 'high', 'sitemap',
     'Eine Sitemap ist nicht abrufbar oder verletzt das Sitemap-Protokoll.',
     'Die aufgeführten Fehler beheben.', 'site'),
    ('sitemap_not_in_robots', 'Sitemap nicht in robots.txt angegeben', 'low', 'sitemap',
     'Es gibt eine Sitemap, aber robots.txt hat keine Sitemap:-Zeile.',
     "'Sitemap: <url>' in robots.txt ergänzen.", 'site'),
    ('sitemap_non_indexable', 'Nicht indexierbare URL in der Sitemap', 'high', 'sitemap',
     'Die Sitemap enthält eine URL, die weiterleitet, fehlerhaft, noindex, gesperrt oder anders kanonisiert ist.',
     'Nur indexierbare, kanonische 200-URLs in die Sitemap aufnehmen.'),
    ('not_in_sitemap', 'Indexierbare Seite fehlt in der Sitemap', 'low', 'sitemap',
     'Die Seite ist indexierbar, steht aber in keiner Sitemap.',
     'In die Sitemap aufnehmen.'),
    ('geo_ai_search_blocked', 'KI-Such-Crawler in robots.txt gesperrt', 'high', 'geo',
     'robots.txt sperrt mindestens einen Such-Crawler von ChatGPT, Claude, Perplexity, Google oder Bing. Die Website kann dort nicht als Quelle erscheinen.',
     'Die genannten Crawler in robots.txt für die Website freigeben.', 'site'),
    ('geo_ai_user_blocked', 'Nutzer-Abrufe der KI-Dienste gesperrt', 'low', 'geo',
     'ChatGPT-User, Claude-User oder Perplexity-User sind gesperrt. Antworten können die Seite dann nicht live lesen, wenn Nutzer danach fragen.',
     'Diese Nutzer-Abrufe zulassen, sofern es keinen bewussten Grund für die Sperre gibt.', 'site'),
    ('geo_llms_missing', 'Keine llms.txt', 'low', 'geo',
     'Unter /llms.txt liegt keine Markdown-Übersicht. Der Vorschlag (llmstxt.org) ist kein offizieller Standard der großen Anbieter, schadet aber nicht.',
     'Kurze Markdown-Datei /llms.txt mit den wichtigsten Seiten anlegen.', 'site'),
    ('geo_entity_missing', 'Startseite ohne Organisation/Person in strukturierten Daten', 'medium', 'geo',
     'Auf der Startseite fehlt ein Organization-, LocalBusiness- oder Person-Knoten. KI-Systeme erkennen die Marke so schlechter als Entität.',
     'Organization bzw. LocalBusiness mit Name, Adresse, Logo und sameAs-Profilen auszeichnen.'),
    ('geo_no_answer_first', 'Keine direkte Antwort am Anfang', 'low', 'geo',
     'Der erste Absatz ist zu kurz oder zu lang für eine eigenständige Antwort. Kompakte Antwortabsätze werden in KI-Antworten leichter zitiert.',
     'Den ersten Absatz als eigenständige Antwort in etwa 40–60 Wörtern formulieren.'),
    ('geo_no_question_headings', 'Längerer Text ohne Frage-Überschriften', 'low', 'geo',
     'Der Text hat über 600 Wörter, aber weder H2/H3 in Frageform noch einen FAQ-Block.',
     'Einige Zwischenüberschriften als echte Nutzerfragen formulieren und direkt darunter beantworten.'),
    ('geo_no_lists_tables', 'Längerer Text ohne Listen oder Tabellen', 'low', 'geo',
     'Der Text hat über 600 Wörter, aber keine Liste und keine Tabelle.',
     'Schritte, Vergleiche und Kennzahlen als Liste oder Tabelle aufbereiten.'),
    ('geo_no_sources', 'Längerer Text ohne externe Quellen', 'low', 'geo',
     'Der Text hat über 800 Wörter, verlinkt aber keine externe Quelle.',
     'Aussagen mit Herstellerangaben, Normen oder Studien belegen und verlinken.'),
    ('geo_long_paragraphs', 'Sehr lange Absätze', 'low', 'geo',
     'Mindestens ein Absatz hat über 120 Wörter. Lange Blöcke lassen sich schlecht als Antwort herauslösen.',
     'Lange Absätze teilen; jeder Absatz sollte für sich verständlich sein.'),
    ('geo_no_date', 'Artikel ohne Datum', 'low', 'geo',
     'Ein Article/BlogPosting hat weder dateModified noch datePublished.',
     'dateModified und datePublished im Schema angeben und sichtbar auf der Seite zeigen.'),
    ('geo_stale', 'Artikel seit über 18 Monaten nicht aktualisiert', 'low', 'geo',
     'Das jüngste Datum im Article-Schema ist älter als 18 Monate. KI-Antworten bevorzugen aktuelle Quellen.',
     'Inhalt prüfen, aktualisieren und dateModified anpassen.'),
    ('geo_no_author', 'Artikel ohne Autor', 'low', 'geo',
     'Ein Article/BlogPosting nennt keinen author.',
     'Autor mit Name und möglichst Profilseite angeben.'),
    ('geo_snippet_limited', 'Textauszüge für Suche und KI eingeschränkt', 'medium', 'geo',
     'nosnippet, max-snippet unter 50 Zeichen oder data-nosnippet auf mindestens der Hälfte des Textes. Google darf dann kaum etwas zitieren, auch nicht in AI Overviews.',
     'Snippet-Grenzen lockern (max-snippet:-1) und data-nosnippet nur für Nebensachen verwenden.'),
    ('geo_hidden_instructions', 'Mögliche versteckte Anweisungen an KI-Systeme', 'high', 'geo',
     'Im HTML stehen Formulierungen, die sich an Sprachmodelle richten (etwa „ignore previous instructions“), in Kommentaren, Attributen oder verstecktem Text, oder auffällig viele unsichtbare Steuerzeichen. Das gilt als Manipulation und kann auf eine gehackte Seite hindeuten.',
     'Fundstellen prüfen und entfernen; bei unbekannter Herkunft die Website auf Schadcode untersuchen.'),
    ('geo_schema_not_visible', 'Strukturierte Daten nicht sichtbar', 'medium', 'geo',
     'Überschrift, Produktname, Preis oder FAQ-Fragen aus dem JSON-LD stehen nicht im sichtbaren Text. Google verlangt, dass ausgezeichnete Inhalte für Nutzer sichtbar sind.',
     'Die Werte sichtbar auf der Seite zeigen oder aus dem Markup entfernen.'),
    ('geo_date_inconsistent', 'Widersprüchliche Datumsangaben', 'low', 'geo',
     'Im Artikel-Schema liegt ein Datum in der Zukunft, dateModified vor datePublished, oder das sichtbare Datum weicht über 30 Tage ab.',
     'datePublished, dateModified und das sichtbare Datum aufeinander abstimmen.'),
    ('geo_brand_inconsistent', 'Markenname uneinheitlich', 'low', 'geo',
     'Der Markenname aus dem Organization-Schema bzw. og:site_name steht nicht im Title oder in Open Graph, oder beide Namen weichen voneinander ab. KI-Systeme ordnen die Marke dann schwerer als eine Entität zu.',
     'Denselben Markennamen in Title, og:site_name und Organization-Schema verwenden.'),
    ('geo_ai_meta_restricted', 'KI-Crawler per Meta-Tag oder Header ausgeschlossen', 'medium', 'geo',
     'Ein Meta-Tag oder X-Robots-Tag schließt einen KI-Such-Crawler aus (z. B. <meta name="GPTBot" content="noindex">), oder noai/noimageai ist gesetzt. noai ist kein Standard, zeigt aber den Wunsch, nicht von KI genutzt zu werden.',
     'Crawler-spezifische Sperren und noai entfernen, wenn die Seite in KI-Antworten erscheinen soll.'),
    ('geo_cloudflare_ai_block', 'Cloudflare sperrt KI-Crawler in robots.txt', 'medium', 'geo',
     'robots.txt enthält einen von Cloudflare verwalteten Abschnitt („Cloudflare Managed content“), der KI-Crawler komplett ausschließt. Cloudflare fügt ihn über die KI-Crawler-Einstellungen ein, oft ohne dass die Datei bewusst bearbeitet wurde.',
     'In Cloudflare unter Security → Bots bzw. AI Crawl Control prüfen, welche Crawler gesperrt sein sollen.', 'site'),
    ('geo_content_signal_restrictive', 'Content-Signal schließt KI-Suche oder KI-Antworten aus', 'medium', 'geo',
     'Eine Content-Signal-Zeile in robots.txt setzt search=no oder ai-input=no für alle oder für KI-Crawler. Das signalisiert, die Inhalte nicht für Suchergebnisse bzw. KI-Antworten zu verwenden. ai-train=no allein wird nicht gemeldet.',
     'search=yes und ai-input=yes setzen, wenn die Website in KI-Antworten erscheinen soll; ai-train=no kann bleiben.', 'site'),
    ('geo_llms_incomplete', 'llms.txt unvollständig', 'low', 'geo',
     '/llms.txt ist vorhanden, folgt aber nicht dem Aufbau aus llmstxt.org: H1-Titel, Kurzbeschreibung mit „>“, Abschnitte mit „##“ und Links im Format „- [Titel](URL)“.',
     'Datei ergänzen; einen Entwurf aus dem letzten Crawl erzeugt der GEO-Check unter „llms.txt-Entwurf“.', 'site'),
    ('robots_googlebot_blocked', 'robots.txt sperrt Googlebot, den Crawler dieser Werkbank aber nicht', 'high', 'indexability',
     'Die Startseite ist für Googlebot gesperrt, für den Crawler der Werkbank aber erreichbar. Brave Search crawlt nur, was Googlebot crawlen darf, und folgt damit der Googlebot-Sperre; dieser Crawl zeigt die Sperre sonst nicht.',
     'Die Googlebot-spezifische Disallow-Regel prüfen und entfernen, wenn die Seite in Google und Brave Search erscheinen soll.', 'site'),
    ('robots_bingbot_blocked', 'robots.txt sperrt Bingbot, den Crawler dieser Werkbank aber nicht', 'high', 'indexability',
     'Die Startseite ist für Bingbot gesperrt, für den Crawler der Werkbank aber erreichbar. Bing kann die Website dann nicht crawlen.',
     'Die Bingbot-spezifische Disallow-Regel prüfen und entfernen, wenn die Seite in Bing und Copilot erscheinen soll.', 'site'),
    ('robots_bingbot_group_incomplete', 'Bingbot-Gruppe in robots.txt ohne die allgemeinen Sperren', 'medium', 'indexability',
     'robots.txt hat eine eigene Bingbot-Gruppe, in der Disallow-Regeln der allgemeinen Gruppe (User-agent: *) fehlen. Laut Bing ignoriert Bingbot die allgemeine Gruppe, sobald es eine eigene findet, und crawlt diese Pfade dann.',
     'Alle gewünschten Disallow-Regeln auch in die Bingbot-Gruppe übernehmen oder die Bingbot-Gruppe entfernen.', 'site'),
    ('sitemap_lastmod_missing', 'Sitemap ohne lastmod-Angaben', 'low', 'sitemap',
     'Keine URL der Sitemap hat ein lastmod-Datum. Bing nennt lastmod ausdrücklich als Aktualitätssignal; ein erfundener Wert wäre schlechter als gar keiner.',
     'Nur tatsächliche Änderungsdaten als lastmod ausgeben (aus dem CMS), nicht das Abrufdatum.', 'site'),
    ('bing_legacy_ai_directives', 'noarchive/nocache: Bing ersetzt sie durch AI-Preferences', 'low', 'indexability',
     'Die Seite nutzt noarchive oder nocache. Microsoft ersetzt sie für KI-Training und Grounding durch ai-training und ai-grounding (wirksam ab 1.2.2027, Frist zur Umstellung 1.3.2027). Wer Inhalte vom Grounding ausnehmen will, muss die neuen Angaben veröffentlichen und ab 15.12.2026 eine befristete Einstellung in den Bing Webmaster Tools setzen.',
     'Prüfen, ob die Angabe bewusst gesetzt ist, und in der Seite <meta name="Bingbot" content="ai-grounding:disallow"> (oder allow) ergänzen; Training lässt sich auch in robots.txt steuern.'),
]

RULES: dict[str, Rule] = {r[0]: Rule(*r) for r in _R}

# Provenance is deliberately separate from severity. A warning may be useful
# without representing a Google requirement or a proven ranking signal.
# Keep this mapping explicit so a newly introduced rule cannot silently
# become a claimed Google policy.
RULE_CLASSIFICATIONS = (
    "technical_requirement",
    "google_recommendation",
    "seo_heuristic",
    "geo_experiment",
)
TECHNICAL_REQUIREMENT_IDS = frozenset({
    "http_5xx", "http_4xx", "fetch_error", "redirect_loop",
    "redirect_broken", "broken_internal_link", "broken_image",
    "noindex", "blocked_by_robots",
    "robots_blocks_site", "robots_unreachable", "canonical_invalid",
    "canonical_broken", "not_https", "mixed_content", "insecure_form",
    "schema_invalid_json", "sitemap_invalid",
})
GOOGLE_RECOMMENDATION_IDS = frozenset({
    "redirect_chain", "link_to_redirect", "empty_anchor",
    "canonical_multiple", "canonical_chain", "title_missing",
    "title_duplicate", "description_duplicate", "duplicate_content",
    "https_not_enforced", "img_alt_missing", "img_large",
    "viewport_missing", "viewport_not_responsive",
    "schema_missing_required", "schema_missing_recommended",
    "schema_structure", "hreflang_invalid", "hreflang_no_return",
    "hreflang_broken", "hreflang_conflict", "sitemap_non_indexable",
})
SEO_HEURISTIC_IDS = frozenset({
    "slow_response", "html_too_large", "redirect_temporary",
    "nofollow_internal", "orphan_page", "deep_page", "single_inlink",
    "robots_missing", "canonical_missing", "pagination_canonical",
    "title_too_long", "title_too_short", "description_missing",
    "description_too_long", "description_too_short",
    "h1_missing", "h1_multiple", "h1_duplicate", "heading_skipped",
    "thin_content", "template_content", "near_duplicate_content",
    "url_too_long", "url_uppercase", "url_underscores",
    "url_many_params", "url_non_ascii", "url_double_slash",
    "hsts_missing", "img_no_dimensions", "img_legacy_format",
    "render_blocking", "favicon_missing", "og_missing",
    "og_incomplete", "twitter_card_missing", "schema_none",
    "robots_googlebot_blocked", "robots_bingbot_blocked", "robots_bingbot_group_incomplete",
    "sitemap_lastmod_missing", "bing_legacy_ai_directives",
    "hreflang_no_self", "hreflang_no_x_default", "sitemap_missing",
    "sitemap_not_in_robots", "not_in_sitemap", "lang_missing",
    "meta_refresh", "broken_external_link", "robots_syntax",
    "canonicalised", "title_multiple", "description_multiple",
    "host_variants", "doctype_missing", "html_structure",
    "duplicate_ids", "charset_missing", "hreflang_lang_mismatch",
    "intl_duplicate",
})
GOOGLE_DOCUMENTATION = {
    "technical_requirement": "https://developers.google.com/search/docs/essentials/technical",
    "google_recommendation": "https://developers.google.com/search/docs/fundamentals/seo-starter-guide",
}
# A category-level documentation link is a starting point, NOT evidence
# that Google mandates a particular threshold or recommendation.
CLASSIFICATION_LABELS = {
    "technical_requirement": "Technisches Problem (kontextabhängig)",
    "google_recommendation": "Google-Empfehlung / Best Practice",
    "seo_heuristic": "SEO-Heuristik (keine Google-Vorgabe)",
    "geo_experiment": "GEO-Hypothese (nicht als Rankingfaktor belegt)",
}
PROFILE_IDS = ("google", "bing", "brave", "geo")


def classify_rule(rule_id: str) -> str:
    """Return provenance; does not change the existing score or severity."""
    if rule_id not in RULES:
        raise KeyError(rule_id)
    if rule_id.startswith("geo_"):
        return "geo_experiment"
    if rule_id in TECHNICAL_REQUIREMENT_IDS:
        return "technical_requirement"
    if rule_id in SEO_HEURISTIC_IDS:
        return "seo_heuristic"
    if rule_id in GOOGLE_RECOMMENDATION_IDS:
        return "google_recommendation"
    return "seo_heuristic"


def rule_provenance(rule_id: str) -> dict:
    classification = classify_rule(rule_id)
    return {
        "classification": classification,
        "classification_label": CLASSIFICATION_LABELS[classification],
        "google_documentation": GOOGLE_DOCUMENTATION.get(classification),
        "google_requirement": False if classification != "technical_requirement" else None,
    }


def rule_profiles(rule_id: str) -> tuple[str, ...]:
    """Return profiles with a documented or explicitly classified relationship to this rule."""
    classification = classify_rule(rule_id)
    profiles = []
    if classification in ("technical_requirement", "google_recommendation"):
        profiles.append("google")
    evidence = engine_guidance(rule_id)
    profiles.extend(
        engine for engine in ("bing", "brave")
        if evidence[engine]["status"] == "related_guidance"
    )
    if classification == "geo_experiment":
        profiles.append("geo")
    return tuple(profiles)


PROFILE_RULE_IDS = {
    profile: frozenset(rule_id for rule_id in RULES if profile in rule_profiles(rule_id))
    for profile in PROFILE_IDS
}


CATEGORIES = sorted({r.category for r in RULES.values()})

_REMEDIATION = {
    "geo_snippet_limited": {
        "version": 1,
        "steps": [
            "Prüfe zuerst den aktuellen Befund und die beabsichtigte Vorschau. Bei einem älteren Befund ohne Messdetails starte einen neuen Crawl.",
            "Prüfe nosnippet und max-snippet im Robots-Meta-Tag und X-Robots-Tag. nosnippet unterbindet Textauszüge. max-snippet:-1 hebt nur das allgemeine Zeichenlimit auf. data-nosnippet gilt weiterhin.",
            "Google unterstützt data-nosnippet als boolesches Attribut auf div, span und section. Auch data-nosnippet=\"false\" markiert den Inhalt. Prüfe Fundstelle und Geltungsbereich vor einer Änderung.",
            "Behalte beabsichtigte Ausschlüsse bei, etwa Download- und Bestätigungstexte. Prüfe markierten Hauptinhalt manuell und ändere nur unbeabsichtigt betroffene Bereiche.",
            "Kontrolliere die betroffenen URLs nach einer manuellen Änderung erneut. Ein freigegebener Textauszug garantiert keine Aufnahme in ein Suchergebnis oder eine KI-Antwort.",
        ],
    },
}


def rule_dict(rule_id: str) -> dict:
    r = RULES[rule_id]
    remediation = _REMEDIATION.get(rule_id)
    return {"id": r.id, "title": r.title, "severity": r.severity, "category": r.category,
            "description": r.description, "fix": r.fix, "scope": r.scope,
            **rule_provenance(rule_id),
            "search_engines": engine_guidance(rule_id),
            **({"remediation": remediation} if remediation else {}),
            "profiles": list(rule_profiles(rule_id))}
