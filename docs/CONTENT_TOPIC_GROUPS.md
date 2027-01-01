# Themenarchitektur in Content Intelligence (#143)

Der Reiter Themenarchitektur nutzt ausschließlich den zuletzt abgeschlossenen
eigenen Crawl; Search Console, KI, Analytics und Wettbewerber sind nicht
erforderlich. Die ersten 1.000 indexierbaren HTML-URLs mit HTTP 200 werden
nach URL sortiert ausgewertet. Das Tool zeigt die Anzahl untersuchter
URLs, die Anzahl mit verwendbaren Wortpaaren, Übergrenzung und Gruppenanzahl.

Wiederkehrende Wortpaare werden getrennt aus Title und H1 mit der vorhandenen
DE/EN-Textlogik extrahiert, ohne Wortpaare zwischen den Feldern zu erfinden.
Mehrfach auftretende identische URLs werden nur einmal gezählt. Wortpaare aus
mindestens zwei Seiten werden als lexikalische Gruppenkandidaten dargestellt.
Bei mindestens fünf Beobachtungen werden Begriffe, die in mindestens 60 % der
Seiten mit Wortpaaren auftreten, als zu breit ausgeblendet. Die ersten 30
Gruppen (API bis 100) und bis zu zehn tatsächliche Beispielseiten werden
angezeigt. Der Kandidat für eine mögliche zentrale Seite ergibt sich aus
internem PageRank und Inlinks; keine bestätigte Pillar-Page.

Die Auswertung ermittelt keine semantische Vollständigkeit, Nachfrage,
Rankings, Kannibalisierung, fehlende Fragen oder Qualitätswerte.
Ergänzend zeigt sie bis zu 20 als Frage erkannte Titel und H1 aus denselben
Seiten mit bis zu zehn URL-/Feldbelegen je Formulierung. Die einfache DE/EN-
Erkennung kann Fehler machen; die Formulierungen belegen weder tatsächliche
Suchanfragen noch fehlende Fragen. Weitere Überschriften bleiben unberücksichtigt.
Außerdem zeigt die Auswertung höchstens 20 Titelpaare der ersten 1.000 Seiten,
deren erste 30 Inhaltswörter mindestens drei gemeinsame Wörter und eine
Jaccard-Übereinstimmung von mindestens 80 % haben. Die Begriffe werden mit der
vorhandenen DE/EN-Stoppwortliste gefiltert, aber nicht semantisch interpretiert.
Gleiche Titel können unterschiedliche Inhalte haben; die Liste ist eine
redaktionelle Prüfspur, keine Feststellung doppelter Inhalte oder Empfehlung zum Löschen.
Der Themenarchitektur-Reiter zeigt zusätzlich die bereits vorhandenen manuellen
oder importierten Research-Themenkarten und Fragen. Der Wortabgleich nutzt bis zu
3.000 indexierbare Crawl-Seiten in URL-Reihenfolge und bis zu 300 Themenkarten;
je Attribut werden maximal fünf Quellseiten gezeigt und weitere Treffer markiert.
Ein fehlender Worttreffer belegt keine Inhaltslücke. Im Reiter sind die ersten
20 Katalogeinträge sowie zehn Fragenthemen mit jeweils fünf Fragen sichtbar;
die vollständigen Einträge werden im Research-Bereich gepflegt.
Weitere Ausbaustufen in #143: dokumentierte Themenkataloge, semantische
Zusammenhänge, Content-Konsolidierung, Briefings und sprachgerechte Lesbarkeit.
