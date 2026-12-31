# Verzeichnisqualität und KI-Quellenstabilität

Keine eigene Seite: Die Verzeichnisbewertung steht unter **Maßnahmen → Lokale Nachweise**, die wiederkehrenden KI-Quellen unter **KI & Wettbewerb → KI-Erwähnungen**.

- Verzeichnisbewertungen über **Content → SEO-Research → Verzeichnisqualität** erfassen (Name, URL, Relevanz 0–3, redaktioneller Wert 0–3, optional echte Kosten, Referral-Besuche und Quellenhinweis). Vergleich mit vorhandenen Verzeichniseinträgen/Backlinks. Kein Domain-Authority-, Linkkraft- oder SEO-Wirkungs-Score. Kosten pro Referral werden nur aus explizit gelieferten Zahlen berechnet.
- KI-Zitationsstabilität gruppiert tatsächlich dokumentierte Beobachtungen nach Plattform und **derselben normalisierten Testfrage**. Wiederholte Zitations-URL an verschiedenen dokumentierten Tagen wird als wiederholt markiert; dieselbe Antwort mehrfach am selben Tag zählt nicht als zusätzliche zeitliche Stabilität. Quelle sind die bestehenden, manuell erfassten AI-Visibility- und GEO-Sample-Daten.
- Keine automatische Plattformabfrage, keine verifizierten KI-Suchergebnisse, kein KI-Traffic-Marktanteil. Für echte Schwankungsanalysen sind identische Prompts über mehrere Zeitpunkte erforderlich.
- Eigentumsprüfung sämtlicher Daten über die ausgewählte Website; keine Änderungen an Verzeichnisprofilen.

## Schritt-für-Schritt-Anleitungen

### Verzeichnisqualität

1. **Content → SEO-Research** öffnen und unter **Funktion** die Kategorie **Verzeichnisqualität** wählen.
2. **Titel**, Verzeichnisname, vollständige Listing-URL und eigene Werte von **0 bis 3** für **Relevanz** und **redaktionellen Nutzwert** eintragen.
3. Optional echte, belegbare Kosten und Referral-Besuche sowie Quellennotiz ergänzen.
4. **Eintrag speichern** und **Maßnahmen → Lokale Nachweise** öffnen.
5. In der Karte **„Branchenverzeichnisse bewerten“** die eigenen Werte und vorhandene, ggf. nur importierte Backlink-/Citation-Nachweise vergleichen. Niemand kann daraus automatisch eine Google-Rankingwirkung ableiten.

### Wiederkehrende KI-Quellen

1. **KI & Wettbewerb → KI-Erwähnungen** öffnen, Plattform und **tatsächlich gestellten Prompt** dokumentieren.
2. Nur tatsächlich angegebene Quellen-URLs erfassen.
3. Dieselbe Frage auf derselben Plattform **an einem anderen Datum** erneut stellen und dokumentieren.
4. Die Karte **„Wiederkehrende KI-Quellen“** ansehen: Zitiertage zählen über **verschiedene Tage**, nicht über mehrfach eingetragene Stichproben am selben Tag.

Mehr Details: [Benutzerhandbuch, Kapitel 10.4 und 13.5](BENUTZERHANDBUCH.md).

## Backlinks und redaktionelle Quellenreferenzen

Unter **KI & Wettbewerb → Backlinks** erfasst **Backlink eintragen** eine Quellseite mit optionalem Ziel und Ankertext. Über **Bearbeiten** lassen sich auch importierte Einträge korrigieren. Für eine Nennung ohne Link wählst du **Unverlinkte Markennennung**. Die Erkennung verwendet den Namen des Website-Projekts als Suchbegriff.

**Links prüfen** untersucht die aktuell abrufbare HTML-Fassung der Quellseiten. Die Werkbank speichert je Ziel die Fundstellen mit Ankertext und vollständigen `rel`-Attributen. Platzierung und Quellenabschnitt sind regelbasiert. Kategorie, redaktionelle Verwendung und Entstehung lassen sich manuell bewerten. Domain Rating wird mit dem Namen des Drittanbieters eingetragen. Beim CSV-Import in der Oberfläche startet die Prüfung für bis zu 300 neu importierte Quellseiten-Einträge. Die optionale Relevanzschätzung nutzt in einer Prüfung bis zu 20 Einträge mit dem konfigurierten Ollama-Modell.

Die **Quellenanalyse** zählt Fundstellen, eindeutige Quellseiten und Domains. Zwei Vorkommen im selben Artikel zählen als zwei Fundstellen, eine Quellseite und eine Domain. Organische Referenzdomains setzen die manuelle Bestätigung von Quellenreferenz und organischer Entstehung voraus. Die Auswertung pro Zielseite macht sichtbar, welche Ratgeber als Quelle verwendet werden.

Die beiden Profile nutzen interne Kriteriengewichte:

| Profil | Kriterien |
| --- | --- |
| Technisches Linkprofil | Domain Rating 20 %, Linkattribute 25 %, Themenrelevanz 25 %, Platzierung 20 %, Indexierungshinweis 10 % |
| Redaktionelles Quellenprofil | Redaktionelle Einbindung 30 %, Themenrelevanz 25 %, Quellenabschnitt 20 %, Markennennung 15 %, organische Entstehung 10 % |

Ab 60 % abgedecktem Kriteriengewicht normiert die Werkbank die bekannten Kriterien auf 100 Punkte und zeigt die Abdeckung an. Die Punkte eignen sich für die interne Priorisierung. Die Beobachtungen beziehen sich auf die erfassten Quellseiten.
