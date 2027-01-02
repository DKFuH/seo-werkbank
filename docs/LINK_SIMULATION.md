# Interne Linksimulation (#144)

Unter **Interne Verlinkung → Linkchancen** lässt sich ein vorgeschlagener
Link explizit simulieren. Die Berechnung nutzt denselben internen PageRank
wie der bestehende Crawler, ohne den gespeicherten Crawl oder die Website
zu verändern. Die beiden ausgewählten Seiten müssen unterschiedliche,
indexierbare HTML-Seiten mit HTTP 200 aus demselben abgeschlossenen Crawl
sein. Bereits vorhandene Links (auch nofollow) werden abgelehnt.

Das Modell berechnet zunächst den erfassten Crawlgraphen und dann denselben
Graphen mit einer zusätzlichen Follow-Kante. Doppelte Kanten und Selbstlinks
werden ignoriert. Interne beobachtete Weiterleitungsziele und nofollow werden
wie in der vorhandenen Audit-Berechnung behandelt. Angezeigt werden die
Werte für Quelle, Ziel und bis zu fünf weitere veränderte URLs.

Limits: maximal 2.000 erfasste URLs und 30.000 interne Linkzeilen. Größere
Crawls werden ausdrücklich abgelehnt statt still mit einem Teilgraphen zu
rechnen. Ein abgeschlossener Crawl kann durch Crawl-Limits unvollständig
sein. Die Simulation ist keine Vorhersage von Google-Rankings, Traffic
oder Conversion. Keine Drittanbieter, keine Websiteänderung.

Der Reiter „Themenkandidaten“ verwendet die vorhandenen lexikalischen Gruppen
aus Title und H1 für genau den ausgewählten abgeschlossenen Crawl. Er zeigt bis
zu 20 Gruppen mit jeweils bis zu zehn Beispielseiten und prüft, ob ein Link
von jeder Beispielseite zur nach PageRank/Inlinks vorgeschlagenen zentralen
Seite im Crawl gespeichert ist. Auch nofollow zählt als beobachteter Link.
Die ersten 1.000 indexierbaren HTML-Seiten nach URL werden untersucht;
Übergrenzung wird angezeigt. Wortpaare beweisen keine semantischen Cluster,
ein nicht beobachteter Link keine tatsächliche Linklücke. Die Auswahl ist
redaktionell zu prüfen; bestehende Linkchancen zeigen zusätzlich echte Textstellen.
