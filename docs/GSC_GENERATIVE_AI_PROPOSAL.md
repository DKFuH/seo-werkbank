# Vorschlag: Google Search Console – KI-Suchperformance

Status: Konzept, keine Implementierung. Ergänzt die manuellen Beobachtungen in [AI_VISIBILITY.md](AI_VISIBILITY.md).

## Ziel
Offizielle Google-Messdaten getrennt von manuellen KI-Erwähnungen und klassischen Suchdaten importieren und auswerten. Keine geschätzten Rankings oder erfundenen Daten.

## API-Vertrag
Vor Implementierung die aktuelle offizielle Search Analytics API-Dokumentation und Ankündigung vom 9. Dezember 2026 prüfen: https://developers.google.com/webmaster-tools/v1/searchanalytics/query . Insbesondere den angekündigten Scope `generativeAi`, unterstützte Suchtypen, Dimensionen, Property-Präfixe und historische Verfügbarkeit mit einem autorisierten Konto verifizieren. Gemäß Ankündigung sind Klicks, Impressionen und CTR nach Datum, URL, Land und Gerät vorgesehen, keine Query- oder Positionsdaten; AI Overviews und AI Mode nicht separat ausweisen. Historischer Start laut Ankündigung 2026-05-18; tatsächliche Verfügbarkeit je Property prüfen.

## P1 – Import und Dashboard
- Bestehende GSC-Authentifizierung und Site-Eigentümerschaft wiederverwenden; keine zusätzlichen Berechtigungen ohne Bedarf.
- Eigenständige Datenserie je Property, Scope, Suchtyp und Dimensionskombination. Eindeutige Schlüssel und idempotente Upserts; keine Vermischung mit Keyword-Rankings.
- Historischer Import in Tagesfenstern mit Paginierung, Quotenbeachtung, Retry/Backoff und fortsetzbarem Fortschritt. Täglicher Sync mit Überlappungsfenster für nachträgliche Korrekturen. Fehler und letzte erfolgreiche Synchronisierung sichtbar machen; fehlende Daten nicht als Null interpretieren.
- Dashboard im bestehenden Bereich KI-Sichtbarkeit: Zeitraum, Klicks, Impressionen, gewichtete CTR (Summe Klicks / Summe Impressionen), Zeitverlauf, URL-Tabelle, Vorperiodenvergleich. Separate Datenquelle und Datenstand kennzeichnen.
- Klassische Websuche und KI-Scope nicht addieren; Überschneidungen und unterschiedliche Aggregation beachten. Keine rechnerische Ableitung klassischer Suchwerte ohne bestätigte Vergleichbarkeit.

## P2 – Cluster und Plattformen
- URLs anhand vorhandener Projektregeln bzw. konfigurierbarer Pfadgruppen aggregieren; nicht zugeordnete URLs separat ausweisen.
- Verifizierte Plattform-Properties über die bestehende Property-Erkennung prüfen; angekündigten Präfix `sc-creator-profile:` vor Nutzung verifizieren. Plattformdaten getrennt von Website-Daten und nativer Social-Media-Analytics anzeigen.
- Multimodale Suche und Discover nur nach bestätigter API-Unterstützung als getrennte Datenserien aufnehmen.

## P3 – Chancen
- Veränderungen von KI-Impressionen, Klicks und CTR auf URL-/Cluster-Ebene als Hinweise kennzeichnen, Mindeststichprobe und Vergleichszeitraum berücksichtigen. Keine Aussagen zu einzelnen Prompts, Rankingpositionen oder kausalen Update-Effekten ableiten.

## Akzeptanzkriterien / Tests
- Bestehende GSC-Importe und manuelle Beobachtungen bleiben unverändert funktionsfähig.
- Mock-Tests für Request-Parameter, Paginierung, Retry, wiederholten Import, leere Antwort, fehlende Berechtigung und nicht unterstützten Scope.
- Tests für Mandantentrennung, eindeutige Schlüssel, gewichtete CTR, Null vs. fehlend, getrennte Datenserien und Export.
- Backend: pytest und Ruff; Frontend: Typecheck, Tests, Build. Autorisierter Live-Smoke-Test separat dokumentieren; keine Zugangsdaten committen.
- Dokumentation und bekannte Einschränkungen aktualisieren. Erst nach bestandenen Prüfungen produktiv deployen.
