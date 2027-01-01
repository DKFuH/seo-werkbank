# Funktionaler Browser-Smoke-Test (#152)

Der CI-Job `demo-capture` startet eine disposable Testinstallation, baut
das tatsächliche React-Frontend und startet Chromium. Vor den bisherigen
Screenshots prüft `scripts/check_core_workflows.py` einen mobilen Arbeitsablauf
bei 390 × 844 Pixeln: Login, Crawl einer lokalen HTTP-Testwebsite über die
Oberfläche, bestätigter Jobabschluss, ein bekannter HTTP-404, URL-Tabelle
und Seitenbericht mit Speichern, Neuladen und Zurücksetzen des Seitentyps,
Audit, interne Verlinkung, Maßnahmenbestätigung und
Persistenz der SEO-Maßnahme. JavaScript-Seitenfehler führen zum Testfehler.

Die Testwebsite und das Projekt sind nur temporär. Loopback-Zugriff wird
ausschließlich im isolierten CI-Job aktiviert. Keine externen Provider,
keine Produktionsdaten, keine Änderung der Standard-Sicherheitskonfiguration.

Dies ist ein erster funktionaler UI-Test, keine vollständige Browser-
oder Live-Provider-Abnahme. Die zusätzlichen Intelligence-PRs müssen nach
Integration durch eigene fachliche API-/UI-Regressionstests ergänzt werden.
