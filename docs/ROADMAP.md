# Roadmap

Ordered by expected value to users. Items move to `CHANGELOG.md` when shipped. See `../PROJECT_STATUS.md` for what is verified today.

## Delivered (0.5.0, 22 December 2026)

Verified in the maintainer's production system (single installation, stable operation; not a multi-account or CI verification):

- Search Console OAuth, property sync and URL Inspection against a real authorised property.
- PageSpeed Insights (including bounded batch and site summary) against the real API.
- Matomo integration with real data.
- Bing Webmaster Tools (traffic, pages, query/URL mappings, snapshots and history).
- MCP server with project tokens and confirmation-gated actions.

Shipped in the same release: Prioritäten-Center, URL-Portfolio, business weighting and content tasks with 14/28/56-day measurement, Google/Bing parity, Docker maintenance with verified backup before updates. Details: `../CHANGELOG.md`.

## Delivered (0.6.0, 30 December 2026)

Search intent classification (built-in rules, optional DataForSEO; not verified live), new navigation with page search, list filters and guided start, one cannibalisation rule across views. Details: `../CHANGELOG.md`.

## Next (0.7)

- Cannibalisation: compare the search intent of the competing pages and suggest actions; feed search intent into the URL portfolio.

- Verify the **implemented** SMTP/HTTPS-webhook notifications with real destinations; consider delivery retries and an optional persistent outbox.
- Verify IndexNow submissions against a live Bing-verified site (Bing Webmaster Tools itself is verified).
- Verify **implemented** SERP providers (SearXNG, Programmable Search, Brave), rank capture and SERP-overlap clustering with a configured provider; make provider-specific result limits visible.
- Verify encrypted integration secret storage with key backup, migration from legacy plaintext and recovery; define a key rotation policy.
- Verify GA4/Clarity data and the optional AI providers (Ollama, OpenAI-compatible) against live accounts and models.
- Expand Chromium/Playwright CI coverage and add a dedicated local Lighthouse integration test.
- Docker Desktop (Windows/macOS) and PostgreSQL beyond the smoke test: run the full suite and a real crawl.
- Manual click-through of the remaining screens (Redirects, Logs/404, Schema, Prioritäten-Center, URL-Portfolio) and screenshots for the newest modules.

## Later

- Advanced log-analysis adapters: arbitrary Nginx `log_format`, JSON access logs, independently verified crawler signatures and configurable retention. Current support is Common/Combined + up to two trailing quoted fields; 64 KiB/line.
- Image audit by downloading headers of all images (dimensions, format, compression potential).
- Quotes for the Bing mappings that are still `topic` only (or removal from the Bing profile); re-check quotes whenever Bing or Brave change their guidelines.
- Soft-404 detection, pagination-sequence checks, `srcset`/CSS-background link extraction, AMP checks.
- Rendering-based mobile checks (tap targets, font sizes) through Playwright.
- Language-aware readability (formulas for German, Spanish, French ...) and multilingual stop words.
- Embedding-based topic clustering through the optional local AI provider.
- Teams/workspaces with shared sites and roles; API tokens for automation; audit log.
- Queue backend option (Redis/RQ or Dramatiq) and multi-process crawling for very large sites.
- White-label PDF reports (logo, colours), scheduled report delivery.
- Plugin interface for custom audit rules.

## Delivered (24 November 2026)

- **Tracking & Consent Audit:** Deterministischer HTML- und Browser-Audit (GA4, GTM, Matomo, Clarity, CMPs), Consent-Leakage-Prüfung, doppelte Tag-Initialisierungen und Conversion-Ziele (`tel:`, `mailto:`, Formulare).
- **SEO Experiment Tracking:** Datiertes Maßnahmen-Logging, Vorher-Nachher-Performanceanalyse aus GSC-Daten (Klicks, Impressionen, Position, CTR), Timeline-Tagesverlauf und Annotationen.
- **Klumpenrisiko-Analyse (Dependency Audit):** Landingpage-Konzentration (Top 1, Top 3, Pareto-Quote, Single Points of Failure), Brand vs. Non-Brand-Abhängigkeit und Suchmaschinen-Resilienz.

## Delivered (PRs #40–#49, 23 November 2026)

- Rule provenance and Google/Bing/Brave/GEO profile scores; Bing Webmaster Tools and IndexNow (new, changed, removed URLs).
- Section-referenced Bing/Brave evidence (verbatim quote or `topic`), five engine-specific rules including the Bing AI-Preferences deadlines.
- Contributor documentation (README, `CONTRIBUTING.md`, `SUPPORT.md`, issue and PR templates).

- Redirect proposal, simulation, approval and Apache/Nginx/CSV draft export; database uniqueness per site/source (migrations `0010`, `0013`).
- Privacy-reduced access-log and 404 monitoring with bounded import, crash recovery, API tests and redirect proposal handoff (migration `0011`).
- Crawl-based schema templates and JSON-LD draft approval with separately HTML-escaped embedding output (migration `0012`).
- CI on Linux, Windows and macOS plus frontend, security and Docker smoke testing. Manual production verification remains outstanding.

## Research

- An open backlink dataset derived from Common Crawl's published web-graph files (host-level first). This needs significant storage and
  batch processing and would ship as a separate optional importer rather than inside the app.
- Google Trends without an official API: revisit if a permitted access route appears.

## Out of scope

- Scraping Google/Bing result pages, proxy rotation, captcha solving.
- Estimating search volumes or traffic without a data source.
- Link-building automation.
