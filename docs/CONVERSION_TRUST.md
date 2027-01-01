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
  pages are ordered by internal links.
- **Findings:** call to action missing, below the first screen, covered by an overlay, or more than 3 competing targets; form with
  more than 6 required fields or unlabeled fields; phone number not clickable on phones; no trust hints detected.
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
