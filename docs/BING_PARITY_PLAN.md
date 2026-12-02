# Bing Webmaster parity

Goal: Bing and Google as separate, equally supported search data providers, without pretending their APIs have identical capabilities.

Sources: https://learn.microsoft.com/en-us/bingwebmaster/ and https://learn.microsoft.com/en-us/dotnet/api/microsoft.bing.webmaster.api.interfaces?view=bing-webmaster-dotnet . Legacy SDK signatures are not proof of current REST support. Live availability must be verified with authorized credentials.

## Implemented increments
- Site-scoped, allowlisted read-only endpoints for traffic, pages, query/page mappings, URL info, sitemaps, backlinks, crawl
  settings and submission quota.
- Explicit provider and retrieval timestamp; no invented or merged Google/Bing metrics.
- Immutable provider snapshots (migration `0015`), tenant-scoped history, UI and read-only MCP access.
- Bounded content analysis from real page-query observations. Incomplete weekly series cannot produce temporal signals.
- Mock transport, signature, normalization, migration, API tenant-boundary, persistence, MCP and frontend regression tests.
- Provider error bodies are not exposed because they can echo credential-bearing URLs.
- The shared Search Performance view compares stored Google observations with the latest saved Bing
  traffic snapshot over user-selected dates. It preserves provider date marks and displays absent
  observations separately. Identical Bing rows are deduplicated and conflicted dates are flagged.
  Microsoft's documented Bing traffic scope includes multiple search verticals, while this Google
  series contains locally available Search Console query/page data. The view therefore has no combined total.
- Queries and URLs can be filtered and compared side by side, with provider-specific coverage,
  position and CSV exports. Bing uses explicitly saved, bounded top-result snapshots
  ([GetQueryStats](https://learn.microsoft.com/en-us/dotnet/api/microsoft.bing.webmaster.api.interfaces.iwebmasterapi.getquerystats?view=bing-webmaster-dotnet),
  [GetPageStats](https://learn.microsoft.com/en-us/dotnet/api/microsoft.bing.webmaster.api.interfaces.iwebmasterapi.getpagestats?view=bing-webmaster-dotnet)).
  Missing rows in a provider’s selection do not establish absence from that search engine.

## Capability matrix for #77

This is the implementation baseline on `main` at `69efee6`. “Implemented” means a repository path exists.
“Missing” means no corresponding integration was identified in this baseline. “Not exposed” refers to the
current adapter contract. Live access, response shape and account-level coverage remain unverified
in this audit for both providers.

| Capability | Google Search Console | Bing Webmaster | Gap for a shared workspace |
|---|---|---|---|
| Performance and historical coverage | Implemented daily Search Analytics datasets, saved rows, insights and CSV import in [GSC integration](../backend/app/integrations/gsc.py). | Implemented site traffic, query and page reads with provider-scoped snapshots in [Bing API](../backend/app/api/bing.py). Missing normalized scheduled history. | Expose timestamps, complete windows and coverage separately. Preserve Bing week buckets. |
| Device and country | Implemented device, country and query/device datasets. GSC portfolio exposes device filters. | Not exposed by the current [Bing reader](../backend/app/integrations/bing.py). | Disable unavailable filters per provider and leave support pending live verification. |
| Query and URL drill-down | Implemented query/page facts and paginated keyword queries in [GSC portfolio](../backend/app/api/rank_gsc.py). | Implemented bounded query-to-page and page-to-query reads. | Compare shared and exclusive rows without interpreting a missing row as zero or confirmed absence. |
| Opportunities, top 3 and ranks | Implemented GSC keyword portfolio and separate [tracked observations](../backend/app/api/rank_tracking.py). | Implemented impression-weighted positions in the adapter. Missing Bing-backed portfolio and tracked observations. | Keep average search position and discrete SERP rank separate, and never average positions across providers. |
| Content gaps, decay and cannibalization indicators | Implemented from stored data in [Content Gap](../backend/app/api/content_gap.py) and [Content Intelligence](../backend/app/api/content_intelligence.py). | Implemented bounded page-query gap and temporal analysis in [Bing content analysis](../backend/app/services/bing_content.py). | Reuse existing calculations. Surface the different sample and time coverage in shared views. |
| Topic radar | The existing competitor topic radar uses crawl evidence. | Missing Bing performance integration. | Identify crawl-derived topics separately from provider-derived opportunities. |
| Index status, sitemaps and crawl stats | Implemented URL Inspection batches and sitemap history in [Index Intelligence](../backend/app/api/index_intelligence.py). Crawl-stats feed not exposed by the local GSC adapter. | Implemented URL info, feed inventory and crawl-stats reads. Missing equivalent stored inspection and sitemap history workflows. | Show provider-specific fields and retain source and observation date. |
| Backlinks | No GSC Links report adapter in this baseline. Existing backlink inventory is a separate capability. | Implemented link-count and URL-links reads. Completeness unverified. | Describe bounded evidence and keep imported backlinks distinct from provider rows. |
| Reporting, monitoring and MCP | Implemented GSC insights in [MCP](../backend/app/mcp_server.py). Existing reporting and alerts are feature-specific. | Implemented saved-snapshot reads in MCP. Missing unified provider-aware reports, alerts and scheduled performance import. | Carry provider and coverage into both reports and tool responses. |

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
2. Introduce provider-specific normalized query/page/day facts and idempotent scheduled import; never combine positions across engines.
3. Extend historical analysis beyond bounded on-demand samples while preserving per-series coverage evidence.
4. Verify keyword research and backlink coverage live; distinguish absence in a limited export from confirmed lost link.
5. Index inspection, crawl issues and sitemap inventory with Bing-specific semantics.
6. Explicit confirmation for management mutations; retain IndexNow, redact credentials and enforce tenant boundaries.
7. Add normalized provider data to reports with source labels, coverage and timestamps.
8. Add authorized live integration tests where credentials and provider stability permit them.

This remains an incremental parity implementation, not complete feature parity. Automated CI is required for merge; no
authorized live API verification is claimed.
