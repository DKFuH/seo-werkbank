# CRO-Seitencheck – Konzept

Stand: 31.12.2026 · Status: Entwurf, wartet auf Freigabe

## Ziel

Die Seite „Conversion & Trust“ prüft ausgewählte Seiten so, wie Besucher sie auf Handy und Desktop sehen,
und zeigt belegte Schwächen in der Reihenfolge der Besucherzahlen. Auf Wunsch bewertet die KI zusätzlich
Text und Nutzenversprechen.

Heute gibt es nur Handeinträge und Textsignale (`/conversion-trust`, `/research-quality`). Beide nennen
sichtbares Layout und mobile Ansicht ausdrücklich als „nicht geprüft“. Diese Lücke schließt der Check.

Er muss in jeder Installation funktionieren: mit Matomo, mit Google Analytics 4 (GA4) oder ganz ohne Analytics.

## Nicht enthalten

- Touchpoints, Leads, Umbenennung der Werkbank
- Absenden von Formularen, Klicks auf Buttons, Zustimmung zu Cookie-Bannern
- CRO-Score, Conversion-Prognosen, Änderung des SEO-Scores
- Conversions pro Seite (Matomo liefert sie in der heutigen Anbindung nur für die ganze Website)
- geplante Läufe, A/B-Tests, Wettbewerberseiten

## Ansätze

| Ansatz | Abwägung |
|---|---|
| A: Regeln im normalen Crawl | schnell, sieht aber nur den Code und nicht das Layout |
| **B: eigener Browser-Check** | sieht das echte Layout, braucht Playwright und mehr Zeit |
| **C: KI-Bewertung** | beurteilt Text, schwankt aber und kann Kosten verursachen |

**Entschieden:** B und C zusammen. Daten kommen aus Matomo oder GA4, je nachdem, was verfügbar ist.
B funktioniert vollständig ohne C.

## Ablauf

1. Seiten wählen: Vorschlag der 10 meistbesuchten oder eigene Auswahl, höchstens 25 pro Lauf.
2. „Seiten prüfen“ startet einen Hintergrundjob, pro Website nur einen gleichzeitig.
3. Pro Seite erscheinen Handy- und Desktop-Screenshot, Befunde und Besuche.
4. „KI-Bewertung“ ist ein eigener Klick pro Seite, nie automatisch.
5. Befunde erscheinen als Vorschlag im Prioritäten-Center. Erst die Bestätigung erzeugt eine Maßnahme.

## Besucherdaten

Reihenfolge bei „Automatisch“, jeweils letzte 90 Tage:

1. Matomo: Einstiege pro Seite
2. GA4: Sitzungen pro Landingpage
3. Search Console: Klicks pro Seite
4. nichts davon: indexierbare Seiten nach interner Verlinkung, ohne Besuchszahl

- Matomo, GA4 oder Search Console lassen sich auch fest wählen.
- Fällt bei „Automatisch“ eine Quelle aus, folgt die nächste, mit sichtbarem Hinweis. Eine fest gewählte
  Quelle wird nicht still ersetzt.
- Die Oberfläche nennt immer Quelle, Kennzahl und Zeitraum. Werte verschiedener Quellen werden nie gemischt.
- Vorhanden ist die Auswahl Matomo/GA4 in `_load_analytics` (`api/url_portfolio.py`). Sie wandert in einen
  gemeinsamen Dienst. Das URL-Portfolio behält sein Verhalten.
- URLs werden für den Abgleich normalisiert (Query-Strings zusammengefasst). Nur Seiten des letzten eigenen
  Crawls sind wählbar. Ohne abgeschlossenen Crawl verweist die Seite auf den Crawler.

## Browser-Check

Zwei Ansichten: Handy 390 × 844 mit Touch, Desktop 1440 × 900.

| Prüfpunkt | Befund, wenn |
|---|---|
| CTA sichtbar | kein erkannter CTA im ersten Bildschirm |
| CTA vorhanden | auf der ganzen Seite kein CTA erkannt |
| Konkurrierende CTAs | mehr als 3 verschiedene CTA-Ziele im ersten Bildschirm |
| Formularlänge | mehr als 6 sichtbare Pflichtfelder |
| Formularbeschriftung | sichtbares Feld ohne Label oder zugänglichen Namen |
| Telefon | sichtbare Telefonnummer ohne `tel:`-Link (nur Handy) |
| Vertrauen | kein Hinweis auf Bewertungen, Ansprechpartner oder Referenzen erkannt |
| Verdeckung | Cookie-Banner oder Overlay liegt über dem CTA |

- CTA-Erkennung nutzt Links und Buttons mit deutschen und englischen Begriffen, eine gemeinsame Liste statt
  der heutigen zwei. Eigene Begriffe je Website sind nicht Teil dieser Version.
- Grenzwerte sind Faustregeln und werden als „Heuristik“ gekennzeichnet, nicht als Messwert.
- „Nicht erkannt“ heißt nicht „fehlt“. Vertrauenshinweise sind keine Echtheitsprüfung.
- Lässt sich ein Punkt nicht prüfen, steht dort „nicht prüfbar“ statt eines Befunds.

## Technik und Sicherheit

- Der vorhandene `Renderer` bleibt für Crawls unverändert. Der Check nutzt dieselbe Anfragenprüfung, lässt aber
  Bilder und Schriften zu. SSRF-Schutz, Weiterleitungssperre und gesperrte WebSockets bleiben aktiv.
- robots.txt wird wie beim Crawl beachtet.
- Seitenaufrufe können in der Analytics der geprüften Website auftauchen. Anfragen an bekannte Tracker
  (`TRACKER_DOMAINS`) werden deshalb blockiert.
- Ohne Playwright oder Chromium bleibt der Startknopf gesperrt, mit Link zur Anleitung in `DOCKER_FULL.md`.
- Eine fehlerhafte Seite beendet nicht den Lauf. Ihr Fehler steht am Ergebnis.
- Neue Tabellen für Lauf und Seitenergebnis, eine Alembic-Migration. Abgebrochene Läufe werden beim Neustart
  als unterbrochen markiert, wie beim URL-Portfolio.
- Screenshots zeigen nur den ersten Bildschirm und liegen als JPEG unter `data_dir`, nicht in der Datenbank.
  Aufbewahrt werden die letzten 3 Läufe pro Website. Beim Löschen der Website verschwinden auch die Dateien.
- Lauf, Ergebnis und Screenshot sind nur für den Besitzer der Website abrufbar.

## KI-Bewertung

- Neue Aufgabe `cro_assessment` im vorhandenen KI-Job-System, mit dem eingestellten Anbieter (Ollama oder
  OpenAI-kompatibel). Ohne Anbieter erscheint ein Hinweis auf die Einstellungen.
- Eingabe: Titel, H1, Text des ersten Bildschirms, gekürzter Seitentext, CTA-Texte und Befunde. Seitentext gilt
  als Daten, nie als Anweisung.
- Ausgabe: Ist in 5 Sekunden klar, was angeboten wird und für wen? Welche Einwände bleiben offen? Bis zu 3
  konkrete Textvorschläge. Fehlende Fakten werden als `[PRÜFEN: …]` markiert.
- **Screenshots gehen nicht an die KI.** Viele lokale Modelle können keine Bilder lesen, und externe Anbieter
  bekämen sonst mehr Daten als nötig.
- Die KI-Bewertung ist als solche gekennzeichnet und erzeugt keine Einträge im Prioritäten-Center.

## Prioritäten-Center

- Quelle ist nur der letzte abgeschlossene Lauf, höchstens 15 Vorschläge, einer pro Seite mit allen Befunden.
- Ohne Besuchszahl bleibt die Wirkung auf der niedrigsten Stufe.

## Tests

- Prüfregeln gegen feste Messwerte, ohne Browser
- Quellenwahl: nur Matomo, nur GA4, beide, nur Search Console, keine, Ausfall einer Quelle
- Browser-Test mit lokaler Testseite, übersprungen ohne Chromium
- Zugriffsschutz für Lauf und Screenshot, Aufräumen der Dateien
- Frontend: leerer Zustand, Playwright fehlt, laufender Job, Ergebnis
- vorhandene Tests des URL-Portfolios bleiben grün

GA4 ist in diesem Projekt noch nicht mit einem echten Konto verifiziert. Das bleibt in `KNOWN_LIMITATIONS.md`
vermerkt, bis es jemand getestet hat.

## Doku

`CONVERSION_TRUST.md`, `FEATURES.md`, `API.md`, `KNOWN_LIMITATIONS.md`, `CHANGELOG.md`. `/research-quality`
verweist auf den neuen Check. Beispiele und Testdaten sind neutral, ohne echte Firmen- oder Kundendaten.
