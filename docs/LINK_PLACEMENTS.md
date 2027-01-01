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
