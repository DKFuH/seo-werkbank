# Link-Bereiche im Seitenbericht (#144)

Neue Crawls erfassen den HTML-Bereich eines Links als Hinweis: Navigation,
Header, Footer, Seitenleiste, Inhalt, Quellen, Kommentar oder unbekannt.
Die Einstufung beruht auf HTML-Elementen und vorhandenen einfachen
Quellen-/Kommentarheuristiken; CSS und die tatsächliche visuelle Position
werden nicht geprüft. Nicht semantisch markierte Bereiche können unbekannt
oder falsch eingeordnet sein.

Treten derselbe Ziel-Link und Ankertext mehrfach in verschiedenen Bereichen
derselben Seite auf, bleiben alle erkannten Bereiche sichtbar. Es bleibt bei
einem Graph-Eintrag wie bisher; PageRank, Inlink-Zahlen und bestehende Scores
ändern sich dadurch nicht. Crawls vor Migration 0026 zeigen „Nicht erfasst“;
sie werden nicht nachträglich eingestuft. Ein neuer Crawl ist erforderlich.

Unter „Schwache Seiten“ zählt die Übersicht für bis zu 50 angezeigte Seiten
die unterschiedlichen Quellseiten je beobachtetem Bereich. Eine Quellseite
kann in mehreren Bereichen zählen; die Zahlen dürfen daher nicht addiert werden.
Es werden höchstens die ersten 10.000 gespeicherten internen Linkeinträge zu
diesen Zielen nach Link-ID ausgewertet; die Oberfläche markiert eine gekürzte
Stichprobe. „Unbekannt“ ist ein erfasster, nicht zuordenbarer Bereich;
„nicht erfasst“ bezeichnet ältere Linkeinträge ohne Bereichsdaten. Die Zahlen
ändern weder die Graphberechnung noch die bestehenden Inlink-Werte.
