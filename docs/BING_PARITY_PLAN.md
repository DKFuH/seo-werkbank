# Bing Webmaster parity

Goal: Bing and Google as separate, equally supported search data providers, without pretending their APIs have identical capabilities.

Sources: https://learn.microsoft.com/en-us/bingwebmaster/ and https://learn.microsoft.com/en-us/dotnet/api/microsoft.bing.webmaster.api.interfaces?view=bing-webmaster-dotnet . Legacy SDK signatures are not proof of current REST support. Live availability must be verified with authorized credentials.

## Implemented increments
- Site-scoped, allowlisted read-only endpoints for traffic, pages, query/page mappings, URL info, sitemaps, backlinks, crawl
  settings and submission quota.
- Explicit provider and retrieval timestamp; no invented or merged Google/Bing metrics.
- Immutable provider snapshots (migration `0015`), tenant-scoped history, UI and read-only MCP access.
- Bounded content analysis from real page-query observations. Incomplete weekly series cannot produce temporal signals.
- On explicit Bing analysis, URL-overlap results include locally stored or built-in search intent and page-type review
  for exact observed URLs. Bing weekly evidence remains separate from Google; the hint does not establish harmful overlap.
- Mock transport, signature, normalization, migration, API tenant-boundary, persistence, MCP and frontend regression tests.
- Provider error bodies are not exposed because they can echo credential-bearing URLs.
- The shared Search Performance view compares stored Google observations with the latest saved Bing
  traffic snapshot over user-selected dates. It preserves provider date marks and displays absent
  observations separately. Identical Bing rows are deduplicated and conflicted dates are flagged.
  Microsoft's documented Bing traffic scope includes multiple search verticals, while this Google
  series contains locally available Search Console query/page data. The separate combined view
  is explicitly labelled as a sum, not unique visitors or market share.
- Queries and URLs can be filtered and compared side by side, with provider-specific coverage,
  position and CSV exports. Bing uses explicitly saved, bounded top-result snapshots
  ([GetQueryStats](https://learn.microsoft.com/en-us/dotnet/api/microsoft.bing.webmaster.api.interfaces.iwebmasterapi.getquerystats?view=bing-webmaster-dotnet),
  [GetPageStats](https://learn.microsoft.com/en-us/dotnet/api/microsoft.bing.webmaster.api.interfaces.iwebmasterapi.getpagestats?view=bing-webmaster-dotnet)).
  Missing rows in a provider’s selection do not establish absence from that search engine.

- Normalized Bing history in `search_provider_rows` (migration `0019`), keyed by site, provider, dimension, granularity,
  key hash and period start. Imports from snapshots are idempotent; a row from a newer snapshot is never overwritten by an
  older one; conflicting values inside one snapshot are skipped and counted; missing values stay NULL. Traffic is stored per
  day, query and page statistics as weeks, never split into days. `POST /bing/history/rebuild` rebuilds without API calls.
- Scheduled import through the `bing` monitor kind. HTTP 429 and throttling/quota error codes raise `BingQuotaError`; the
  monitor keeps `last_attempt_at`, `last_success_at` and `last_error`.
- Combined view: clicks and impressions summed only over days both providers cover with complete values, CTR from the
  sums, no position. Incompatible or empty periods return a reason instead of numbers.
- For Google query/page data, the API source takes precedence over CSV on each day where both exist;
  CSV-only days remain visible. This applies to the time series, dimensions and combined total.
  The selected source can still contain only a partial sample; no missing data is imputed.

## Capability matrix for #77

Generated from `backend/app/services/search_capabilities.py` (also served as `GET /api/search-capabilities` and the MCP tool
`get_search_capabilities`). A test keeps this table and the code in sync. `unverified_live` means implemented and tested
against mocked or recorded responses, but not confirmed with authorized live provider data.

<!-- capabilities:start -->
| Funktion | Google Search Console | Bing Webmaster |
|---|---|---|
| Performance (Klicks, Impressionen) | `implemented`: Tägliche Search-Analytics-Daten, API-Sync und CSV-Import. | `unverified_live`: Tageswerte aus GetRankAndTrafficStats, als normalisierte Historie gespeichert. |
| Geplanter historischer Import | `implemented`: Monitor „gsc“ synchronisiert regelmäßig. | `unverified_live`: Monitor „bing“ speichert Snapshots und importiert sie idempotent. |
| Geräte und Länder | `implemented`: Datasets device und country. | `unsupported`: Nicht Teil der dokumentierten Bing-Webmaster-JSON-Operationen. |
| Query-/URL-Zuordnung | `implemented`: Dataset query_page. | `unverified_live`: Begrenzte Query-zu-Seite- und Seite-zu-Query-Abfragen. |
| Chancen und Top 3 | `implemented`: Keyword-Portfolio aus gespeicherten GSC-Daten. | `missing`: Bing-Historie ist noch nicht an das Keyword-Portfolio angebunden. |
| Ranktracking (Beobachtungen) | `implemented`: Manuelle und importierte Beobachtungen. | `implemented`: Manuelle und importierte Beobachtungen mit engine=bing. |
| Content-Gap | `implemented`: Aus gespeicherten GSC-Daten. | `missing`: Hängt noch fest an gsc_rows. |
| Content-Decay | `implemented`: Content Intelligence über GSC-Zeiträume. | `unverified_live`: Nur begrenzte Stichprobe in der Bing-Inhaltsanalyse. |
| Kannibalisierung | `implemented`: Content Intelligence über Query-/URL-Paare. | `unverified_live`: Nur begrenzte Stichprobe in der Bing-Inhaltsanalyse. |
| Themenradar | `missing`: Themenradar nutzt Crawl-Daten, keine Anbieterdaten. | `missing`: Themenradar nutzt Crawl-Daten, keine Anbieterdaten. |
| Indexstatus | `implemented`: URL-Inspection-Batches mit Verlauf. | `unverified_live`: GetUrlInfo als Einzelabfrage, ohne gespeicherten Verlauf. |
| Sitemaps | `implemented`: Sitemap-Verlauf in Index Intelligence. | `unverified_live`: Feed-Liste als Einzelabfrage. |
| Crawl-Statistik | `unsupported`: Die Search Console API bietet keine Crawl-Statistik. | `unverified_live`: GetCrawlStats im Überblick. |
| Backlinks | `unsupported`: Die Search Console API bietet den Links-Bericht nicht an. | `unverified_live`: Linkanzahl und verlinkende URLs, Vollständigkeit unbestätigt. |
| Monitoring und Alerts | `implemented`: Positionsänderungen gespeicherter Keywords. | `implemented`: Sync-Fehler und Kontingentgrenzen als Alert; keine Positionsalerts. |
| Gemeinsame Ansicht (Summe) | `implemented`: Klicks und Impressionen über gemeinsam abgedeckte Tage, keine Position. | `implemented`: Klicks und Impressionen über gemeinsam abgedeckte Tage, keine Position. |
<!-- capabilities:end -->

### Implementation order

1. Define provider-scoped facts with explicit bucket boundaries, source and coverage. Import Bing by a
   stable provider/site/dataset/bucket/dimension key and keep immutable snapshots as evidence.
2. Verify supported operations with authorized accounts, including quota, freshness and partial
   results. Record this separately from mock-verified behavior.
3. Offer Google, Bing and Compare views over the same site and selected time window. Enable a combined
   view only for compatible click and impression totals over common complete buckets. Derive combined CTR
   from the compatible sums, leave missing values unknown, and keep positions provider-specific.
4. Reuse those facts for intelligence, reporting, alerts and the expanded MCP catalog in #73. Update
   each consumer with tests for mismatched windows, zero versus missing data, quota and permissions.

## Remaining acceptance gates
1. Verify each JSON/HTTP operation, quota and response schema against authorized live responses; record unavailable capabilities separately.
2. Done for Bing (`search_provider_rows`, monitor `bing`); still open: provider filters in content intelligence, content gap, reporting and alerts.
3. Extend historical analysis beyond bounded on-demand samples while preserving per-series coverage evidence.
4. Verify keyword research and backlink coverage live; distinguish absence in a limited export from confirmed lost link.
5. Index inspection, crawl issues and sitemap inventory with Bing-specific semantics.
6. Explicit confirmation for management mutations; retain IndexNow, redact credentials and enforce tenant boundaries.
7. Add normalized provider data to reports with source labels, coverage and timestamps.
8. Add authorized live integration tests where credentials and provider stability permit them.

This remains an incremental parity implementation, not complete feature parity. Automated CI is required for merge; no
authorized live API verification is claimed.
