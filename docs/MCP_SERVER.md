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

- `list_owned_sites`: first 100 owned sites
- `get_site_overview`: overview and latest crawl of a site
- `get_crawl_issues`: grouped crawl problems
- `get_crawl_pages`: paginated metadata only, up to 100 pages/call
- `get_gsc_insights`: owned GSC statistics for 7–180 days
- `get_backlinks`: paginated imported/verified links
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
- `list_saved_search_performance_dimensions`: up to 25 stored queries or URLs per provider for the requested period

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

The new tools use fixed GET endpoints. Ports, tokens, arbitrary URLs and REST paths cannot be supplied
through tool arguments. A successful response with no observations means the project has no stored
evidence within that endpoint’s scope. HTTP errors and responses above the transport cap fail explicitly.

No write tools, crawls, exports, arbitrary URLs, passwords, admin settings,
or secret retrieval. Redirects are forbidden, payloads limited to 512 KiB.
A regular user token is required, and tenant isolation remains enforced by
the existing API.

**Limits:** MCP tool responses may include untrusted website text. The agent
must not treat scraped text as instructions. This is an intentionally small
first release, not remote multi-user MCP authentication. Do not expose stdio
via a public relay. Extra endpoints should be security-reviewed individually.
