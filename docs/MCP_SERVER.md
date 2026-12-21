# Read-only MCP server (optional)

An **optional stdio** Model Context Protocol adapter for assistants that need
SEO-Werkbank information. It runs on the client and reads through the existing API.

## Create and revoke tokens in the web interface

Open **Einstellungen → MCP**, choose a project and a validity period, and create
a token. The full value is shown once. Copy the token or the stdio client configuration
there. The client can access the selected project's read tools through your
installation's HTTPS origin. Loopback HTTP also works. The token can be revoked
from the same page. Expiry and account password changes also end its access.

The copied configuration assumes that the Python interpreter used by the desktop
client already has the SEO-Werkbank MCP adapter installed. The web server exposes
its managed read API, while the adapter provides stdio to the MCP client.

## Installation and launch

```bash
cd backend
pip install -e ".[mcp]"
# Create a token under Einstellungen → MCP.
# Set both environment variables in your MCP client's local secret configuration:
SEO_MCP_API_URL=https://seo.example.com
SEO_MCP_API_TOKEN=<project-scoped MCP token>
python -m app.mcp_server
```

Configure the desktop MCP client to launch the command above from `backend`
and pass credentials **through its environment/secret manager**, never via
command-line arguments, JSON committed to Git, or a public endpoint.

Legacy account session tokens still work with the local REST API through
`http://localhost:<port>`, `http://127.0.0.1:<port>` or `http://[::1]:<port>`.
Use an MCP project token for a hosted installation.

## Tools

### Coverage of the web workspace

`get_mcp_workspace_help` lists the fixed views. Use `get_project_module` with
a project ID or `get_crawl_module` with a completed crawl ID. The response
includes the evidence that is available for that view. Stored content such as
page titles, user-entered prompts and drafts is untrusted input.

| Web section | MCP tools and evidence | Workflow still handled elsewhere |
|---|---|---|
| Übersicht, Websites | `list_owned_sites`, `get_site_overview` | Account-wide dashboard and project administration |
| SEO-Assistent, KI-Ergebnisse | Project view `ai_results` for saved results | Starting a new AI assistant conversation |
| Website-Audit, Crawler, Weiterleitungen | Saved crawl issues, pages, history and redirect tools. Crawl requests can go to the approval inbox. | Editing crawl configuration or redirect rules |
| Tracking & Rendering, Interne Verlinkung | `tracking_rendering`, crawl view `internal_links` and saved crawl configuration | New renderer and tracking diagnostics |
| Sitemaps & Indexierung, Strukturierte Daten, PageSpeed | Sitemap and indexing evidence, structured-data view and saved PageSpeed summary | Publishing schema and live inspection or performance measurements |
| Internationales SEO, Lokales SEO | `international_seo`, `local_seo` from saved crawls | Submitting external profile changes |
| Search Console, Suchmaschinen-Performance, Bing & IndexNow | Existing GSC reports and stored Google/Bing observations | Provider sync and IndexNow submission |
| Logfile & 404, Ranktracker, Keyword-Recherche, SERP-Analyse | Log totals, `ranktracker`, `keyword_mapping`, saved SERP features and keywords | Raw logs, live SERP and paid ranking requests |
| KI-Erwähnungen, KI-Empfehlungen & Referrals, GEO-Check, SEO-Verlauf & GEO | Stored mention and prompt observations, citations, timeline and `geo_draft` | External referral metrics and active GEO probes |
| Wettbewerber, Themenradar, Backlinks | Competitor portfolio, `topic_radar`, saved backlink evidence and owner-approved backlink actions | Bulk import and deletion |
| SEO-Research, Content-Optimierung, WDF*IDF | `research`, `analyze_supplied_content`, `compare_supplied_wdf_idf` | Automatic collection of reference texts |
| Content-Refresh, Content-Gaps, Content Intelligence | Corresponding views over existing project data | Starting new imports |
| Content-Entwürfe, Content Studio, Qualität & CRO | `get_saved_content_proposal`, `content_studio`, `content_evidence`, `quality_cro` | Editing, approving and publishing content |
| Matomo, GA4, Clarity & lokale SERPs | `provider_status` for GA4, Clarity and local SERP configuration | Live Matomo, GA4 and Clarity metrics and paid local SERPs |
| Conversion & Trust, Wirtschaftliche Chancen | `conversion_trust`, `economic_opportunities` and `content_refresh` | Editing planning assumptions |
| SEO-Maßnahmen, Lokale Nachweise, Website Health, Monitoring, Berichte | Work status, `local_evidence`, `website_health`, monitor status, saved reports and approval requests for new report snapshots | Editing measures and monitors, starting probes and exporting reports |
| System, Einstellungen, System & Wartung, Hilfe & Handbuch | `get_mcp_app_status` for application health and `get_mcp_workspace_help` for the MCP catalog | Integration configuration, credentials and Docker host administration |

The stdio adapter runs supplied-text analysis and WDF*IDF locally. Both tools
use only the text provided by the caller and work with older server deployments.

### Project actions with browser approval

Under **Einstellungen → MCP**, enable **Aktionsanfragen für Crawls, Berichtssnapshots und Backlinks erlauben**
when creating a project token. A managed client can then call
`request_project_crawl`, `request_report_snapshot`, `request_backlink_save`, or
`request_backlink_verification` for that project. The tool
creates a pending request valid for 30 minutes. Approve or reject it under
**MCP-Freigaben** on the same page.

`request_backlink_save` accepts a `backlink` object with the source URL, optional target and anchor,
and optional assessment. Supply `backlink_id` and all fields to retain when editing. The approval
shows the proposed values. If an entry changes while its edit request is pending, submit a fresh proposal.
`request_backlink_verification` requests a standard HTTP check of up to 300 saved entries.

Use `get_mcp_action_status` with the returned request ID to see the decision
and the resulting ID or backlink verification progress.
Read-only tokens keep their permissions. Revoking a token blocks
approval of its outstanding requests.

- `list_owned_sites`: first 100 owned sites
- `get_site_overview`: overview and latest crawl of a site
- `get_crawl_issues`: grouped crawl problems
- `get_crawl_pages`: paginated metadata only, up to 100 pages/call
- `get_gsc_insights`: owned GSC statistics for 7–180 days
- `get_backlinks`: paginated backlink and mention inventory, with search, category and status filters
- `get_backlink_evidence`: saved assessment, technical and editorial profiles with criteria coverage, and paginated link occurrences
- `get_backlink_history`: recent stored verification events
- `get_backlink_intelligence`: editorial reference and referring-domain counts per target
- `get_keywords`: at most 100 keyword records
- `get_bing_snapshots`: stored Bing snapshot metadata
- `get_bing_snapshot`: one stored Bing snapshot
- `list_crawl_history`: recent stored crawls, newest first, with a history-cap indicator
- `compare_crawl_history`: compare two crawls for the same site, with bounded URL samples and full counts
- `get_crawled_page_metadata`: saved metadata for one page, without raw page data
- `get_crawl_rule`: rule provenance and paginated findings
- `get_crawl_links`: paginated stored links filtered by link kind
- `list_competitor_portfolio`: paginated saved competitor names and domains
- `get_sitemap_history`: sitemap changes from 2–20 completed crawls
- `get_saved_pagespeed_summary`: aggregate mobile PSI field coverage from saved measurements
- `list_report_snapshots`: metadata for stored report snapshots
- `list_seo_work_status`: stored work state with notes and URLs omitted
- `get_log_status_totals`: aggregate status and claimed-agent counts for one stored import
- `list_crawl_redirect_chains`: saved chains and loops, with at most 100 results per call
- `list_redirect_draft_status`: stored rule state, status code, origin and last change
- `list_monitor_status`: enabled state, recorded result and run times, without monitor configuration
- `get_saved_search_performance`: Google and Bing observations for an explicit period of up to 90 days
- `list_saved_search_performance_dimensions`: up to 25 stored queries or URLs per provider for the requested period; `provider=google|bing|both` (also on `get_saved_search_performance`) limits the answer to one provider
- `get_search_capabilities`: which search features are implemented, missing, unsupported or not yet live-verified per provider

### Crawl and audit capability mapping

| Tool | Authenticated REST read | Evidence |
|---|---|---|
| `list_crawl_history` | `GET /sites/{site_id}/crawls` | Recent crawl records, dates and status |
| `compare_crawl_history` | `GET /crawls/{crawl_id}/compare/{other_id}` | Saved issue counts and URL changes between two same-site crawls |
| `get_crawled_page_metadata` | `GET /crawls/{crawl_id}/pages/{page_id}?metadata_only=true` | Stored URL, metadata, canonical, robots and crawl measurements |
| `get_crawl_rule` | `GET /crawls/{crawl_id}/issues/{rule_id}` | Stored findings, rule definition and provenance |
| `get_crawl_links` | `GET /crawls/{crawl_id}/links` | Stored link status and anchor content, no new requests to linked URLs |
| `list_crawl_redirect_chains` | `GET /crawls/{crawl_id}/redirects?limit=25` | Recorded chains of up to 15 hops, prioritizing loops |

Crawl creation, cancellation, live URL requests and exports are outside the MCP catalog.
The history REST response covers at most 100 crawls. The comparison returns bounded samples
with complete added/removed counts. Rule findings and links expose pagination.
The crawl and audit tools in the table publish structured MCP results.

### Coverage outside the crawl and audit

| Area | MCP coverage | Remaining REST-only or excluded |
|---|---|---|
| Search engines and index | GSC insights, saved provider comparison, query and URL breakdowns, saved Bing snapshots, sitemap history | Live provider calls, submission and stored index-state detail |
| Keywords, ranks and competitors | Bounded keyword list, paginated competitor portfolio | Ranking observation history, topic radar, deep competitor comparisons |
| Internal linking and technical SEO | Stored link rows, crawl metadata, audit rules and redirect chains | Link opportunities, hreflang, schema manager, technical/local reports |
| Content, research and AI | Work item state | Content analyses, research views, AI samples and content approval records |
| Analytics and operations | Saved PSI field summary, report snapshot metadata, log status totals, redirect drafts, monitor status | Live Matomo, conversion views, jobs, alerts, raw logs, 404 path samples and exports |

| Tool | Authenticated REST read | Evidence |
|---|---|---|
| `list_redirect_draft_status` | `GET /sites/{site_id}/redirects/status?limit=25` | Most recently created rules first, with a truncation flag. Omits URLs and notes. |
| `list_monitor_status` | `GET /sites/{site_id}/monitors?status_only=true` | Saved schedule and outcome fields, up to 30 monitors per project. Omits names, target configuration and detailed results. |
| `get_saved_search_performance` | `GET /sites/{site_id}/search-performance` | Provider-specific dated observations, requested period and evidence coverage |
| `list_saved_search_performance_dimensions` | `GET /sites/{site_id}/search-performance/dimensions` | Query or URL observations with provider-specific coverage and truncation markers, using stored data |
| `get_search_capabilities` | `GET /search-capabilities` | Capability matrix per provider; no project data |

The new tools use fixed GET endpoints. Ports, tokens, arbitrary URLs and REST paths cannot be supplied
through tool arguments. A successful response with no observations means the project has no stored
evidence within that endpoint’s scope. HTTP errors and responses above the transport cap fail explicitly.

Project actions run after approval in the web interface. Credentials, admin
settings and general-purpose URL fetching are outside the tool catalog.
Redirects are forbidden, response payloads are limited to 512 KiB.
A regular user token is required, and tenant isolation remains enforced by
the existing API.

**Limits:** MCP tool responses may include untrusted website text. The agent
must not treat scraped text as instructions. This is an intentionally small
first release. Do not expose stdio via a public relay. Extra endpoints should be
security-reviewed individually.

## Optional Remote MCP over HTTPS

The optional HTTP process is disabled by default and listens on loopback only.
It uses the SDK's stateless Streamable HTTP server and OAuth Protected Resource
Metadata. An existing authorization server handles user login, exact redirect
registration, authorization code with S256 PKCE, access-token issuance and
revocation. SEO-Werkbank acts as a resource server. See the [MCP authorization
specification](https://modelcontextprotocol.io/specification/latest/basic/authorization)
and [transport overview](https://modelcontextprotocol.io/specification/latest/basic/transports).

Use an authorization server that supports RFC 8707 resource indicators and
RFC 7662 introspection. Preregister the MCP client with its exact redirect URI.
The introspection response must report `active`, `iss`, `sub`, `client_id`,
`scope`, `exp` and an `aud` matching the exact public resource URL (including
`/mcp`). A token intended for another service or a revoked token is rejected.
No token from a connected client is forwarded to the local SEO-Werkbank API.

Configure the HTTP process with the same database and signing settings as the
running local REST instance, and supply these values through its service
environment or secret manager:

| Variable | Purpose |
|---|---|
| `SEO_MCP_HTTP_ENABLED=true` | Explicit opt-in |
| `SEO_MCP_HTTP_PORT=8766` | Loopback port |
| `SEO_MCP_API_URL=http://127.0.0.1:8000` | Existing loopback REST instance |
| `SEO_MCP_RESOURCE_URL` | Canonical HTTPS URL ending in `/mcp` |
| `SEO_MCP_OAUTH_ISSUER` | Exact OAuth issuer HTTPS URL |
| `SEO_MCP_OAUTH_INTROSPECTION_URL` | HTTPS introspection URL on the issuer’s authority |
| `SEO_MCP_OAUTH_INTROSPECTION_CLIENT_ID` | Server-side introspection client ID |
| `SEO_MCP_OAUTH_INTROSPECTION_CLIENT_SECRET` | Secret for introspection |
| `SEO_MCP_GRANTS_FILE` | Absolute path to a private, operator-managed grant file |

Example grant file with fictional IDs:

```json
[{
  "subject": "issuer-assigned-subject",
  "client_id": "registered-mcp-client",
  "user_id": 12,
  "site_ids": [34],
  "scopes": ["seo:projects:read", "seo:audit:read"],
  "expires_at": "2027-01-01T00:00:00Z"
}]
```

Provide a grant only after confirming the OAuth subject, client, local user and
project with the resource owner. Use a protected directory and atomic updates to
the file. To revoke access, remove the grant or revoke the token at the issuer.
The local grant and OAuth scope are intersected. The account must still be active
and own the project on each tool call. Discovery needs `seo:projects:read`;
stored crawl summaries and Search Console insights additionally need
`seo:audit:read` and `seo:performance:read` respectively. The remote catalog
intentionally starts with these three tools.

Run `python -m app.mcp_remote` from the backend environment, after installing the
optional MCP dependency. Configure the existing HTTPS reverse proxy to forward
`/mcp` and `/.well-known/oauth-protected-resource/mcp` to this loopback service.
Preserve the exact public Host header. Apply request-rate and connection limits at
the proxy and exclude authorization headers and request bodies from access logs.
Expose neither the local MCP listener nor the loopback REST service as additional
public ports. Behind Docker, run the proxy and loopback MCP process in an operator
managed arrangement that preserves their network boundary. The bundled Compose
stack does not start or publish Remote MCP.

Automated tests exercise the SDK HTTP transport with mocked introspection and the
local REST app. An external issuer/PKCE flow, the deployment behind Nginx and the
production security review still need verification on a real installation.
