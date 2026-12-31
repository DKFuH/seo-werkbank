# CRO Page Check Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** „Conversion & Trust“ prüft ausgewählte Seiten im echten Browser auf Handy und Desktop, sortiert Befunde nach Besuchen und bietet pro Seite eine KI-Bewertung an.

**Architecture:** Ein gemeinsamer Dienst liefert Seitenbesuche aus Matomo, GA4 oder Search Console. Ein Hintergrundjob misst Seiten mit einer Unterklasse des vorhandenen `Renderer`; reine Funktionen machen aus Messwerten Befunde. API, Prioritäten-Center, KI-Job und Oberfläche lesen die gespeicherten Ergebnisse.

**Tech Stack:** FastAPI, SQLAlchemy, Alembic, optional Playwright/Chromium, React, TanStack Query, pytest, Vitest. Keine neue Abhängigkeit.

**Spec:** `docs/superpowers/specs/2026-12-31-cro-page-check-design.md`

## Global Constraints

- Nur CRO. Keine Touchpoints, Leads, Umbenennung, Scores, Prognosen oder Conversions pro Seite.
- Der Check klickt nichts, sendet keine Formulare ab und stimmt keinem Cookie-Banner zu.
- Höchstens 25 Seiten pro Lauf, Vorschlag 10, Zeitraum 90 Tage, ein aktiver Lauf pro Website, 3 Läufe aufbewahrt.
- Handy 390 × 844 mit Touch, Desktop 1440 × 900. Screenshots: erster Bildschirm, JPEG, unter `data_dir`.
- Automatische Quelle: Matomo → GA4 → Search Console → interne Verlinkung. Eine fest gewählte Quelle wird nie still ersetzt.
- SSRF-Prüfung, Weiterleitungssperre, WebSocket-Sperre und robots.txt gelten für jeden Seitenaufruf.
- KI nur per Klick, nur Text, nie Screenshots.
- Oberfläche deutsch; Code, Bezeichner und Commits englisch. Testdaten neutral, ohne echte Firmen- oder Kundendaten.
- Jeder Endpunkt mit Websitebezug nutzt `get_site_for` und hat einen Test für fremde Konten.

## Review Focus

1. Cookie-Banner überdeckt den CTA: als Verdeckung melden, nicht als „kein CTA“ (Task 3).
2. Matomo ist eingerichtet, aber gerade nicht erreichbar: bei „auto“ weiter zu GA4, mit Hinweis (Task 1).
3. Eine Seite leitet weiter oder lädt nicht: Fehler an dieser Seite, die übrigen werden geprüft (Task 4).
4. Dieselbe Seite mit `?utm_…` und mit/ohne Slash am Ende: Besuche zusammenzählen, Seite nur einmal vorschlagen (Task 1).
5. Seite wurde seit dem Lauf neu gecrawlt oder gelöscht: Ergebnis bleibt lesbar, KI nutzt nur gespeicherten Text (Task 6).

## Dateien

| Datei | Aufgabe |
|---|---|
| `backend/app/services/page_traffic.py` (neu) | Quellenwahl und Besuche pro URL |
| `backend/app/services/cro_rules.py` (neu) | CTA-Begriffe, Messwerte → Befunde |
| `backend/app/crawler/viewport_check.py` (neu) | Browsermessung und Screenshot |
| `backend/app/services/cro_runs.py` (neu) | Laufausführung, Dateien, Aufräumen |
| `backend/app/api/cro.py` (neu) | Endpunkte |
| `backend/app/models.py`, `backend/alembic/versions/0024_cro_page_check.py` | Tabellen |
| `frontend/src/components/CroCheck.tsx` (neu) | Oberfläche, eingebunden in `ConversionTrust.tsx` |

---

### Task 1: Gemeinsame Besucherdaten

**Files:** Create `backend/app/services/page_traffic.py`; Modify `backend/app/api/url_portfolio.py`; Test `backend/tests/test_page_traffic.py`

**Interfaces – Produces:**
- `async load_analytics(owner_id: int, site_id: int, site_url: str, source: str, days: int) -> tuple[dict[str, float] | None, dict]`: unverändert aus `url_portfolio._load_analytics` verschoben.
- `async page_traffic(owner_id: int, site_id: int, site_url: str, source: Literal["auto","matomo","ga4","gsc"], days: int = 90) -> Traffic`
- `@dataclass Traffic: values: dict[str, float]; source: str; metric: str; days: int; warnings: list[str]`. Schlüssel sind `matomo.norm_url(url)`. `source` ist `matomo|ga4|gsc|none`, `metric` ist `Einstiege|Sitzungen|Klicks|""`.

- [ ] **Step 1: Tests schreiben.** `mt.sites`, `mt.overview`, `ext.ga4_landing_pages` per `monkeypatch` ersetzen:
  - `test_auto_prefers_matomo`: beide eingerichtet → `source == "matomo"`, GA4 nicht aufgerufen
  - `test_auto_uses_ga4_without_matomo` → `source == "ga4"`, `metric == "Sitzungen"`
  - `test_auto_falls_through_when_matomo_fails`: `MatomoError` → `source == "ga4"`, `len(warnings) == 1`
  - `test_auto_uses_gsc_then_none`: mit `GscRow` → `"gsc"`; ohne → `"none"`, `values == {}`
  - `test_fixed_source_is_not_replaced`: `source="matomo"` mit Fehler → `source == "matomo"`, `values == {}`, eine Warnung
  - `test_query_and_slash_variants_are_summed`: `/a`, `/a/`, `/a?utm_source=x` mit 1, 2, 3 → ein Schlüssel, Wert `6`
- [ ] **Step 2:** `pytest tests/test_page_traffic.py -q` → FAIL, Modul fehlt.
- [ ] **Step 3: Umsetzen.** GSC-Klicks aus `GscRow` mit `dataset == "query_page"`, API-Daten vor CSV, wie in `url_portfolio._load_gsc`. Ein leeres, fehlerfreies Ergebnis gilt bei „auto“ als nicht verfügbar. `norm_url` vereinheitlicht Slash, Query, `www.` und Schema bereits; gleiche Schlüssel werden summiert.
- [ ] **Step 4:** `pytest tests/test_page_traffic.py tests/test_url_portfolio.py tests/test_matomo.py -q` → PASS.
- [ ] **Step 5: Commit** `refactor: share analytics source selection`

### Task 2: Befundregeln

**Files:** Create `backend/app/services/cro_rules.py`; Modify `backend/app/api/conversion_trust.py`, `backend/app/api/research_quality.py`; Test `backend/tests/test_cro_rules.py`

**Interfaces – Produces:**
- `CTA_TERMS: tuple[str, ...]`: Vereinigung der zwei heutigen Listen; beide APIs importieren sie.
- `is_cta(label: str) -> bool`: ganze Wörter, ohne Groß-/Kleinschreibung; `"Facebook"` ist kein Treffer für `book`.
- `evaluate(m: dict, viewport: Literal["mobile","desktop"]) -> list[dict]`. Befund: `{"code", "status": "issue"|"ok"|"unknown", "title", "detail", "evidence": dict, "basis": "heuristic"}`
- Messwerte `m`: `ctas: [{label, target, in_first_view, covered}]`, `forms: [{required_visible, unlabeled}]`, `phone: {visible_numbers, tel_links}`, `trust: {reviews, contact_person, references}`, `first_view_text: str`. Fehlt ein Schlüssel oder ist er `None`, wird der Status `unknown`.

| code | `issue`, wenn |
|---|---|
| `cta_missing` | `ctas` leer |
| `cta_not_in_first_view` | CTAs vorhanden, keiner mit `in_first_view` |
| `cta_covered` | mindestens ein CTA im ersten Bildschirm, alle dortigen `covered` |
| `cta_competing` | mehr als 3 verschiedene `target` im ersten Bildschirm |
| `form_too_long` | ein Formular mit `required_visible > 6` |
| `form_unlabeled` | ein Formular mit `unlabeled > 0` |
| `phone_not_clickable` | nur `mobile`: `visible_numbers > 0` und `tel_links == 0` |
| `trust_not_detected` | alle drei Werte falsch |

- [ ] **Step 1: Tests schreiben.** Je Code ein Paar aus Befund und `ok`; Grenzwerte 3/4 Ziele und 6/7 Pflichtfelder; `phone_not_clickable` fehlt bei `desktop`; `test_missing_measurement_is_unknown`; `test_covered_cta_is_not_reported_missing` (`cta_covered` ist `issue`, `cta_missing` und `cta_not_in_first_view` sind `ok`); `is_cta("Jetzt Termin buchen")` wahr, `is_cta("Facebook")` falsch.
- [ ] **Step 2:** `pytest tests/test_cro_rules.py -q` → FAIL.
- [ ] **Step 3: Umsetzen.** Titel deutsch; `trust_not_detected` heißt „Keine Vertrauenshinweise erkannt“, nicht „fehlen“.
- [ ] **Step 4:** `pytest tests/test_cro_rules.py tests/test_conversion_trust.py tests/test_research_quality.py -q` → PASS.
- [ ] **Step 5: Commit** `feat: add CRO finding rules`

### Task 3: Browsermessung

**Files:** Create `backend/app/crawler/viewport_check.py`; Modify `backend/app/crawler/render.py`; Test `backend/tests/test_viewport_check.py`

**Interfaces**
- Consumes: `is_cta` (Task 2), `TRACKER_DOMAINS` aus `services/tracking_audit.py`
- Produces: `class ViewportChecker(Renderer)` mit `async check(url: str, viewport: Literal["mobile","desktop"]) -> ViewportResult`; `@dataclass ViewportResult: measurements: dict | None; screenshot: bytes | None; error: str | None`

- [ ] **Step 1: Tests schreiben**, übersprungen ohne Chromium wie in `test_render.py`, gegen eine lokale Testseite:
  - `test_mobile_cta_below_fold`: CTA bei 1200 px → `in_first_view is False`
  - `test_cookie_overlay_marks_cta_covered`: fixiertes Overlay über dem CTA → `in_first_view is True`, `covered is True`
  - `test_form_counts_visible_required_and_unlabeled_fields`: `hidden`- und unsichtbare Felder zählen nicht
  - `test_images_load_but_trackers_are_blocked`: Bild kommt an, `matomo.js` nicht
  - `test_redirect_returns_error_without_screenshot`: `screenshot is None`, `error` gesetzt
  - `test_check_never_submits_or_clicks`: Testserver erhält nur GET
  - `test_crawl_renderer_still_blocks_images`: Verhalten von `Renderer` unverändert
- [ ] **Step 2:** `pytest tests/test_viewport_check.py -q` → FAIL.
- [ ] **Step 3: Umsetzen.** In `Renderer` nur `BLOCKED_TYPES = ("image", "media", "font")` und die Kontext-Erstellung als überschreibbare Methode herausziehen. Die Unterklasse blockiert nur `media` und Tracker und nutzt je Ansicht einen frischen Kontext. Messung per `page.evaluate` nach `_safe_content`; `covered` über `document.elementFromPoint` am Mittelpunkt des CTA. Python filtert die Beschriftungen mit `is_cta`. `first_view_text` auf 3.000 Zeichen kürzen. Screenshot `type="jpeg", quality=70, full_page=False`.
- [ ] **Step 4:** `pytest tests/test_viewport_check.py tests/test_render.py tests/test_diagnostics.py -q` → PASS, mit Chromium ausgeführt und nicht übersprungen.
- [ ] **Step 5: Commit** `feat: measure pages in mobile and desktop viewports`

### Task 4: Läufe, Speicher und API

**Files:** Create `backend/app/services/cro_runs.py`, `backend/app/api/cro.py`, `backend/alembic/versions/0024_cro_page_check.py`; Modify `backend/app/models.py`, `backend/app/main.py`, `backend/app/jobs.py`, `backend/app/api/sites.py`; Test `backend/tests/test_cro_api.py`

**Interfaces**
- Consumes: `page_traffic`, `evaluate`, `ViewportChecker`
- Produces Modelle:
  - `CroRun`: `id, site_id, crawl_id, job_id, status, config, summary, error, created_at, finished_at`, aufgebaut wie `UrlPortfolioRun`
  - `CroPageResult`: `id, run_id, url, title, h1, visits (float|None), findings (JSON {"mobile": [...], "desktop": [...]}), measurements (JSON), page_text (Text), error`
- Produces API:
  - `GET /sites/{id}/cro/candidates?source=auto` → `{source, metric, days, warnings, browser_available, crawl_id, items: [{url, title, visits}]}`; Vorauswahl sind die ersten 10
  - `POST /sites/{id}/cro/runs` `{urls: 1..25, source}` → 202
  - `GET /sites/{id}/cro/runs`, `GET /sites/{id}/cro/runs/{run_id}` mit `items`, nach `visits` absteigend, ohne Wert zuletzt
  - `GET /sites/{id}/cro/results/{result_id}/screenshot/{mobile|desktop}` → `image/jpeg`, `Cache-Control: private`
- Dateien: `data_path / "cro" / str(site_id) / str(run_id) / f"{result_id}-{viewport}.jpg"`; Pfade entstehen nur aus Zahlen und dem festen Ansichtsnamen.

- [ ] **Step 1: Tests schreiben** mit ersetztem `ViewportChecker`:
  - `test_candidates_fall_back_to_inlinks_without_analytics`: `source == "none"`, `visits is None`, Reihenfolge nach `inlinks`
  - `test_run_requires_browser` → 409; `test_run_requires_completed_crawl` → 409; `test_second_active_run_is_rejected` → 409
  - `test_rejects_foreign_urls_and_more_than_25` → 422; erlaubt sind nur indexierbare HTML-Seiten des letzten eigenen Crawls
  - `test_one_failing_page_does_not_stop_run`: 2 Ergebnisse, eines mit `error`, Lauf `completed`
  - `test_robots_blocked_page_is_not_opened`: `error == "Durch robots.txt gesperrt"`, `check` nicht aufgerufen
  - `test_only_three_runs_are_kept`: vierter Lauf entfernt Zeilen und Ordner des ersten
  - `test_cancelled_run_is_marked_cancelled`
  - `test_restart_marks_run_failed` über `mark_interrupted_jobs`
  - `test_deleting_site_removes_screenshots`; Löschen während eines Laufs → 409
  - `test_other_account_gets_404` für Lauf, Kandidaten und Screenshot
- [ ] **Step 2:** `pytest tests/test_cro_api.py -q` → FAIL.
- [ ] **Step 3: Umsetzen.** Jobart `cro_check`. robots.txt über `Fetcher` und `RobotsRules` wie `engine.robots_for`. `page_text` ist `Page.text`, auf 8.000 Zeichen gekürzt. Aufgeräumt wird erst nach einem abgeschlossenen Lauf.
- [ ] **Step 4:** `pytest tests/test_cro_api.py tests/test_api.py -q` → PASS. Danach auf einer leeren Test-DB `alembic upgrade head`, `alembic downgrade 0023`, `alembic upgrade head` ohne Fehler.
- [ ] **Step 5: Commit** `feat: run and store CRO page checks`

### Task 5: Prioritäten-Center

**Files:** Modify `backend/app/services/priority_center.py`; Test `backend/tests/test_priority_center.py`

**Interfaces – Consumes:** `CroRun`, `CroPageResult`

- [ ] **Step 1: Tests schreiben.** `test_cro_candidates_use_latest_completed_run`: ein Vorschlag pro Seite mit mindestens einem `issue`, höchstens 15, nichts aus älteren Läufen. `test_cro_without_visits_has_lowest_impact`: `impact == 1`. Der Schlüssel `cro:{sha256(url)[:16]}` bleibt über Läufe gleich, damit ausgeblendete Vorschläge bei gleichem Befund nicht wiederkommen.
- [ ] **Step 2:** `pytest tests/test_priority_center.py -q` → FAIL.
- [ ] **Step 3: Umsetzen** mit `kind="cro"`, `urgency="week"`, `confidence="derived"`, `effort="medium"`, `impact=_impact(visits or 0)`, Quelle „Conversion & Trust“ → `/conversion-trust`, `suggested_work.kind="content"`. `observed_at` ist `None`, das Laufdatum steht in der Beschreibung, weil `observed_at` in den Fingerabdruck eingeht. Als `evidence` nur die Befundtitel, keine Besuchszahl.
- [ ] **Step 4:** gleicher Befehl → PASS.
- [ ] **Step 5: Commit** `feat: suggest CRO findings in the priority center`

### Task 6: KI-Bewertung

**Files:** Modify `backend/app/integrations/ai.py`, `backend/app/api/integrations.py`; Test `backend/tests/test_cro_ai.py`

**Interfaces – Produces:** Aufgabe `cro_assessment` mit `needs="cro_page"`, im Profil `content`; `AITaskIn.cro_result_id: int | None = None`

- [ ] **Step 1: Tests schreiben.** `test_prompt_contains_page_text_and_findings_but_no_image`; `test_result_of_other_account_is_404`; `test_missing_result_id_is_400`; `test_works_after_crawl_was_deleted` (nur gespeicherte Werte); `test_page_instructions_stay_inside_data_fence` mit „Ignore previous instructions“ im Seitentext.
- [ ] **Step 2:** `pytest tests/test_cro_ai.py -q` → FAIL.
- [ ] **Step 3: Umsetzen.** Daten: `url, title, h1, first_view_text` (Handy), `page_text, ctas, findings`. Anweisung:

```text
Assess this landing page for a first-time visitor using only DATA. Answer under three headings: "In 5 Sekunden klar?" (what is offered, for whom, what to do next), "Offene Einwände" (questions the text leaves unanswered) and "Textvorschläge" (at most 3, each naming the text it replaces). Never invent prices, reviews, guarantees or figures: write [PRÜFEN: ...] where a fact is needed. You have not seen the layout or images; say so if it matters. Do not predict conversion rates or give a score.
```

- [ ] **Step 4:** `pytest tests/test_cro_ai.py tests/test_ai_jobs.py tests/test_ai_profiles.py -q` → PASS.
- [ ] **Step 5: Commit** `feat: add on-demand CRO text assessment`

### Task 7: Oberfläche

**Files:** Create `frontend/src/components/CroCheck.tsx`; Modify `frontend/src/pages/ConversionTrust.tsx`, `frontend/src/pages/ResearchQuality.tsx`, `frontend/src/lib/api.ts`; Test `frontend/src/test/croCheck.test.tsx`

**Interfaces – Consumes:** API aus Task 4; `useAiJob` mit `{task: "cro_assessment", site_id, cro_result_id}`

- [ ] **Step 1: Tests schreiben:**
  - ohne Browser: Startknopf gesperrt, Link zur Anleitung sichtbar
  - ohne Crawl: Link zu `/crawler`
  - Quelle, Kennzahl, Zeitraum und Warnungen sichtbar; bei `none` steht „Keine Besucherdaten“, nie `0`
  - 10 Seiten vorausgewählt; bei 25 sind weitere Kontrollkästchen gesperrt
  - Ergebnis zeigt Befunde beider Ansichten, `unknown` als „nicht prüfbar“, Heuristik-Hinweis und Seitenfehler
  - KI-Anfrage startet erst nach Klick
- [ ] **Step 2:** in PowerShell `npm test -- croCheck` → FAIL.
- [ ] **Step 3: Umsetzen** oberhalb der vorhandenen Handeinträge, mit Bausteinen aus `components/ui.tsx` und `AiJob.tsx`. Screenshots mit Anmeldung als Blob laden, mit Alternativtext, und Objekt-URLs beim Verlassen freigeben. „Als Maßnahme vorschlagen“ führt zu `/priorities`. `ResearchQuality` erhält einen Link zum Check.
- [ ] **Step 4:** `npm run typecheck` und `npm test` → PASS.
- [ ] **Step 5: Commit** `feat: add CRO check to conversion and trust page`

### Task 8: Doku und Gesamtprüfung

**Files:** Modify `docs/CONVERSION_TRUST.md`, `docs/FEATURES.md`, `docs/API.md`, `KNOWN_LIMITATIONS.md`, `CHANGELOG.md`

- [ ] **Step 1: Doku.** Grenzen nennen: Heuristiken, keine Conversions pro Seite, GA4 nicht mit echtem Konto verifiziert, Check braucht Playwright, KI sieht keine Screenshots. Aussagen „not examined“ in `CONVERSION_TRUST.md` anpassen.
- [ ] **Step 2: Alles prüfen.** `ruff check app tests`, `pytest -q`, `npm run typecheck`, `npm test`, `npm run build` → ohne Fehler. Backend-Tests in 3 Dateigruppen gleichzeitig ausführen, jede mit eigenem `SEO_DATA_DIR`, falls `conftest.py` es nicht schon trennt; Frontend-Prüfungen parallel dazu. Alle Tests müssen laufen; übersprungene Tests im Bericht nennen.
- [ ] **Step 3: Durchklicken** mit lokaler Testdatenbank und der Fixture-Website: Lauf starten, Screenshots ansehen, Befund im Prioritäten-Center bestätigen.
- [ ] **Step 4: Commit** `docs: document CRO page check`

Kein Push und kein Pull Request ohne ausdrücklichen Auftrag.
