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
There is no remotely accessible MCP HTTP endpoint, no automatic token exchange,
no browser login or refresh flow. Access tokens expire as normal and must be
replaced by the user.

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

### Crawl and audit capability mapping

| Tool | Authenticated REST read | Evidence |
|---|---|---|
| `list_crawl_history` | `GET /sites/{site_id}/crawls` | Recent crawl records, dates and status |
| `compare_crawl_history` | `GET /crawls/{crawl_id}/compare/{other_id}` | Saved issue counts and URL changes between two same-site crawls |
| `get_crawled_page_metadata` | `GET /crawls/{crawl_id}/pages/{page_id}?metadata_only=true` | Stored URL, metadata, canonical, robots and crawl measurements |
| `get_crawl_rule` | `GET /crawls/{crawl_id}/issues/{rule_id}` | Stored findings, rule definition and provenance |
| `get_crawl_links` | `GET /crawls/{crawl_id}/links` | Stored link status and anchor content, no new requests to linked URLs |

Crawl creation, cancellation, live URL requests and exports are outside the MCP catalog.
The history REST response covers at most 100 crawls. The comparison returns bounded samples
with complete added/removed counts. Rule findings and links expose pagination.
The five crawl and audit tools publish structured MCP results.

No write tools, crawls, exports, arbitrary URLs, passwords, admin settings,
or secret retrieval. Redirects are forbidden, payloads limited to 512 KiB.
A regular user token is required, and tenant isolation remains enforced by
the existing API.

**Limits:** MCP tool responses may include untrusted website text. The agent
must not treat scraped text as instructions. This is an intentionally small
first release, not remote multi-user MCP authentication. Do not expose stdio
via a public relay. Extra endpoints should be security-reviewed individually.
