# SEO-Werkbank

[![CI](https://github.com/DKFuH/seo-werkbank/actions/workflows/ci.yml/badge.svg)](https://github.com/DKFuH/seo-werkbank/actions/workflows/ci.yml)
[![Security](https://github.com/DKFuH/seo-werkbank/actions/workflows/security.yml/badge.svg)](https://github.com/DKFuH/seo-werkbank/actions/workflows/security.yml)
[![Lizenz: MIT](https://img.shields.io/badge/Lizenz-MIT-green)](LICENSE)
![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-blue)
![Node 20](https://img.shields.io/badge/Node-20-339933)
![Selbst gehostet](https://img.shields.io/badge/selbst%20gehostet-ja-6366f1)
[![Mitmachen](https://img.shields.io/badge/PRs-willkommen-brightgreen)](CONTRIBUTING.md)

**SEO analysieren, Chancen erkennen und Maßnahmen nachvollziehbar steuern – auf der eigenen Infrastruktur.**

Die SEO-Werkbank bringt technische Website-Analysen, Suchdaten, Content-Arbeit und Monitoring in einer deutschsprachigen,
selbst gehosteten Plattform zusammen. Statt Ergebnisse aus mehreren Werkzeugen von Hand abzugleichen, kannst du Crawls
mit Google- und Bing-Daten verbinden, konkrete Ansatzpunkte prüfen und Änderungen samt Freigabe und Wirkung dokumentieren.

Open Source unter MIT-Lizenz. Für Crawling, Audits, Datenimporte und viele Auswertungen ist kein bezahlter API-Zugang nötig.
Projekt- und Messdaten liegen bei selbst gehostetem Betrieb in deiner Installation; optionale Anbieter werden nur mit
eigener Konfiguration angebunden. SEO-Werkbank ist eine Weiterentwicklung von
[OpenSEOSuite](https://github.com/Sushang-Agnihotri/OpenSEOSuite).

![Dashboard der SEO-Werkbank mit Demo-Daten](docs/screenshots/dashboard.png)

[Alle Funktionsbereiche als Screenshots ansehen →](docs/screenshots/README.md)

## Von der Analyse zur umsetzbaren Maßnahme

| Dein Ziel | Was die Werkbank dafür bietet |
| --- | --- |
| **Technische Probleme finden** | Website-Crawler mit optionalem JavaScript-Rendering, technisches Audit mit 122 Prüfregeln, interne Verlinkung, Sitemap-, Schema-, PageSpeed-, International- und Local-SEO-Analysen. Regelherkunft und getrennte Google-, Bing-, Brave- und GEO-Profile helfen, Befunde einzuordnen. |
| **Suchsichtbarkeit verstehen** | Google Search Console und Bing Webmaster Tools, IndexNow, Keyword- und SERP-Analysen, GSC-Keyword-Portfolio, Content-Gaps, Content-Decay- und Trendhinweise. CSV-Importe erleichtern den Einstieg ohne API-Verbindung. |
| **Content verbessern** | Content-Optimierung, WDF*IDF, Content-Refresh, Recherche, Content Studio und redaktionelle Entwürfe mit Diff, QA-Hinweisen und Freigabe. Optional lassen sich lokale oder kompatible KI-Anbieter einbinden. |
| **Änderungen sicher planen** | Redirects simulieren und nach Freigabe exportieren, Logfiles und 404s auswerten, JSON-LD vorbereiten, Backlinks und Quellenbelege prüfen. Die Werkbank ändert weder Serverkonfiguration noch CMS-Inhalte automatisch. |
| **Ergebnisse im Blick behalten** | SEO-Maßnahmen mit GSC-Vorher-Nachher-Daten, Website-Health, Monitoring und Benachrichtigungen, unveränderliche Berichts-Snapshots sowie PDF-, CSV- und Excel-Exporte. |
| **Eigene Workflows verbinden** | Optionaler MCP-Server für KI-Assistenten: Projektinformationen abrufen und ausgewählte Aktionen zur Bestätigung in der Weboberfläche vorlegen. |

Die vollständige, laufend ergänzte Funktionsliste findest du in der [Funktionsübersicht](docs/FEATURES.md).

### Ein anderer Anspruch an SEO-Daten

- **Messwert bleibt Messwert, Schätzung bleibt Schätzung.** Die Werkbank erfindet keine Suchvolumina, Rankings oder Conversion-Zahlen. Datenquellen, Heuristiken und Einschränkungen werden kenntlich gemacht.
- **Google ist nicht Bing.** Suchmaschinenprofile und Beobachtungen bleiben getrennt; IndexNow ist ein Hinweis an teilnehmende Suchmaschinen, keine Indexierungsgarantie.
- **Du behältst die Kontrolle.** Content-, Schema- und Redirect-Änderungen durchlaufen prüfbare Entwürfe. Veröffentlichung und Serveränderungen bleiben bei dir.
- **Ohne Tool-Lock-in starten.** Eigene Website-Crawls und CSV-Importe funktionieren ohne kostenpflichtige SEO-Datenbank. Optionale Dienste benötigen eigene Zugangsdaten; DataForSEO-Rankmessungen sind kostenpflichtig und werden nur ausdrücklich ausgelöst.

## Entwicklungsstand

**Aktive Vorabversion 0.1.0 – Stand 6. Dezember 2026.** Crawler, Audit, Imports, Auswertungen und Exporte sind implementiert
und automatisiert getestet. Zu den jüngsten Ausbauten zählen Bing-Daten-Snapshots, Backlink-Quellenanalyse, MCP-Unterstützung
mit bestätigungspflichtigen Aktionen und Docker-Wartung mit geprüftem Backup vor Updates.

Die Oberfläche und Integrationen entwickeln sich weiter: Nicht jeder Bedienablauf wurde manuell vollständig durchgeklickt,
und nicht jeder externe Anbieter wurde mit einem autorisierten Live-Konto Ende-zu-Ende verifiziert. Dazu gehören unter anderem
Google Search Console, Bing Webmaster Tools, PageSpeed und SERP-Anbieter. Ergebnisse hängen außerdem von verfügbaren
Zugangsdaten, Berechtigungen und Anbieterquoten ab. Die konkreten Grenzen stehen in [KNOWN_LIMITATIONS.md](KNOWN_LIMITATIONS.md);
Verifizierungsdetails und offene Arbeiten in [PROJECT_STATUS.md](PROJECT_STATUS.md) und der [Roadmap](docs/ROADMAP.md).

## Schnellstart

### Mit Docker

Voraussetzungen: Docker Compose v2 und Python 3.11+. Der Starthelfer richtet SEO-Werkbank, PostgreSQL und eine interne
Metasuche ein:

```bash
git clone https://github.com/DKFuH/seo-werkbank.git
cd seo-werkbank
python scripts/full_stack.py up
```

Unter Windows gegebenenfalls `py -3 scripts/full_stack.py up` verwenden. Danach
[http://localhost:8000](http://localhost:8000) öffnen und den ersten Administrator anlegen. Zugangsdaten werden lokal in
der ignorierten `.env` gespeichert. Informationen zu Updates, Backups und optionalem JavaScript-Rendering:
[Docker-Gesamtausgabe](docs/DOCKER_FULL.md).

### Ohne Docker (Windows)

```powershell
cd backend
python -m venv .venv
.venv\Scripts\pip install -e ".[dev]"
cd ..\frontend
npm install
npm run build
```

Anschließend `start-seo-werkbank.cmd` ausführen und [http://localhost:8000](http://localhost:8000) öffnen.
Weitere Installationsvarianten: [UPSTREAM_README.md](docs/UPSTREAM_README.md).

**Der erste Crawl:** Der [Anwender-Schnellstart](docs/SCHNELLSTART.md) führt durch Installation, Website, Crawl,
Search Console und die erste Content-Maßnahme. Das [Benutzerhandbuch](docs/BENUTZERHANDBUCH.md) erklärt die Funktionen
Schritt für Schritt; in der App gibt es zusätzliche Hilfe unter `/help`.

## Dokumentation

| Thema | Dokumente |
| --- | --- |
| Bedienung | [Anwender-Schnellstart](docs/SCHNELLSTART.md) · [Benutzerhandbuch](docs/BENUTZERHANDBUCH.md) · [Funktionen](docs/FEATURES.md) |
| Audits und Sichtbarkeit | [Herkunft der Auditregeln](docs/AUDIT_PROVENANCE.md) · [Suchmaschinen-Regeln](docs/SEARCH_ENGINE_RULES.md) · [Bing und IndexNow](docs/BING_INDEXNOW.md) · [GSC URL Inspection](docs/GSC_URL_INSPECTION.md) |
| Content und Datenquellen | [Content Intelligence](docs/INTELLIGENCE_MODULES.md) · [SEO-Datenanbieter](docs/SEO_DATA_PROVIDERS.md) · [KI-Sichtbarkeit](docs/AI_VISIBILITY.md) |
| Betrieb und Entwicklung | [Docker](docs/DOCKER_FULL.md) · [API](docs/API.md) · [Architektur](docs/ARCHITECTURE.md) · [Roadmap](docs/ROADMAP.md) · [Changelog](CHANGELOG.md) |
| Grenzen und Sicherheit | [Bekannte Grenzen](KNOWN_LIMITATIONS.md) · [Sicherheitsprüfung](docs/SECURITY_REVIEW.md) · [Sicherheitsmeldungen](SECURITY.md) |
| KI-Assistenten | [Lokaler MCP-Server](docs/MCP_SERVER.md) |

## Mitmachen

Beiträge sind willkommen – von Fehlermeldungen und Dokumentation bis zu neuen Prüfregeln.

1. Lies [CONTRIBUTING.md](CONTRIBUTING.md) für Entwicklungsumgebung und Pull-Request-Ablauf.
2. Wähle eine Aufgabe aus [good first issue](https://github.com/DKFuH/seo-werkbank/labels/good%20first%20issue),
   [help wanted](https://github.com/DKFuH/seo-werkbank/labels/help%20wanted) oder der [Roadmap](docs/ROADMAP.md).
3. Ideen und Fragen gehören in die [Diskussionen](https://github.com/DKFuH/seo-werkbank/discussions),
   Fehler in die [Issues](https://github.com/DKFuH/seo-werkbank/issues/new/choose).
4. Sicherheitslücken bitte nicht öffentlich melden; der sichere Meldeweg steht in [SECURITY.md](SECURITY.md).

Für alle Mitwirkenden gilt der [Verhaltenskodex](CODE_OF_CONDUCT.md).

Die wichtigsten lokalen Prüfungen:

```powershell
cd backend
.venv\Scripts\python -m pytest -q
.venv\Scripts\python -m ruff check app tests
cd ..\frontend
npm run typecheck
npm test
npm run build
```

## Lizenz

MIT, siehe [LICENSE](LICENSE). Der Copyright-Vermerk der OpenSEOSuite-Mitwirkenden bleibt erhalten.
