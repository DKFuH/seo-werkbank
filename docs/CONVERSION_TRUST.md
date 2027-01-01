# Conversion & Trust Intelligence

This industry-agnostic module builds on the site-scoped SEO research records.

- **Funnel steps:** action, stage, intended URL, manually observed friction, form field notes and optional evidence.
- **Trust proofs:** named claim, optional external proof URL, type of evidence.
- **Brand profiles:** positioning, offer, target audience and source.
- **Crawl reconciliation:** actual title/H1/meta and lexical CTA hints for URLs with records.

## Landing page crawl signals

The same Conversion & Trust page also shows existing crawl-based text signals and manually recorded landing-page CRO observations. These remain separate from the visual browser check and are not conversion measurements. Content evidence, comparisons and asset briefs remain under Content-Qualität.

## CRO page check

Measures up to 25 selected pages in Chromium, each in a phone (390 × 844) and a desktop (1440 × 900) viewport.

- **Requirements:** a completed crawl and [Playwright with Chromium](TECHNICAL_DIAGNOSTICS.md). Without them the start button stays
  disabled; everything else on the page works.
- **Page selection:** ordered by visits from Matomo (entries), GA4 (sessions) or Search Console (clicks), last 90 days. "Automatisch"
  tries them in that order and names every source that failed. A source chosen by hand is never replaced. Without visitor data the
  pages are ordered by internal links. The UI defaults to “Ohne Besucherdaten (interne Links)” to make no analytics or GSC data request; all browser checks still run.
- **Findings:** call to action missing, below the first screen, covered by an overlay, or more than 3 competing targets; form with
  more than 6 required fields or unlabeled fields; phone number not clickable on phones; no trust hints detected.
- CTA recognition also considers common action destinations and explicitly marked primary controls, distinguishing generic navigation and known consent controls. A covered marked primary CTA can be flagged even when other calls to action are visible. These are signals, not an inferred actual conversion goal.
- Mobile touch target heuristics report button-like, uncovered actions in the first viewport below 24 CSS pixels on either axis and separately flag 24–43 CSS pixels as below a 44-pixel comfort recommendation. Measured dimensions accompany the findings. Inline text links, unmeasurable controls, and obscured actions are not treated as failed sizing checks. This is not a WCAG conformance test; spacing and exemptions are not assessed.
- **Result:** first-screen screenshots, findings per page and suggestions in the priority center (`/priorities`). The last
  3 completed checks are kept per site; screenshots are stored under `data/cro/` and removed together with the site.
- **AI assessment (optional, per page, on click):** sends title, H1, stored page text, call-to-action labels and findings to the
  configured provider. Screenshots are never sent.

The check reads pages only: it clicks nothing, submits nothing, respects `robots.txt` and blocks known tracking scripts and
Matomo's default endpoints so that it normally does not count as a visit (renamed or proxied trackers are not recognised). All findings are rules of thumb from word lists and measurements. They are no conversion measurement
and predict no conversion rate.

## Limits of the recorded evidence

Missing evidence is marked explicitly. An entered URL does **not** prove a
certification, testimonial, award or claim is genuine. A CTA word in
the crawl is not a visual test; use the CRO page check for that. The absence of a documented funnel stage is not proof
that a website lacks that stage.

No automated review scraping, trust score, invented premium positioning score,
private customer data, Form submission automation or conversion lift attribution.

UI: `/conversion-trust`; entry forms: `/research`
API: `GET /api/sites/{site_id}/conversion-trust`, `/api/sites/{site_id}/cro/…` (see [API](API.md))
All routes check ownership of the selected site.


## Context, device focus, optional delayed states and comparable runs

- For each selected URL, optionally set its intended search intent, or use existing locally mapped keywords and stored manual/built-in keyword intent. Unmapped, contradictory, secondary or unresolved intents are not failures. Only clear decision/purchase intent with exclusively informational recognized CTA destinations produces an intent mismatch review hint; this is intentionally conservative and not a measured visitor purpose. No external API or analytics is called for this mapping.
- Default device focus is neutral. A run can prefer mobile or desktop; the latest completed project run orders findings for that device first, while findings confined to the other device remain available at lower urgency. This is a manual review preference, not inferred traffic or a business value score.
- Optional dynamic observation waits 10 or 45 seconds after the initial screenshot and samples the visible CTAs; then scrolls once to 50% of the current scrollable document and samples after one second. A site with no scrollable content or redirect gets an unavailable state. This is a bounded sample, not the complete user journey or continuous timer detection. The first screenshot is unchanged. 25 pages at 45 seconds on two viewports may add ~38 minutes. No clicking, consent, typing or form submission; non-GET/HEAD requests are blocked by the CRO browser guard, and existing URL and tracker checks remain active. GET requests and renamed trackers can still have website-defined side effects.
- Completed runs with the same rule revision compare matching URL, viewport and explicit issue/ok outcomes against the immediately preceding retained completed run. Missing/unknown checks, changed intent source or class, and dynamic states with differing wait settings are excluded. Results show only observed resolved/new findings, never conversion lift. Old runs remain readable but are not compared to the new rule revision.
