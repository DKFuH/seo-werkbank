# Seitentyp-Hinweise (erste Ausbaustufe, #148)

Der **Seitenbericht** zeigt einen regelbasierten Seitentyp-Vorschlag, die verwendeten
URL-, JSON-LD- und Open-Graph-Signale und eine typbezogene redaktionelle Prüffrage.
Es werden ausschließlich vorhandene Crawl-Daten ausgewertet; weder Analytics noch KI
oder ein neuer Crawl sind erforderlich.

Konflikte und fehlende eindeutige Signale ergeben bewusst „Unbekannt“. Die URL-Regeln
nutzen exakte, ausgewählte DE/EN-Pfadsegmente. LocalBusiness-Markup alleine beweist
keine Standortseite. Die Markup-Angaben sind nicht unabhängige Bestätigungen.
Die Vorschläge sind keine verbindliche Suchintentions-Klassifikation.

Der neue Hinweis ist additiv im Detail-Endpunkt `GET /crawls/{crawl_id}/pages/{page_id}`.
Er verändert weder bestehende Audit-Scores noch Portfolio-Kohorten und deaktiviert
keine technischen Regeln. Im Seitenbericht kann der Typ für die exakte URL und das
Projekt manuell festgelegt oder wieder auf den automatischen Vorschlag zurückgesetzt
werden. Die aktuelle Zuordnung gilt auch beim Betrachten älterer und neuerer Crawls;
sie ist keine historische Momentaufnahme. Automatische Signalbelege bleiben sichtbar.
Der Intent-Abgleich verwendet die manuelle Zuordnung nur bei einer erfolgreichen,
nicht gesperrten HTML-Beobachtung im neuesten eigenen Crawl. Wettbewerber-Seiten
können nicht korrigiert werden. Für bestehende Installationen legt Migration 0025
eine neue Tabelle an; alte Daten und Scores bleiben unverändert.
Gemeinsame Portfolio-Klassifizierung und kontextabhängige Regelauswertung bleiben
Folgeschritte in #148.
