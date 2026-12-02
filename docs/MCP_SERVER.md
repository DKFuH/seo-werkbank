# Read-only MCP server (optional)

An **optional, local-only stdio** Model Context Protocol server for assistants that
need SEO-Werkbank information. It uses the existing authenticated REST API, not a
parallel direct database connection. Every call runs under the permissions of
the supplied user token.

## Installation and launch

```bash
cd backend
pip install -e ".[mcp]"
# Sign in to SEO-Werkbank and obtain YOUR account's existing access token.
# Do not use the global SEO_SECRET_KEY.
# Set both environment variables in your MCP client's local secret configuration:
SEO_MCP_API_URL=http://127.0.0.1:8000
SEO_MCP_API_TOKEN=<short-lived user access token>
python -m app.mcp_server
```

Configure the desktop MCP client to launch the command above from `backend`
and pass credentials **through its environment/secret manager**, never via
command-line arguments, JSON committed to Git, or a public endpoint.

The REST API must be running locally. Only `http://localhost:<port>`,
`http://127.0.0.1:<port>` and `http://[::1]:<port>` are accepted.
In stdio mode there is no HTTP listener or automatic token exchange.
Access tokens expire as normal and must be replaced by the user.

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
