# Search Intent Intelligence

Ranktracker → Suchintention unifies existing saved keywords, distinct Google Search Console
queries and normalized Bing history query keys for a selected site. The three
sources are labeled independently. This is a query inventory across stored history,
not a performance report, global search volume or conversion measurement.

## Providers
- **Built-in (default)**: DE/EN rule-based classification with matched evidence,
  secondary intent candidates, unknown when evidence is absent or tied,
  and independent local/own-brand flags based on the site's existing business profile.
  No network access or calibrated probability is claimed.
- **DataForSEO**: optional Google Search Intent Labs API using existing per-site credentials.
  Select it explicitly and confirm potential costs for each run. See the [provider documentation](https://docs.dataforseo.com/v3/dataforseo_labs/google/search_intent/live/).
  The returned primary and secondary intent probabilities are provider estimates, not measured outcomes.
  Since the endpoint is Google-based, it is not Bing-specific even when enriching a Bing query.
- **Manual**: correction wins in both views without deleting the original provider results.
  Resetting it restores the chosen provider's result.

Results remain separate by provider and site; GET requests never call external APIs.
The UI explicitly submits up to 100 visible queries; results are reused for 90 days by default
unless a run explicitly ignores the cache. Unreturned provider results remain unclassified.
No automatic paid fallback, retry or scheduled paid sync. Built-in results are also computed
on demand for queries not stored yet. The cache belongs to the project and excludes credentials.

## API
- GET /api/sites/{site_id}/rank-gsc/intents — source, provider, intent, text and page filters; classification counts.
- POST .../intents/classify — keywords, provider, acknowledge_cost, refresh_days, force.
- PUT / DELETE .../intents/manual — store/reset a manual correction.

GSC portfolio and query rows also expose `search_intent` (built-in/manual). Compare
provider-specific records in the dedicated tab. The older keyword-research UI's existing
legacy estimate is unchanged; the new evidence store does not overwrite that field.
SERP/AI classification, country-specific context, explicit foreign-brand terms, automated
intent mismatch detection, MCP and priority-center integration are future extensions.
No paid provider integration has been verified against a live account by this change.

Migration: 0023. Before deployment, run the backend tests and frontend typecheck/build.
