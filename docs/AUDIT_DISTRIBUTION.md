# Audit-Befundverteilung im Prioritäten-Center (#147)

Die vorhandenen Audit-Maßnahmen bleiben nach Regel und Crawl gruppiert.
Die Zahl der Befunde, eindeutigen betroffenen Seiten-URLs und websiteweiten
Befunde wird getrennt ausgegeben. Für gruppierte Befunde mit mehreren URLs
werden maximal 500 lexikographisch sortierte, unterschiedliche Seiten-URLs
aus demselben Crawl und derselben Regel/Schwere ausgewertet. Angezeigt werden
die fünf häufigsten ersten Verzeichnisse in dieser Stichprobe; Coverage wird
mit Stichprobenumfang und Gesamtanzahl offengelegt. Root-Dateien und Seiten
ohne Verzeichnis werden in / zusammengefasst.

Eine Pfadhäufung ist ein Prüfhinweis, kein Nachweis eines gemeinsamen
Templates oder einer Ursache. Die Detailansicht des vorhandenen Audits behält
alle Befunde, die Prioritäten und Maßnahmen-IDs bleiben unverändert. Es werden
keine Maßnahmen automatisch angelegt oder geschlossen. Aufwand und Abhängigkeiten
können manuell dokumentiert werden; gesicherte Regelausführung bleibt in #147 offen.

Bei einer offenen, aus einer Audit-Regel bestätigten Maßnahme zeigt „In Arbeit“
die Befundzahl derselben Regel im Ursprungscrawl und im jüngsten abgeschlossenen
eigenen Crawl, sofern dieser nach Erstellung der Maßnahme gestartet wurde.
Unterschiedliche oder fehlende Einstellungen und Bewertungsmodelle werden getrennt
markiert. Leere oder fehlende Konfigurationen gelten als unbekannt, nicht als gleich.
Gezählt werden alle Befunde
der Regel, nicht dieselben URLs. Crawl-Abdeckung und Regelversion können sich
ändern; ein Rückgang oder null Befunde belegt keine Behebung. Es werden keine
Maßnahmen automatisch geschlossen. Wettbewerber-Crawls werden ausgeschlossen.

Auf Wunsch vergleicht die URL-Nachprüfung bis zu 500 ursprüngliche Seiten-URLs
derselben Regel mit dem letzten später begonnenen abgeschlossenen eigenen Crawl.
Erneut gemeldete Befunde, erfolgreiche HTML-Abrufe ohne erneute Meldung und nicht
auswertbare URLs werden getrennt gezählt; die ersten 20 URLs sind sichtbar.
Websiteweite Befunde sind ausgeschlossen. Fehlende, gesperrte oder fehlgeschlagene
Seiten gelten als unbekannt. Eine fehlende Meldung belegt keine Behebung: Regeln,
Crawl-Einstellungen und Abdeckung können abweichen. Die Maßnahme bleibt unverändert.
Für die Regeln „Title fehlt“, „Meta-Description fehlt“ und „H1 fehlt“ zeigt
die Nachprüfung zusätzlich, ob der betreffende gespeicherte Wert im späteren
Crawl nicht leer ist oder nicht erfasst wurde. Dafür muss genau eine erfolgreiche,
indexierbare HTML-Beobachtung mit ausdrücklich ungekürzter Antwort vorliegen;
fehlende Angaben, doppelte URLs und gekürzte Antworten bleiben unbekannt. Die
Abfrage verarbeitet höchstens 1.000 Zeilen je 200 geprüfte URLs. Dieser Direktbeleg
bestätigt weder Regelausführung noch Behebung oder Suchmaschinenindexierung.

Falls ein weiterer abgeschlossener eigener Crawl nach Maßnahmenanlage und vor
Beginn des aktuellen Crawls liegt und alle drei dokumentierten Einstellungen sowie
Bewertungsmodell-Versionen übereinstimmen,
markiert der Vergleich ursprünglich betroffene URLs, für die die Regel im
Zwischencrawl nicht und im aktuellen Crawl wieder gemeldet wurde. Dafür muss
der Zwischencrawl eine erfolgreiche, indexierbare und nicht gekürzte HTML-Seite
enthalten. Eine fehlende Meldung beweist nicht, dass die Regel ausgeführt wurde;
Regelversionen werden nicht gespeichert; gleiche Bewertungsmodell-Versionen belegen
keine unveränderte Regelausführung. Der Hinweis ist keine gesicherte Regression.

