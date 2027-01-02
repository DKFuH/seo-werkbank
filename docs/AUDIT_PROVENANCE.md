# Herkunft und Aussagekraft der Audit-Regeln

Die Audit-Werkbank trennt ab sofort **Schweregrad** und **Herkunft der Aussage**.
`rule_dict(id)` liefert zusätzlich `classification`, `classification_label`,
`google_documentation` und `google_requirement`. Das ist ein erster, bewusst
konservativer Metadaten-Schritt, **keine offizielle Google-Zertifizierung**.

| classification | Interpretation |
| --- | --- |
| `technical_requirement` | Technisches Problem mit direktem Bezug auf Abrufbarkeit, Indexierbarkeit oder valide Verarbeitung; nicht jede betroffene Seite muss indexierbar sein. |
| `google_recommendation` | Bekannte Best Practice. Die genaue Relevanz ist URL- und Feature-abhängig. |
| `seo_heuristic` | SEO-Erfahrungswert: redaktionelle oder technische Faustregel, keine verbindliche Google-Vorgabe. |
| `geo_experiment` | Experimentelle Heuristik für KI-Antwortsysteme; kein nachgewiesener Google-Rankingfaktor. |

## Wichtige Grenzen

- Google verlangt **keine** fixen Title- oder Description-Zeichenlängen, keine
  Mindestwortzahl von 200, keine durchgehend einzigartige H1 und keine `llms.txt`.
- `robots.txt`, `noindex`, Canonical und andere Angaben können absichtlich
  gesetzt sein. Nicht jeder Fund ist ein Fehler.
- Die Klasse `technical_requirement` bedeutet **nicht**, dass Google jede
  Seitenabweichung als Richtlinienverstoß wertet. Der konkrete Seitenzweck zählt.
- Ein allgemeiner Link zu Googles Dokumentation belegt **keine** individuelle
  Schwelle; deshalb sind heuristische und GEO-Regeln nicht mit solchen Links
  ausgezeichnet.
- Ab Bewertungsmodell 2 sind die bisherigen llms.txt-Befunde aus neuen Audits
  und deren Score entfernt; die Such-Crawler-Prüfung umfasst nun BraveSearchBot.
  Frühere Scores bleiben gespeichert. Unterschiedliche
  Modellversionen sind nicht direkt vergleichbar. Zusätzlich berechnet die
  Audit-Ansicht Google-, Bing-, Brave- und GEO-Profil-Scores mit denselben
  Schweregrad-Abzügen, aber jeweils nur aus den zugeordneten Regeln.
  [Google Search Central](https://developers.google.com/search/docs/fundamentals/ai-optimization-guide)
  beschreibt `llms.txt` und Markdown als nicht erforderlich für Google Search
  und dessen KI-Funktionen; andere Dienste können anders vorgehen.
- Der GEO-Crawlercheck berücksichtigt Googlebot, Bingbot und BraveSearchBot
  getrennt. Brave dokumentiert bei fehlender BraveSearchBot-Gruppe den Rückgriff
  auf Googlebot-Regeln: [Brave Search Crawler](https://search.brave.com/help/brave-search-crawler).
  Die Prüfung wertet nicht sämtliche dort beschriebenen KI-Nutzungspräferenzen aus.
  Ab Bewertungsmodell 3 wird `Content-Usage` als bekannte Anweisung erfasst;
  der GEO-Check zeigt Rohbelege ohne die Umsetzung oder Geltung zu bewerten.
  Insbesondere werden Pfadpriorität und anbieterspezifischer Vorrang nicht berechnet.
  [Microsofts angekündigte Einstellungen](https://blogs.bing.com/search/2026/10/your-content-your-choice-clearer-preferences-for-training-and-grounding/)
  unterscheiden Training und Grounding; sie sind nicht mit Crawling gleichzusetzen
  und werden laut Microsoft ab 1. Februar 2027 beim Crawling berücksichtigt.
- Die Suchmaschinen-Scores sind keine Rankingschätzung und kein Compliance-
  Score. Bing und Brave berücksichtigen nur Regeln mit hinterlegter
  thematischer Dokumentation; `not_evaluated`-Regeln werden nicht eingerechnet.
- Wegen der unterschiedlichen Zahl zugeordneter Regeln sind die Profil-Scores
  nicht direkt zwischen Suchmaschinen vergleichbar. Der GEO-Crawlscore nutzt
  GEO-Befunde des gemeinsamen Crawls und ist nicht identisch mit dem separaten
  GEO-Check für eine einzelne URL.

## Regelursprung

Die 95 Regel-IDs aus OpenSEOSuite 0.1.0 (Fork-Basis `1c112a5`) sind als „OpenSEOSuite“ gekennzeichnet. Die Regeln können seitdem in Text oder Verhalten geändert worden sein. Später hinzugefügte Regel-IDs tragen „SEO-Werkbank“. Dieser Ursprung belegt keine Vorgabe einer Suchmaschine. Die Suchmaschinenprofile und Scores bleiben unabhängig davon.

Das [Regelhandbuch](AUDIT_REGELHANDBUCH.md) beschreibt jede Audit- und GEO-Regel einzeln. Nach Änderungen am Katalog wird es mit `python scripts/generate_audit_rulebook.py` aktualisiert; ein Test prüft die Übereinstimmung.

## Darstellung in der Oberfläche

- **Site-Audit:** vier Profil-Kacheln (Google, Bing, Brave, GEO). Ein Klick
  filtert die Befundtabelle auf das Profil, ein zweiter hebt den Filter auf.
  Die Tabelle zeigt je Befund die Spalten „Regelursprung“, „Einordnung“ (Technisch,
  Google-Empfehlung, SEO-Erfahrungswert, GEO-Hypothese) und „Profile“.
- **Befund-Detailseite:** Karte „Einordnung“ mit der Klassifizierung und dem
  Status je Suchmaschine („dokumentiert · im Score“ bzw. „nicht bewertet“)
  samt Link zur Dokumentation.
- **Fundstellen:** In der Karte „Einordnung“ steht je Suchmaschine, ob ein Satz der Leitlinie die Prüfung wörtlich beschreibt
  („Zitat“) oder nur das Themenfeld („Themenbezug“), mit Abschnitt und Datum der Quelle
  (siehe [SEARCH_ENGINE_RULES.md](SEARCH_ENGINE_RULES.md)).
- **Exporte:** Der Issue-Export (CSV/XLSX/JSON) enthält die Spalten
  `rule_origin`, `classification` und `profiles`; der PDF-Bericht zeigt die Profil-Scores
  und je Befund die Spalte „Basis“.
- Jede Nicht-GEO-Regel steht explizit in genau einer der drei Mengen in
  `rules.py`; ein Test schlägt fehl, wenn eine neue Regel nicht eingeordnet ist.

Offizielle Anlaufstellen:

- <https://developers.google.com/search/docs/essentials>
- <https://developers.google.com/search/docs/fundamentals/seo-starter-guide>
- <https://developers.google.com/search/docs/crawling-indexing/consolidate-duplicate-urls>
- <https://developers.google.com/search/docs/appearance/structured-data/intro-structured-data>

## Nächste Arbeiten

1. Jede Regel einzeln durchsehen, mit relevanter konkreter Google-Quelle und
   Stand-Datum auszeichnen; für eigene Heuristiken statt Google-Zitat die
   Prüfmethodik dokumentieren.
2. Bewusst gesetzte `noindex`-, `canonical`-, `robots`- und
   Sprachvarianten gegen die gewünschte Indexierungsstrategie prüfen.
3. Fundstellen für Bing und Brave sind erfasst (Zitat oder Themenbezug). Offen: Google-Regeln einzeln belegen und die
   Bing-Regeln mit Stufe „Themenbezug“ durch einen Satz der Leitlinie ersetzen oder aus dem Profil nehmen.
4. Optional einen separaten technischen Google-Indexierungsstatus bilden –
   aber keinen scheinbar offiziellen Google-Compliance-Score behaupten.
5. Die Profil-Scores bei Bedarf nach gesonderter Validierung um eigene
   Gewichtungen oder historische Vergleiche erweitern.
