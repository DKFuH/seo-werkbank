# Changelog

All notable changes are recorded here. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project
uses [Semantic Versioning](https://semver.org/).

## [Unreleased]

- MCP: gespeicherte CRO-Seitenchecks und Befunde lesen; neue Checks können mit einem aktionsberechtigten Projekttoken zur Freigabe angefragt werden.

- Navigation: CRO-Seitencheck, Landingpage-Textsignale und manuelle CRO-Beobachtungen unter „Conversion & Trust“ zusammengeführt; Content-Nachweise und Asset-Briefings bleiben unter „Content-Qualität“.

Datenbankmigration `0024`; vor dem Update sichern.

- CRO-Seitencheck unter „Conversion & Trust“: misst ausgewählte Seiten im Browser auf Handy und Desktop (Handlungsaufrufe, Formulare, Telefonnummer, Vertrauenshinweise) mit Screenshots des ersten Bildschirms. Seitenauswahl nach Besuchen aus Matomo, GA4 oder Search Console, sonst nach internen Links. Benötigt Playwright und Chromium.
- Prioritäten-Center: Vorschläge aus dem letzten CRO-Seitencheck.
- Matomo: Einstiege von URL-Varianten (Parameter, Schrägstrich am Ende) werden addiert statt überschrieben. Einstiegszahlen auf der Matomo-Seite und im URL-Portfolio können dadurch steigen.
- KI: optionale Textbewertung einer geprüften Seite, nur auf Klick und ohne Screenshots.
- Website-Audit: CSS- und JavaScript-Ressourcen, HTTP-Verlinkungen, mehrfache Sitemap-URLs und weitere Indexierungs- und Linkhinweise; Crawlvergleich zeigt Änderungen an Canonical, Weiterleitung und Indexierbarkeit. Neue Regeln sind SEO-Erfahrungswerte.

- Website-Audit: zusätzliche Prüfungen für Canonicals, Zertifikatsablauf, Textkompression, Platzhalter, Ankertexte, Absatzduplikate und hreflang; neue Befunde beeinflussen den Gesamtscore.
- Neues Regelhandbuch mit Prüfmethode, Einordnung und Grenzen; ältere Crawls benötigen für die neuen Prüfungen einen erneuten Crawl.

## [0.6.2] - 2026-12-31

- MCP: Prioritäten, Maßnahmen, URL-Portfolio und weitere gespeicherte Projektauswertungen lesend abrufen; Maßnahmen können nach Freigabe angelegt, im Status geändert oder gelöscht werden.
- Optionaler, standardmäßig deaktivierter Remote-MCP-Transport mit externem OAuth und projektbezogenen Grants. Ein realer OAuth-/PKCE-Test hinter Nginx und ein produktives Sicherheitsreview stehen noch aus; die Remote-Werkzeuge decken bisher nur einen Teil des lokalen Katalogs ab.
- Prioritäten-Center: nachvollziehbare Ranking-Chancen mit Evidenz und optionaler KI-Erklärung.
- Research: Interne Datensätze werden aus der Liste redaktioneller Research-Einträge ausgefiltert und verursachen dort keine leere Seite mehr.

## [0.6.0] - 2026-12-30

Datenbankmigration `0023`; vor dem Update sichern.

- Oberfläche: kurze Navigation mit Bereichen und Seitensuche (Strg+K), filterbare Listen, geführter Start in fünf Schritten.
- Security: jsdom 29 (parse5, nur Testumgebung); dokumentierte Ausnahme für eine nicht erreichbare Pillow-Meldung.
- Kannibalisierung: Search Console, Content Intelligence und Bing nutzen dieselbe Regel (je URL mindestens 15 % und 20 Impressionen). Klicks und Position je URL sichtbar; Fälle mit einer URL in den Top 3 sind als „Beobachten“ markiert.
- Search Intent Intelligence: mandantengetrennte Keyword-/GSC-/Bing-Klassifizierung mit kostenlosen DE/EN-Regeln, optionalem DataForSEO Search Intent API, 90-Tage-Cache, manuellem Override und Intent-Filtern im Ranktracker. Migration 0023. Kein automatischer kostenpflichtiger Abruf.

## [0.5.0] - 2026-12-22 - SEO-Werkbank

Erste eigenständige Version der SEO-Werkbank seit dem Fork von OpenSEOSuite 0.1.0. Sie fasst rund 190 Commits zusammen: Prioritäten-Center, URL-Portfolio, Business-Gewichtung und Content-Aufgaben mit automatischer Wirkungsmessung, Google/Bing-Parität, MCP-Server mit bestätigungspflichtigen Aktionen, Docker-Wartung mit geprüftem Backup sowie überarbeitete KI-Funktionen. Datenbankmigrationen laufen bis `0022`; Updates sichern vorher per Wartungsfunktion.


- Optional Linux Docker overlay for JavaScript rendering with Playwright and sandboxed Chromium.

### Added (Business-Gewichtung und Content-Aufgaben)
- Content-Refresh und Content-Gap berücksichtigen eine Geschäftsgewichtung der Seiten und Themen.
- Aus einem Refresh-Befund entsteht eine Content-Aufgabe mit automatischer Messung nach 14, 28 und 56 Tagen.
- Optionaler KI-Entwurf für Content-Aufgaben; er durchläuft unverändert die menschliche Freigabe.

### Added (Prioritäten-Center)
- Eigenständiger, regelbasierter Arbeitsbereich bündelt Monitoring, Audit, Rank-, GSC- und URL-Portfolio-Signale zu einer nachvollziehbaren nächsten Handlung.
- Voraussetzungen bleiben getrennt von SEO-Problemen; Vorschläge können 7/30 Tage erinnert, begründet ausgeblendet oder wiederhergestellt werden.
- Erst eine ausdrückliche Bestätigung erzeugt idempotent eine priorisierte SEO-Maßnahme mit Fälligkeit und Herkunft (Migration `0022`).

### Added (URL-Portfolio)
- Persistierte URL-Portfolio-Läufe (Migration `0021`) verbinden Crawl-, GSC-, optionale Matomo-/GA4- und Backlinkdaten je URL.
- Transparente Website-, Verzeichnis- und Seitentyp-Mediane, Content-/Performance-Score beziehungsweise GSC-Fallback ohne erfundene Analytics-Werte.
- Priorisierte Prüf-To-dos, CSV-/Excel-Export und idempotente Übergabe an SEO-Maßnahmen; keine automatische Löschung, Weiterleitung, Noindex-Änderung oder Veröffentlichung.
- Der Crawler speichert sichtbare und strukturierte Datums-Kandidaten samt Quelle für künftige Aktualitätsbewertungen.

### Added (Google/Bing-Parität, #77)
- Normalisierte Bing-Historie (`search_provider_rows`, Migration `0019`): Import aus Snapshots ist idempotent, der neuere Snapshot gewinnt, Konflikte werden gezählt, fehlende Werte bleiben leer. Wochenwerte bleiben Wochen.
- Monitor-Art `bing` für den geplanten Abruf; Drosselung und erschöpftes Kontingent werden als eigener Fehler erkannt und gemeldet.
- Ansicht „Gesamt“ (Summe über gemeinsam abgedeckte Tage, keine Position), Abdeckung je Anbieter und eine Funktionsmatrix in Code, API, MCP und Doku.
- MCP: `provider=google|bing|both` für gespeicherte Search-Performance, neues Werkzeug `get_search_capabilities`. Ranktracking akzeptiert `engine=bing`.

### Changed (SEO-Assistent, #68)
- Quellen-IDs `[S#]` im Projektkontext; Antworten werden auf Zahlen ohne Beleg und unbekannte Quellen geprüft und im UI gewarnt.
- Nicht vertrauenswürdige Daten stehen in einer Nonce-geschützten Umrahmung; die Nutzernotiz gehört dazu.
- Strukturierte Kürzung auf das Kontextfenster statt Schnitt mitten im JSON; Ollama erhält `num_ctx` (`SEO_AI_CONTEXT_TOKENS`).

### Changed (KI-Streaming, #70)
- Bei Abbruch, Zeitlimit, Anbieterfehler, Strom ohne Abschluss oder Serverneustart bleibt die bisherige Teilantwort als unvollständig markiert erhalten (`stop_reason`).
- Lehnt ein Anbieter Streaming vor dem ersten Token ab, folgt einmalig dieselbe Anfrage ohne Streaming (`streaming_fallback`).
- KI-Aufträge und der Gesprächsverlauf des Assistenten überstehen ein Neuladen des Tabs; `GET /jobs/{id}` wird nicht zwischengespeichert.

### Changed (KI-Modellprofile, #72)
- KI-Aufträge mit einem Modell, das der Anbieterkatalog nicht führt, werden vor dem Start abgelehnt; kein Ersatzmodell, kein Ersatzanbieter.
- Eigenes Parallelitätslimit für alle KI-Aufrufe (`SEO_MAX_CONCURRENT_AI_JOBS`, Standard 1); `/ai/run` antwortet bei Überlast mit 429.
- Ergebnisse externer APIs tragen einen Abrechnungshinweis; die Einstellungen zeigen je Profil Anbieter und Modell.

### Changed (KI-Antwortbudget, #71)
- Technische KI-Aufgaben nutzen standardmäßig Temperatur 0,15 und 500 Ausgabetoken; leere Werte übernehmen weiter die allgemeinen Einstellungen.
- `scripts/ai_profile_eval.py` vergleicht Budgets und Modellprofile reproduzierbar an echten Befunden (Dauer, Abschneiden, Länge, Zahlen ohne Beleg).

### Added (Bing Webmaster intelligence)
- Site-scoped, allowlisted Bing read operations for traffic, pages, query/URL mappings, URL information, sitemaps,
  backlinks, crawl settings and submission quota, always labelled separately from Google data.
- On-demand, immutable Bing evidence snapshots with migration `0015`, tenant-scoped history, read-only MCP tools and UI.
- Bounded Bing content analysis using real page-query observations and the latest crawl. Temporal signals require complete
  weekly coverage per URL/query series; missing observations are never treated as confirmed zero values.

### Added (Intelligence PRs #54–#57)
- Content Decay, zeitliche Keyword-URL-Überschneidung, GSC-Query-Trend-Radar.
- Index Intelligence mit expliziten Google-URL-Inspection-Batches und Sitemap-Historie.
- Redaktionelle QA-Prüfhinweise, unveränderliche HTML/PDF-Berichte und geplante Report-Monitore.
- Dokumentierte Backlink-Live/Verlust-Übergänge und manuelle Recovery-Maßnahmen.
- Optionale echte GA4/Clarity-Daten und DataForSEO-Orts-/Maps-Rankings gegen ausdrückliche Kostenbestätigung.


### Added (Content-Gap-Analyse)
- GSC-Query-URL-Paare mit indexierbaren Crawl-Seiten abgleichen und Suchanfragen nach lexikalischen Themenvarianten gruppieren.
- Heuristische Handlungskategorien und Hinweise zu mehreren rankenden Landingpages, stets mit gemessenen GSC-Werten und Offenlegung der Grenzen.
- Eigene Content-Gap-Seite samt Filter, kopierbaren Briefings und manuellem SEO-Maßnahmen-Workflow; keine automatische Veröffentlichung.


### Added (Bing and Brave evidence)
- Every Bing/Brave mapping now carries its guideline section, a verbatim quote or an explicit `topic` level, and the date of the
  source (`docs/SEARCH_ENGINE_RULES.md`). The detail view of a finding shows them. Bing mappings grew from 14 to 43 rules, Brave from 3 to 4.
- Five new rules: `robots_googlebot_blocked` (Brave), `robots_bingbot_blocked`, `robots_bingbot_group_incomplete`,
  `sitemap_lastmod_missing` and `bing_legacy_ai_directives` (noarchive/nocache, Bing AI Preferences with deadlines). 122 rules in total.
- IndexNow can also report URLs removed since the previous crawl (404/410); the UI notes Bing's advice to avoid batch submissions.
- Not claimed: Bing/Brave statements that only appear in agency blogs or are unconfirmed (Brave 10 s / 2 MB / no JavaScript, redirect chains for Bing).

### Fixed (SEO Operations quality)
- Failed log-import job creation now deletes the temporary file and records failed state.
- Redirect rules are database-unique per site/source (migration `0013`, duplicate preflight), and API collisions return 409.
- Added redirect API regression tests, Apache .htaccess guidance and single RewriteEngine directive.
- Log parser allows up to two additional trailing quoted fields and skips overlong lines with bounded memory.
- Schema proposal details expose a separately HTML-escaped block; raw JSON remains raw JSON.
- **Upgrade note, migration `0013`:** it aborts, and with it the application start, if `redirect_rules` already contains
  duplicate `(site_id, source_url)` pairs. Nothing is deleted automatically. Find them with
  `SELECT site_id, source_url, COUNT(*) FROM redirect_rules GROUP BY site_id, source_url HAVING COUNT(*) > 1;`,
  keep one rule per source, delete the rest and start the application again (see `docs/REDIRECTS.md`).


### Added (SEO Operations: PR #41–#43)
- **Redirect-Management:** Crawl-basierte Vorschläge, manuelle Regeln, Schleifen-/Kettensimulation, Freigabe und sichere Apache-, Nginx- sowie CSV-Exportentwürfe; keine automatische Serveränderung. Migration `0010`.
- **Logfile-/404-Monitor:** Apache/Nginx Common/Combined und gzip als begrenzte Importjobs, datensparsame Aggregate statt IPs/Rohlogs, UA-basierte Bot-Indizien, 404-Referrer-Hosts und Übergabe an Redirect-Entwürfe. Migration `0011`.
- **Schema-Management:** JSON-LD-Vorbefüllung aus Crawl-Belegen, Diff, URL-Glob-Vorlagen, getrennte Freigabe mit `application/ld+json` und JSON-LD-Validierung. Keine CMS-Veröffentlichung. Migration `0012`.


### Added (keyword portfolio)
- **Ranktracker → Portfolio (GSC)**: tracked target keywords with label, target URL, measurement (national/local/brand)
  and priority; impression-weighted Search Console position with movement against the previous period of equal length,
  buckets 1–3 / 4–10 / 11–20 / 21–50 / 51+, improved/worsened counts, real demand (impressions, clicks, CTR), position
  trend (daily up to 28 days, weekly beyond), ranking URL vs. target URL, small-sample flag (< 10 impressions).
- **Alle GSC-Keywords**: every query with tracking status, top-3 discoveries (untracked, position ≤ 3, ≥ 10 impressions)
  and opportunities (untracked, position 4–20, ≥ 10 impressions), filters, sorting, paging and "Ins Monitoring" with
  the existing history.
- Keyword detail page with position trend and a change journal shown as markers in the chart.
- Device filter: the Search Console sync also fetches query × device (`query_device`). Migration `0009`.
- The previous provider/manual rank tracker continues as tab "Anbieter-Messungen".

### Added (CSV import)
- **Column mapping for every CSV import** (Search Console, backlinks, local listings, keywords): after choosing a file, a
  dialog shows each target field with the suggested column and sample values; any field can be reassigned or left out,
  required fields are enforced, and the number format (German/English) can be set. `POST /imports/preview?kind=…`;
  the import endpoints accept `mapping` (JSON {field: column index}) and `number_format` form fields.
- Shared CSV reader: UTF-8, UTF-16 and Windows-1252 files, `,` `;` and tab, header found after preamble lines.
### Changed (crawl numbering)
- Crawls are numbered per project: "Crawl 1" to "Crawl n" for each website (competitor crawls separately), instead of
  the global database id. The number is gap-free after a deletion; the internal id stays in URLs and as a tooltip.
  Exports and the PDF report use the run number in file name and header.
### Added (Website Health)
- **Website Health** (`/health`): uptime monitor with check history (90 days), incidents (start, duration, cause) and
  statistics per URL. Each check is classified: high response time, timeout, SSL, DNS, connection, redirect error,
  404/410, server error, client error, Content-Encoding error, incomplete response, oversized content. Downtime opens an
  incident at once; slowness after a configurable number of consecutive slow checks (default 2, threshold 2,000 ms).
  Alerts on open and on resolve. Status strip per time bucket, response-time candles (first/last/min/max per bucket)
  with the alert threshold, incident table with search, filter, sort and paging, overview of the checked error classes.
- Uptime monitors now check every 15 minutes by default (was 1 hour); alert texts are German.
- `GET /sites/{id}/website-health?period=24h|7d|30d&url=…`; migration `0008`.

### Added (GEO)
- robots.txt AI signals: detection of the Cloudflare-managed section that blocks AI crawlers (`geo_cloudflare_ai_block`)
  and of `Content-Signal` lines with `search=no` or `ai-input=no` (`geo_content_signal_restrictive`; `ai-train=no` is
  not flagged). Crawler-specific meta tags / X-Robots-Tag and `noai`/`noimageai` (`geo_ai_meta_restricted`).
- llms.txt checked for the llmstxt.org structure (H1, `>` summary, `##` sections, link list; `geo_llms_incomplete`) and
  `/llms-full.txt`. New **llms.txt draft** from the last crawl (`GET /sites/{id}/geo/llms-txt-draft`, card on the GEO page).
- GEO check group **Integrität** and five crawl audit rules: `geo_snippet_limited` (nosnippet, max-snippet below 50,
  data-nosnippet on half the text), `geo_hidden_instructions` (LLM instructions in comments, attributes or hidden
  text, invisible control characters), `geo_schema_not_visible` (headline, product name, price or FAQ question only in
  JSON-LD), `geo_date_inconsistent` (future dates, dateModified before datePublished, visible date over 30 days off),
  `geo_brand_inconsistent` (start page: brand name missing from title/Open Graph or differing from og:site_name).
- **CDN bot access** (`POST /sites/{id}/geo/bot-access`): requests a page of the own site with a browser and with
  eleven AI crawler user agents and reports blocks, challenge pages and diverging responses. On demand only.
- AI crawler list: Applebot (now a search crawler that must not be blocked), DuckAssistBot, Amazonbot.

### Fixed (GEO)
- A `Content-Signal` line in robots.txt (added by Cloudflare on many sites) was reported as an unknown directive and
  raised the robots.txt syntax rule.
- GEO integrity checks decode HTML as UTF-8 before parsing; lxml otherwise reads pages without a charset declaration
  as Latin-1.

### Changed
- **Navigation** grouped by the question a user brings: Analyse, Sichtbarkeit, Content, Conversion, Maßnahmen (plus Übersicht and
  System). Groups collapse; the group of the open page is always expanded and highlighted, other open groups are remembered per
  browser. All 36 screens stay reachable.
- **Dashboard** starts with four area cards for the selected site: technical SEO (last crawl), Google search (GSC clicks and
  impressions with change vs. the previous period), AI mentions (manual samples, own-URL citations) and open SEO work items.
  Each card shows only values its API returns and labels their source; without data it links to the setup. The technical charts
  follow below, the site list only appears with more than one site.

### Added
- **Audit rule `template_content`** (medium): pages that share at least half of their 5-word sequences with another indexable
  page, typical for template pages with swapped city or product names. Site-wide blocks that appear on many pages are ignored.
- **Keyword mapping vs. Search Console**: each mapped keyword shows the page Google actually shows for it (most impressions in the
  last 90 days of query+page data) and flags a mismatch with the intended page.

Evidence-first planning and review modules. All of them store manually entered or imported records, scope every route to the
signed-in user's site, and label their results as observations rather than measured rankings or causal effects.
- **Content refresh** (`/content-refresh`): GSC query+URL pairs grouped per page, striking-distance and low-CTR prompts, lexical
  check against the crawled headings ([docs](docs/CONTENT_REFRESH.md)).
- **Opportunity value** (`/opportunity-value`): user-defined lead, close-rate and margin assumptions as scenarios
  ([docs](docs/OPPORTUNITY_VALUE.md)).
- **SEO work items** (`/seo-work`): manual workflow for content, reviews, publications, local tasks and competitor observations, with
  dated GSC baseline/follow-up snapshots for content items ([docs](docs/SEO_WORKFLOW.md)).
- **Internal link context**: `GET /crawls/{id}/link-opportunities/context` shows a real source-text passage and an anchor candidate for
  existing link opportunities.
- **AI visibility observations** (`/ai-visibility`): manual samples of brand mentions and cited URLs ([docs](docs/AI_VISIBILITY.md)).
- **Competitor topic radar** (`/competitor-radar`): word pairs from competitor titles/H1s missing from the own crawl.
- **Local SEO action plan and publication evidence** (`/seo-evidence`) ([docs](docs/LOCAL_EVIDENCE.md)).
- **Content proposals** (`/content-proposals`): draft, diff, separate approval and manual "published" marker
  ([docs](docs/CONTENT_PROPOSALS.md)).
- **Rank tracker** (`/rank-tracking`): explicit targets with provenance-labelled observations ([docs](docs/RANK_TRACKING.md)).
- **SEO research** (`/research`), **quality & CRO** (`/research-quality`), **change timeline, SERP features, indexing and GEO
  citations** (`/research-monitoring`), **conversion & trust** (`/conversion-trust`) ([docs](docs/SEO_RESEARCH.md),
  [quality](docs/RESEARCH_QUALITY.md), [monitoring](docs/RESEARCH_MONITORING.md), [conversion](docs/CONVERSION_TRUST.md)).
- Alembic migrations `0002`–`0006`; they run automatically on start-up.

### Fixed
- Timestamps entered with a UTC offset (AI observations, rank observations, research records) were stored with the offset cut off
  instead of being converted to UTC.
- Rank capture did not recognise the own site when the provider returned `example.de` for a site saved as `www.example.de` (or the
  other way round).
- A GSC follow-up snapshot for a page without recent impressions reused the baseline's old window; the window now ends at the newest
  day of the whole site dataset.
- The change timeline issued one database query per event and rank target (up to 60,000 per request); it now uses one query.

## [0.1.0] - Unreleased

First development release.

### Security
Result of the pre-release security review (details: `docs/SECURITY_REVIEW.md`).
- JavaScript rendering: every browser request is vetted and performed with redirects disabled; WebSockets blocked; frame URLs re-checked;
  Chromium sandbox on by default (`SEO_RENDER_SANDBOX`).
- Local Lighthouse: administrator-only, one run at a time, final URL re-checked, errors no longer echoed.
- `robots.txt` rules and crawl filters use a linear-time matcher instead of regular expressions (a hostile `robots.txt` or pattern could
  freeze the server).
- Request-body size limit enforced before bodies are read; overall deadline and minimum transfer rate per fetch; per-account job cap;
  links-per-page cap; hostile HTML parsed off the event loop.
- Search Console OAuth: `state` is single-use and bound to the signed-in account; the code is exchanged by the app with the user's token.
- Accounts: registration closed after the first account by default; atomic first-admin creation; per-account login lockout; password
  change invalidates older sessions; trusted-proxy aware rate limiting (`SEO_TRUSTED_PROXIES`); secret key file created owner-only.
- Web: Permissions-Policy, COOP/CORP, HSTS over HTTPS, `Cache-Control: no-store` on the API, narrow CSP for the API docs, only `http(s)`
  links are clickable; static-file requests are vetted before touching the filesystem (UNC path leak on Windows).
- SSRF guard: deprecated IPv6 ranges refused; startup failure instead of a silently inactive guard.
- Dependencies: Vite 6, Vitest 4, React Router 7 (8 npm advisories, 2 critical, resolved); GitHub Actions pinned by SHA; Dependabot and a
  scheduled security workflow added; Docker Compose binds to `127.0.0.1`, drops capabilities and sets `no-new-privileges`.

### Fixed
- Crawls could lose up to 40 pages from their totals when the last database batch was still being written as the crawl finished
  (found by CI as an occasional 460-of-500 failure on slower disks).
- `docker compose up -d` failed on a fresh checkout because the optional PostgreSQL service required a password even when it was not
  started. PostgreSQL is now an optional override file, `docker-compose.postgres.yml`, and CI smoke-tests both variants.

### Changed
- The product is named **OpenSEOSuite** (README, UI, licence holder, API title).
- **Crawl include/exclude patterns are no longer regular expressions.** They are plain text with `*` wildcards and optional `^` / `$`
  anchors (for example `/blog/*`, `?sort=`, `.pdf$`).
- `SEO_ALLOW_REGISTRATION` now defaults to `false` (the first account can always be created).
- Docker Compose publishes the port on `127.0.0.1` by default (`SEO_BIND=0.0.0.0` to expose it).
- `/api/auth/password` returns a fresh token; older tokens stop working.
- `/api/gsc/callback` now redirects into the app; the exchange happens at `POST /api/gsc/exchange`.

### Added (documentation)
- README banner, badges, 23 screenshots from a real instance (`scripts/capture_screenshots.py`), comparison table and security section.

### Added
- **Crawler**: asyncio crawler with RFC 9309 robots.txt handling, sitemap discovery (index, gzip, text), depth/URL limits, per-host
  throttling with crawl-delay, retries honouring Retry-After, include/exclude patterns, optional subdomains, external-link and image
  checks, optional Playwright rendering, cancellation.
- **Audit**: 95 rules across availability, redirects, links, indexability, content, URL, security, images, mobile, HTML, social,
  structured data, international and sitemap categories; page and site scores; crawl comparison.
- **Site analysis**: internal PageRank, click depth, orphan detection, exact and near-duplicate content (SimHash), canonical and
  hreflang cross-checks, sitemap consistency.
- **Modules**: internal linking (with link graph and link opportunities), sitemap manager and generator, schema validator and
  generator, PageSpeed Insights + local Lighthouse, international SEO, local SEO, keyword research (suggestions, intent, clustering,
  page mapping, cannibalisation, Keyword Planner import), SERP analysis (SearXNG, Google CSE, Brave, manual), content optimizer,
  competitor comparison, backlink import and verification, Search Console (OAuth and CSV), monitoring with alerts, optional AI layer
  (Ollama or OpenAI-compatible).
- **Reports**: PDF audit report, PDF competitor report, XLSX workbooks, CSV, JSON, generated XML sitemap.
- **Platform**: FastAPI REST API with OpenAPI docs, SQLite/PostgreSQL via SQLAlchemy and Alembic migrations, in-process job runner and
  scheduler, React/TypeScript dashboard with light and dark themes.
- **Security**: connection-level SSRF guard, Argon2id passwords, JWT auth, per-user data isolation, rate limiting, security headers,
  upload restrictions, formula-injection-safe exports.
- **Tooling**: 221 backend tests including an end-to-end audit of a deliberately flawed test website, frontend tests, CI workflow,
  Dockerfile and Compose file.
