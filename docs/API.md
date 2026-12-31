# API Guide

The complete, always-current reference is generated from the code:

- Swagger UI: `http://localhost:8000/api/docs`
- ReDoc: `http://localhost:8000/api/redoc`
- OpenAPI schema: `http://localhost:8000/api/openapi.json`

All endpoints live under `/api`. Most accept and return JSON; uploads use multipart form data, and exports may return files. Except for explicitly public endpoints, calls require
`Authorization: Bearer <token>`.

## SEO-Operations API (Stand: PR #49)

Sämtliche Pfade in dieser Tabelle haben das Präfix `/api`, benötigen ein authentifiziertes Bearer-Token und prüfen die Berechtigung auf die jeweilige Website. Alle URL-Prüfungen und Exporte erfolgen ohne Änderung am Webserver.

| Bereich | Methode und Pfad | Zweck / Grenze |
|---|---|---|
| Prioritäten | `GET /sites/{site_id}/priorities` | Regelbasierte nächste Handlung, Warteschlange, Voraussetzungen und offene Maßnahmen; optional `include_hidden=true` |
| Prioritäten | `POST /sites/{site_id}/priorities/decisions` | Vorschlag bestätigen, 7/30 Tage erinnern, begründet ausblenden oder wiederherstellen; Fingerprint schützt vor veralteter Datenbasis |
| URL-Portfolio | `POST /sites/{site_id}/url-portfolio/runs` | Hintergrundlauf aus abgeschlossenem Crawl starten; Body: optional `crawl_id`, `gsc_days`, `analytics_days`, `analytics_source=auto\|none\|matomo\|ga4` |
| URL-Portfolio | `GET /sites/{site_id}/url-portfolio/runs`, `GET …/runs/{run_id}` | Eigene unveränderliche Läufe und ihre Datenherkunft lesen |
| URL-Portfolio | `GET …/runs/{run_id}/rows` | Paginierte URL-Ergebnisse; Benchmark `site\|directory\|page_type`, Filter und serverseitig kontrollierte Sortierung |
| URL-Portfolio | `GET …/runs/{run_id}/export?format=csv\|xlsx` | Gespeicherte Messwerte, Scores und Prüf-To-dos exportieren |
| URL-Portfolio | `POST …/runs/{run_id}/rows/{row_id}/work` | Idempotent eine geplante, manuell zu prüfende Content-Maßnahme anlegen; keine Website-Änderung |
| URL-Portfolio | `DELETE …/runs/{run_id}` | Nur einen eigenen abgeschlossenen/fehlgeschlagenen Lauf samt Zeilen löschen; erzeugte Maßnahmen bleiben bestehen |
| Redirects | `GET/POST /sites/{site_id}/redirects` | Regeln anzeigen / neuen unfreigegebenen Entwurf anlegen; gleiche Website-Domain erforderlich |
| Redirects | `PATCH /sites/{site_id}/redirects/{rule_id}` | Nur unfreigegebene Entwürfe bearbeiten |
| Redirects | `POST /sites/{site_id}/redirects/{rule_id}/approve\|reject\|reopen` | Manuelle Entscheidung; Konflikte blockieren Freigabe |
| Redirects | `POST /sites/{site_id}/redirects/suggest` | Vorschläge aus letztem Crawl (keine Fachentscheidung) |
| Redirects | `POST /sites/{site_id}/redirects/simulate` | Snapshot-Prüfung ohne Live-Serverabruf |
| Redirects | `GET /sites/{site_id}/redirects/export?format=apache\|nginx\|csv` | Nur freigegebene Regeln, als Konfigurationsentwurf |
| Logfiles | `POST /sites/{site_id}/logs/import` | Multipart: `file` und `fmt=auto\|common\|combined`, Job-Antwort enthält `job_id` |
| Logfiles | `GET /sites/{site_id}/logs`, `GET /sites/{site_id}/logs/summary?import_id=…` | Importverlauf und aggregierte Auswertungen |
| Logfiles | `DELETE /sites/{site_id}/logs/{import_id}` | Gespeicherte Aggregate eines abgeschlossenen/fehlgeschlagenen Imports löschen |
| Logfiles | `POST /sites/{site_id}/logs/404/redirect` | 404-Pfad und Ziel zu einem **nicht freigegebenen** Redirect-Entwurf zusammenführen |
| Schema | `GET /sites/{site_id}/schema-manager/pages` | Crawl-Seiten zur Auswahl |
| Schema | `POST /sites/{site_id}/schema-manager/prefill` | JSON-LD aus Crawl-Werten, Diff und HTML-escaped Beispiel erzeugen |
| Schema | `POST /sites/{site_id}/schema-manager/proposals` | Separat freizugebende JSON-LD-Content-Maßnahme speichern |
| Schema | `GET/POST /sites/{site_id}/schema-manager/templates` | Site-scoped JSON-LD-Templates verwalten |
| Schema | `PUT/DELETE /sites/{site_id}/schema-manager/templates/{template_id}` | Template ändern/löschen |
| Bing | `GET /bing/sites` | Websites des Bing-API-Schlüssels (Einstellung `bing.api_key`) |
| Bing | `GET /sites/{site_id}/bing/overview?site_url=…` | Suchanfragen (Wochenwerte je Anfrage summiert, Position impressionsgewichtet) und Bingbot-Crawlstatistik; ohne `site_url` Zuordnung über die Domain |
| Bing | `GET /sites/{site_id}/bing/intelligence/{operation}` | Allowlist-Lesezugriff auf Bing-Originaldaten; je nach Operation `keyword` oder gleichhostige `url` erforderlich; keine Management-Mutationen |
| Bing | `GET /sites/{site_id}/bing/content-analysis` | Begrenzte Stichprobe realer Page-Query-Wochenwerte plus letzter Crawl; zeitliche Signale nur bei vollständiger Serienabdeckung |
| Bing | `POST/GET /sites/{site_id}/bing/snapshots` | Bing-Antwort ausdrücklich abrufen und unveränderlich site-scoped speichern bzw. Metadaten auflisten |
| Bing | `GET /sites/{site_id}/bing/snapshots/{snapshot_id}` | Eigenen gespeicherten Snapshot lesen; Providerdaten bleiben von GSC getrennt |
| Bing | `POST /sites/{site_id}/bing/history/rebuild` | Normalisierte Bing-Historie aus gespeicherten Snapshots neu aufbauen, ohne API-Abruf; Snapshots bleiben unverändert |
| Bing | `POST /sites/{site_id}/bing/history/sync` | Hintergrundjob: Traffic-, Query- und Seiten-Snapshot speichern und idempotent importieren; Kontingentfehler → Job-Fehler ohne Schlüssel |
| Bing | `GET /sites/{site_id}/bing/history/coverage` | Gespeicherte Bing-Perioden je Dimension und Granularität |
| Suche | `GET /sites/{site_id}/search-performance/combined` | Google + Bing: Klicks und Impressionen nur über gemeinsam vollständig abgedeckte Tage, CTR aus den Summen, keine Position; sonst `reason` |
| Suche | `GET /sites/{site_id}/search-performance/coverage` | Abdeckung je Anbieter, letzter Erfolg und letzter Fehler des Bing-Monitors, nicht importierte Snapshots |
| Suche | `GET /search-capabilities` | Funktionsmatrix je Anbieter (`implemented`, `unverified_live`, `missing`, `unsupported`) |
| IndexNow | `GET /sites/{site_id}/indexnow/status` | Schlüsseldatei prüfen und Kandidaten seit dem vorherigen Crawl: `new`, `changed`, `removed` (404/410, vorher indexierbar) mit Zählern |
| IndexNow | `POST /sites/{site_id}/indexnow/submit` | Body `source`: `manual\|new\|changed\|removed\|new_changed\|all`, bei `manual` zusätzlich `urls`; nur URLs des eigenen Hosts, Antwort mit IndexNow-Status. Hinweis, keine Indexierungsgarantie |
| Schema | `POST /sites/{site_id}/schema-manager/templates/{template_id}/preview` | Bis zu 30 passende Seiten vorbefüllt ansehen, keine Veröffentlichung |
| Content-Freigabe | `GET/PUT /sites/{site_id}/seo-work/{item_id}/content-proposal` und `POST …/approve` | `proposed_text` ist rohes JSON; bei JSON-LD ist `safe_html` der sicher serialisierte Script-Block |

**Fehlerfälle:** Redirect-Dubletten werden datenbankseitig durch Migration `0013` verhindert und ergeben `409 Conflict`. Nach unerwarteten Log-Jobstartfehlern bleibt der Import als `failed` löschbar. `404`-Vorschläge und Schema-Prüfungen sind keine Belege für eine bereits umgesetzte Änderung oder für Google-Rich-Result-Berechtigung.

## Authentication

| Method | Path | Notes |
|---|---|---|
| GET | `/auth/status` | Public. Whether any account exists and whether registration is open |
| POST | `/auth/register` | `{email, password}`; the first account becomes administrator |
| POST | `/auth/login` | `{email, password}` → `{access_token, user}` |
| GET | `/auth/me` | Current user |
| POST | `/auth/password` | Change password |

## Endpoint groups

| Area | Endpoints (prefix `/api`) |
|---|---|
| Sites | `GET/POST /sites`, `GET/PATCH/DELETE /sites/{id}`, `GET /sites/{id}/overview`, `GET /dashboard` |
| Priorities | `GET /sites/{id}/priorities`, `POST /sites/{id}/priorities/decisions` |
| Crawls | `POST/GET /sites/{id}/crawls`, `GET/DELETE /crawls/{id}`, `POST /crawls/{id}/cancel`, `GET /crawls/{a}/compare/{b}` |
| Crawl data | `GET /crawls/{id}/pages` (search, filters, sort, pagination), `/pages/{page_id}`, `/links`, `/redirects`, `/duplicates` |
| Audit | `GET /crawls/{id}/issues`, `/issues/{rule_id}`, `GET /rules` (public rule catalogue). Regeln und Befundgruppen enthalten `classification`, `profiles` und `search_engines.{bing,brave}` mit `status`, `evidence` (`quoted`\|`topic`), `section`, `quote`, `source_status`; die Zusammenfassung zusätzlich `profile_scores` (Google, Bing, Brave, GEO) |
| Architecture | `GET /crawls/{id}/internal-links`, `/link-opportunities`, `/graph` |
| Sitemaps / schema / i18n / local | `GET /crawls/{id}/sitemaps`, `/sitemap.xml`, `/schema`, `/hreflang`, `/local`; `POST /sites/{id}/citations/import` |
| Exports | `GET /crawls/{id}/export?dataset=pages|issues|links|broken_links|redirects|all&format=csv|xlsx|json`, `GET /crawls/{id}/report.pdf` |
| Keywords | `POST /keywords/suggest`, `/keywords/cluster`, `/keywords/intent`; `GET/POST/DELETE /sites/{id}/keywords`, `/keywords/import`, `/keywords/mapping`, `/keywords/export` |
| SERP | `GET /serp/providers`, `POST /serp/analyze` |
| Content | `POST /content/analyze`, `POST /content/fetch` |
| Schema tools | `GET /schema/types`, `POST /schema/validate`, `POST /schema/generate` |
| Page speed | `GET /pagespeed/status`, `POST /pagespeed/run`, `GET /pagespeed/history`, `GET /pagespeed/{id}` |
| Competitors | `GET/POST /sites/{id}/competitors`, `GET .../portfolio` (paginated metadata), `DELETE .../{cid}`, `POST .../{cid}/crawl`, `GET .../report.pdf` |
| Backlinks | `GET/POST /sites/{id}/backlinks`, `PUT /backlinks/{backlink_id}`, `GET /backlinks/{backlink_id}/history`, `/backlinks/summary`, `/backlinks/intelligence`, `POST /backlinks/import`, `/backlinks/verify`, `GET /backlinks/export`, `DELETE /backlinks` |
| Search Console | `GET /gsc/status`, `/gsc/auth-url`, `/gsc/properties`, `POST /gsc/disconnect`; `POST /sites/{id}/gsc/sync`, `/gsc/import`, `GET /gsc/performance`, `/gsc/insights`, `DELETE /gsc/data` |
| Monitoring | `GET /monitoring/kinds`, `GET/POST /sites/{id}/monitors`, `PATCH/DELETE /monitors/{id}`, `POST /monitors/{id}/run`, `GET /alerts`, `POST /alerts/read`, `GET /alerts/export` |
| Link context | `GET /crawls/{id}/link-opportunities/context` |
| Content refresh / value | `GET /sites/{id}/content-refresh` (value scenarios are computed in the browser) |
| SEO work items | `GET/POST /sites/{id}/seo-work`, `PATCH/DELETE .../{item}`, `GET/POST .../{item}/snapshots`; additive Priorität, Fälligkeit, Begründung und Herkunft |
| Content proposals | `GET/PUT /sites/{id}/seo-work/{item}/content-proposal`, `POST .../approve`, `/reopen`, `/mark-published` |
| AI visibility | `GET/POST /sites/{id}/ai-visibility/observations`, `DELETE .../{observation}` |
| Competitor radar / local evidence | `GET /sites/{id}/competitor-topic-radar`, `/local-action-plan`, `/publication-evidence` |
| Rank tracker | `GET/POST /sites/{id}/rank-targets`, `DELETE .../{target}`, `POST .../{target}/observations`, `POST .../{target}/capture` |
| SEO research | `GET/POST /sites/{id}/research`, `PATCH/DELETE .../{record}`; `GET /sites/{id}/research/topic-coverage`, `/question-tree`, `/journeys`, `/content-evidence`, `/cro-audit`, `/comparison-review`, `/asset-briefs`, `/change-timeline`, `/serp-features`, `/indexing-review`, `/geo-citations` |
| Conversion & trust | `GET /sites/{id}/conversion-trust` |
| CRO page check | `GET /sites/{id}/cro/candidates?source=auto\|matomo\|ga4\|gsc&q=`, `POST /sites/{id}/cro/runs` with `{"urls": [1..25], "source": "auto"}`, `GET /sites/{id}/cro/runs`, `GET /sites/{id}/cro/runs/{run_id}`, `GET /sites/{id}/cro/results/{result_id}/screenshot/mobile\|desktop` |
| Jobs | `GET /jobs`, `GET /jobs/{id}`, `POST /jobs/{id}/cancel` |
| Settings (admin) | `GET/PUT /settings` |
| AI (optional) | `GET /ai/status`, `POST /ai/jobs`, synchronous compatibility endpoint `POST /ai/run` |
| Saved AI results | `GET /sites/{id}/ai/results`, `DELETE /sites/{id}/ai/results/{job_id}` |
| System | `GET /health` (public) |

Start a long AI task with `POST /ai/jobs` using the same JSON body as `POST /ai/run`. The response is
`202 Accepted` with `job_id`. Poll `GET /jobs/{job_id}`, and read `result` when the status is
`completed`. Use `POST /jobs/{job_id}/cancel` to cancel. Jobs are owned by the initiating account.
Repeating an identical request from that account while the job is queued or running returns the
same ID. The configured timeout (`SEO_AI_TIMEOUT_SECONDS`, default 300) starts when the job runs.

The results endpoint lists completed AI jobs for the authenticated owner and selected project, newest first. It accepts
`page`, `per_page` (maximum 50) and an optional `rule_id`. Each result includes the model, provider, completion time,
crawl/page/rule references where applicable, prompt version and a digest of the supplied context. The `outdated` flag
indicates an older crawl or prompt version. Older jobs without metadata can still be listed without the rule filter.
Inputs and provider settings are not copied into the history. Results remain available until manually deleted. Deleting
clears the stored response and its evidence while keeping the job status for operations. To apply
a retention window, preview the count with `GET /sites/{id}/ai/results/expiry?older_than_days=90`
then send `DELETE /sites/{id}/ai/results/expiry?before=<returned cutoff>`. Both actions affect only
the current account and project. The most recent 24 hours are protected.

Administrators can configure task profiles using `model_summary`, `model_technical` and `model_content` in the
existing AI settings. Empty fields use the configured standard model. Profiles share the same provider, AI job
limits and standard generation budgets. A failed model request never retries with a different model. `GET /ai/status`
reports model-catalog availability when the provider supplies usable catalog data, and completed task responses
include the effective provider, model and profile. Before a run starts, the effective model is checked against the
provider's catalog (cached for 60 seconds): a model the catalog does not list is refused with 422 and nothing is sent;
unknown availability (provider unreachable or no catalog) does not block the run. Runs against an OpenAI-compatible
API carry a `billing_note`, because that provider bills the configured key.

All AI calls (jobs, `/ai/run`, prompt tests, backlink relevance) share `SEO_MAX_CONCURRENT_AI_JOBS` slots (default 1),
independent of the general job limit. Queued AI jobs report "Wartet auf einen freien KI-Platz"; the synchronous
`/ai/run` answers 429 after `SEO_AI_RUN_WAIT_SECONDS` (default 30) without a free slot.

`technical_temperature` and `technical_max_output_tokens` override generation settings for technical tasks
(`explain_issue`, `prioritise_fixes`, `internal_links`, `schema`, `ranking_decline`). They default to 0.15 and
500 tokens; an empty value inherits the general setting. The provider payload is tested automatically.
Answer quality depends on the model: compare budgets and profiles on your own findings with
`python scripts/ai_profile_eval.py --crawl-id <id> --config "name:temperature=0.15,max_output_tokens=500" ...`
(optionally `--profiles`). The script runs sequentially against the configured provider only, never a fallback,
and writes a JSON and Markdown report with duration, truncation, answer length and figures that do not occur
in the supplied data. Quality itself still needs a human read of the stored answers.

Administrators can enable `stream_responses` for background jobs. The API reads
[Ollama NDJSON](https://docs.ollama.com/api/streaming) or
[Chat Completions events](https://developers.openai.com/api/reference/resources/chat/subresources/completions/streaming-events).
Keep polling the authenticated job URL (`GET /jobs/{id}` answers with `Cache-Control: no-store`). Running jobs
can include an incomplete `result.partial_output`, while completed jobs contain the full response. Polling does
not depend on a proxy flushing a streaming response, so no `proxy_buffering`/`X-Accel-Buffering` change is needed.
A compatible provider that returns ordinary JSON still returns a final result. If the provider rejects the
streaming request before sending any content (HTTP 400, 404, 405, 415, 422 or 501), the job asks the same provider
and model once without streaming and marks the result `streaming_fallback: true`; no other model or provider is used,
and nothing is repeated once content has arrived.

When a job is cancelled, times out, fails at the provider, its stream ends without a completion signal, or the
server restarts, any text streamed so far is kept as `{partial_output, incomplete: true, stop_reason}` with
`stop_reason` one of `cancelled`, `timeout`, `provider_error`, `stream_ended`, `interrupted`. Such results never
contain `output` and are not listed as saved answers. The UI shows them as an incomplete partial answer. A running
or finished job is resumed after a page reload of the same tab and account (sessionStorage); the project assistant
also keeps its conversation there.

The project assistant uses `task: "project_chat"`, an explicit `site_id`, a `question` up to 800 characters,
and up to four previous `history` entries with `question` and `answer`. Its context contains bounded local
audit, Search Console, competitor, recorded SERP observations and SEO work data where available. It does
not query Matomo or other live integrations; Matomo figures are not stored, so the assistant reports them as
missing. Results list the local sections supplied as context, each with an id (`S1`, `S2`, …), `section`, label,
link and period, and name unavailable sources separately. The model is asked to cite `[S#]` after claims and to
state no figure that is not in the data. `evidence_check` then lists `unverified_numbers` (figures in the answer
that occur nowhere in the supplied data, tolerating rounding and percent notation), the `cited` ids and `unknown`
ids. The check is a heuristic warning, not proof of correctness. Only the configured language model receives
the prompt.

All task data is sent inside a fence `<<<UNTRUSTED_DATA nonce>>>` … `<<<END_UNTRUSTED_DATA nonce>>>` with a random
nonce per request; `<<<`/`>>>` inside the data are defused so crawled text, the question, history and the free-text
`note` (now `user_note` inside the fence) cannot close it. The data is fitted to the model's context instead of being
cut mid-JSON: `SEO_AI_CONTEXT_TOKENS` (default 8192) is sent to Ollama as `num_ctx`, and the data budget is roughly
three characters per token after reserving the instruction and output budget. Oldest conversation turns go first,
then SERP notes, SEO work items and competitors, then the largest lists and texts are halved. The question, the
source list and missing-data notes are kept. `context_trimmed` names what was shortened.

Admins can set `ai.temperature` (0–1, default 0.3) and `ai.max_output_tokens` (64–4096, default 600)
as strings through `PUT /settings`. Ollama receives `num_predict`. Chat Completions receives
`max_completion_tokens` on `api.openai.com` and `max_tokens` on other compatible endpoints.
`truncated` is true when the provider reports that it stopped at the length limit.

Long-running operations (crawls, backlink verification, Search Console sync, monitor runs) return `202` with a `job_id`; poll
`GET /jobs/{id}` until `status` is `completed`, `failed` or `cancelled`.

`GET /sites/{id}/competitors` includes the instance's effective `competitor_limit` per project.
Configure it with `SEO_MAX_COMPETITORS_PER_SITE` (default 50, range 1–100).
If the limit is lowered, existing competitors remain available and additions are blocked until there is capacity.

## Example: audit a site from a script

```bash
BASE=http://localhost:8000/api
TOKEN=$(curl -s $BASE/auth/login -H 'Content-Type: application/json' \
  -d '{"email":"you@example.com","password":"your password"}' | python -c "import sys,json;print(json.load(sys.stdin)['access_token'])")
AUTH="Authorization: Bearer $TOKEN"

# create the site and start a crawl
SITE=$(curl -s $BASE/sites -H "$AUTH" -H 'Content-Type: application/json' -d '{"name":"Example","url":"https://example.com"}' \
  | python -c "import sys,json;print(json.load(sys.stdin)['id'])")
CRAWL=$(curl -s $BASE/sites/$SITE/crawls -H "$AUTH" -H 'Content-Type: application/json' -d '{"max_urls":200}')
CRAWL_ID=$(echo $CRAWL | python -c "import sys,json;print(json.load(sys.stdin)['id'])")
JOB_ID=$(echo $CRAWL | python -c "import sys,json;print(json.load(sys.stdin)['job_id'])")

# wait for it
until curl -s $BASE/jobs/$JOB_ID -H "$AUTH" | grep -Eq '"status":"(completed|failed|cancelled)"'; do sleep 3; done

# results
curl -s $BASE/crawls/$CRAWL_ID/issues -H "$AUTH"
curl -s -o audit.pdf  "$BASE/crawls/$CRAWL_ID/report.pdf" -H "$AUTH"
curl -s -o crawl.xlsx "$BASE/crawls/$CRAWL_ID/export?dataset=all&format=xlsx" -H "$AUTH"
```

## Conventions

- Pagination: `page` (1-based) and `per_page` (max 500); responses contain `total`, `page`, `per_page`, `items`.
- Errors: `{"detail": "message"}` (or FastAPI's validation array for 422). Objects owned by another user return 404.
- Rate limits: 600 requests/minute per IP by default (10/minute for login and registration); exceeding them returns 429.
- Provenance: responses that include estimates carry a `method`, `basis`, `note` or `status` field saying so.

## Content-Gap-Analyse

- `GET /api/sites/{site_id}/content-gap?days=90&min_impressions=10&limit=80`: Authentifizierte, datumsbezogene GSC-Query-URL-Paare mit letztem Crawl abgleichen. Gibt Kategorien, Messwerte, URL-Belege und methodische Warnungen zurück. Begrenzt auf 10.000 Paare und 4.000 Seiten; kein Suchvolumen.
- `POST /api/sites/{site_id}/content-gap/work` mit `{query,target_url,action}`: Erstellt ausschließlich eine geplante Content-Maßnahme auf der eigenen Website, keine CMS-Veröffentlichung. `action` ist `expand`, `new_candidate` oder `review`.

Details: [Content-Gap-Analyse](CONTENT_GAPS.md).

## Intelligence-Module (PRs #54–#57)

Alle Endpunkte sind auf den Eigentümer der ausgewählten Website beschränkt und beginnen mit `/api`:

- `GET /sites/{id}/content-intelligence?days=28`: GSC-Decay, URL-Überschneidung und Query-Trends.
- `GET /sites/{id}/index-intelligence/candidates|history|sitemap-history`: Crawl-Vorschläge, Google-Indexstatus-Historie und Sitemap-Zeitreihe.
- `POST /sites/{id}/index-intelligence/inspect` mit `{\"limit\": 1..10}`: Echte Google-URL-Inspection-Abfragen, kein Live-Test und keine Indexierungsanforderung.
- `POST /sites/{id}/seo-work/{item_id}/editorial-qa`: Analyse eines **noch nicht gespeicherten** redaktionellen Entwurfs; `GET` analysiert gespeicherten Entwurf.
- `GET/POST /sites/{id}/reports/snapshots` sowie `GET /sites/{id}/reports/snapshots/{snapshot_id}.html|.pdf`: archivierte Berichte ohne nachträgliche Messwertänderung.
- `GET /sites/{id}/link-recovery`, `POST /sites/{id}/link-recovery/{backlink_id}/work`: importierte/verifizierte verlorene Links und manuelle Recovery-Maßnahmen.
- `GET /sites/{id}/external-intelligence/status`, `PUT /sites/{id}/external-intelligence/config`, `DELETE /sites/{id}/external-intelligence/config/{provider}`: je Website verschlüsselte GA4-/Clarity-/DataForSEO-Anbieterzugänge, keine Geheimnisse in GET-Antworten.
- `GET /sites/{id}/external-intelligence/ga4|clarity`: **nur echte externe Daten**, Clarity mit lokalem Tageslimit.
- `POST /sites/{id}/external-intelligence/local-rank` mit `{\"target_id\": N, \"acknowledge_cost\":true}`: **zwei explizite kostenpflichtige** DataForSEO-Anfragen für Organic/Maps; Rank-Beobachtungen mit getrennter Anbieterherkunft.

Kein Endpoint bewirkt CMS-Veröffentlichung, externen Outreach oder automatisches Disavow.
