# Suchintention und Seitentyp (#145)

Die bestehenden Ranktracker- und Suchanfragen-Ansichten ergänzen die
gespeicherte (oder regelbasierte) Suchintention um einen Prüfhinweis zum
Seitentyp der URL mit den meisten gemeldeten GSC-Impressionen im ausgewählten
Zeitraum. Die Daten stammen aus bereits gespeicherten Query-URL-Paaren; der
Seitentyp aus einem exakten URL-Treffer des neuesten abgeschlossenen eigenen
Crawls (keine Wettbewerber). Crawl-Datum und Signalbelege sind im API-Wert
enthalten. Ein späterer Crawl kann von der historischen Ranking-Situation
abweichen. Kein automatischer Abruf von DataForSEO oder Analytics.

Nur geräteübergreifende Ansicht, weil die aktuelle URL-Zuordnung keine
gerätespezifischen Query-URL-Paare nutzt. Maximal 1.000 eindeutige URLs pro
Antwort in 200er-Batches; weitere bleiben unbekannt. Fehlende Crawl-Treffer,
fehlende aktuelle Impressionen, unbekannte/mehrdeutige Intentionen und
nicht eindeutig bewertbare Kombinationen werden nicht als Fehler markiert.
Ein informativer Suchbegriff zu einer Produktseite oder ein transaktionaler
Suchbegriff zu einem Artikel ergibt einen manuellen Prüfhinweis, keine
nachgewiesene Fehlzuordnung. Kein neuer SEO-Score, keine Conversion-Prognose.

Teil von #145. Weitere Arbeiten: Kannibalisierung mit mehreren beobachteten
URLs im URL-Portfolio/Prioritäten-Center und Bing. Die bestehende GSC-Ansicht
„URL-Überschneidung“ zeigt Suchintention und Seitentyp-Prüfhinweise für jede
angezeigte URL; mehrere URLs belegen keine schädliche Kannibalisierung. Eine manuelle Seitentypzuordnung
wird im Abgleich als solche gekennzeichnet und gilt für die exakte Projekt-URL.
