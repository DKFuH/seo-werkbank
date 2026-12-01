# Vollständige Docker-Ausgabe: SEO-Werkbank + PostgreSQL + SearXNG

Eine zusätzliche, unabhängige Docker-Compose-Konfiguration startet die Anwendung
mit PostgreSQL und einer **internen** SearXNG-Metasuchinstanz. Die bestehenden
SQLite- und PostgreSQL-Compose-Dateien bleiben weiterhin erhalten.

## Voraussetzungen

Docker Engine oder Docker Desktop mit Compose v2; Python 3.11+ zum einmaligen
Einrichten und Starten. Der erste Start lädt Container-Images aus dem Internet.

## Schnellstart

```bash
git clone https://github.com/DKFuH/seo-werkbank.git
cd seo-werkbank
python scripts/full_stack.py up
```

Unter Windows gegebenenfalls `py -3 scripts/full_stack.py up` verwenden.

Das Skript erzeugt **nur fehlende** Zufallswerte für `POSTGRES_PASSWORD` und
`SEARXNG_SECRET` in der lokalen, ignorierten `.env`-Datei. Geheimnisse werden
nicht ausgegeben oder in Git gespeichert. Es überschreibt keine bestehenden
Passwörter. Ein bereits eingerichtetes PostgreSQL-Volume muss denselben
Datenbankbenutzer und dasselbe Passwort behalten.

Im Browser `http://localhost:8000` öffnen. Beim ersten Start das
Administratorkonto anlegen. Unter *Einstellungen → SERP-Anbieter* ist SearXNG
vorausgewählt, **solange noch keine SERP-Einstellungen gespeichert wurden**.
Danach können Benutzer andere Anbieter wählen oder die Suche deaktivieren.

## Betrieb

```bash
python scripts/full_stack.py ps
python scripts/full_stack.py logs
python scripts/full_stack.py down
```

`down` bewahrt alle Daten-Volumes. **NICHT** `down -v` ausführen, wenn
Daten erhalten bleiben sollen. Backups von `seo-postgres` und `seo-data`
regelmäßig prüfen; reine Container-Backups reichen nicht aus.

Alternativ: `python scripts/full_stack.py init` und danach
`docker compose -f docker-compose.full.yml up -d --build`.

Für eine Installation mit Overrides, abweichendem Projektnamen oder eigener Env-Datei
verwende dieselben Optionen bei jedem Launcher-Aufruf, zum Beispiel:

```bash
python scripts/full_stack.py config --project-name seo-vps -f deploy/local.override.yml --env-file deploy/local.env
python scripts/full_stack.py ps     --project-name seo-vps -f deploy/local.override.yml --env-file deploy/local.env
```

Wiederhole `-f` für mehrere Overrides in der gewünschten Reihenfolge. Relative Pfade
beziehen sich auf das Repository. `--env-file` wählt dieselbe Datei für die
Compose-Interpolation und die App-Umgebung aus. Die Standardinstallation nutzt weiter
das Projekt `seo-werkbank-full` und die `.env` im Repository. Die Optionen selbst führen
keine Migration zwischen Compose-Projekten durch.

### Integrität vorhandener Sicherungen prüfen

```bash
python scripts/full_stack.py backup-list --destination /pfad/zu/backups
python scripts/full_stack.py backup-verify 20261201T120000Z-1234abcd --destination /pfad/zu/backups
```

Diese Befehle lesen ein lokales, vertrauenswürdiges Backup-Verzeichnis. Sie starten keine
Container, schreiben keine Daten und geben keine Inhalte aus. `backup-list` liest nur
Manifeste. `backup-verify` vergleicht Dateigröße und SHA-256 aller darin registrierten
Dateien. Eine erfolgreiche Prüfung erkennt Übertragungs- oder Speicherfehler, bietet aber
keinen Echtheitsnachweis und ersetzt keinen isolierten Restore-Test.

Das Prüfwerkzeug erwartet pro Sicherung ein Unterverzeichnis mit UTC-Zeit und acht
Hex-Zeichen als ID, ein `manifest.json` mit `schema_version: 1` und passender `backup_id`.
Unter `artifacts` stehen `database.dump` und `app-data.tar.gz` sowie optional
`compose.tar.gz`, jeweils mit `size_bytes` und `sha256`. Dies ist das native Prüfformat.
Vorhandene Betreiber-Sicherungen mit anderem Layout werden nicht automatisch konvertiert.
App-Daten können Schlüssel enthalten. Das Sicherungsverzeichnis muss vertraulich bleiben.
Wiederherstellung und automatische Aufbewahrung sind separate Arbeitsschritte.

### PostgreSQL und App-Volume sichern

Plane ein Wartungsfenster, lass laufende Jobs abschließen und beende den App-Service
mit der tatsächlich verwendeten Compose-Konfiguration. PostgreSQL bleibt erreichbar.
Das Ziel muss existieren, außerhalb des Repositorys liegen und vertrauliche Dateien
aufnehmen dürfen. Für den Standardstack:

```bash
docker compose -f docker-compose.full.yml stop app
python scripts/full_stack.py backup --destination /pfad/zu/backups
docker compose -f docker-compose.full.yml start app
```

Gib bei Overrides für den Backup-Befehl denselben Projektnamen, dieselben Overrides und
dieselbe Env-Datei an wie beim Betrieb. Der Befehl erzeugt keine neuen Zugangsdaten und
ändert den Betriebszustand der Dienste nicht. Verhindere während der Sicherung manuelle
DB-Schreibzugriffe und parallele Wartungsvorgänge. Mit laufender App, externer Datenbank
oder einem anderen Datenpfad verweigert der Befehl die Sicherung.

Der Befehl prüft den PostgreSQL-Dumpkatalog, liest das vorhandene App-Volume über
einen isolierten Container und veröffentlicht beide Artefakte erst nach der
Integritätsprüfung. Der Backup-Ordner enthält Zugangsdaten, sofern diese in den
gesicherten App-Daten liegen. Hinterlege Compose-Dateien, Bind-Mount-Konfiguration,
Env-Datei und einen externen `SEO_MASTER_KEY` separat in einer geschützten Ablage.
Das Manifest enthält nur technische Kennungen und die Angabe, ob ein externer Master-Key
konfiguriert war. SQLite erfordert einen getrennten Sicherungsweg.

### Isolierten Restore testen

```bash
python scripts/full_stack.py restore 20261201T120000Z-1234abcd --destination /pfad/zu/backups \
  --target-project seo-restore-probe --env-file /geschuetzter/pfad/restore.env
```

Lege vorab eine vertrauliche Restore-Env-Datei mit eigenem `POSTGRES_PASSWORD` an.
Wenn die Quelle einen externen `SEO_MASTER_KEY` verwendet hat, muss die Datei auch
genau diesen Schlüssel enthalten. Bei einem im Volume gespeicherten Schlüssel wird
`SEO_MASTER_KEY` leer gelassen. Die beiden gesicherten Image-IDs müssen lokal verfügbar sein.

Restore akzeptiert ein unbenutztes Zielprojekt mit dem Präfix `seo-restore-`. Es prüft
die Prüfsummen und Archivstruktur, spielt PostgreSQL in eine neue Datenbank ein und
startet danach die App ohne freigegebene Ports, mit internem Netzwerk und ohne Scheduler.
Erfolg setzt einen gesunden App-Container voraus. Nutze `docker compose ls` und die
Docker-Projektlabels zur Zuordnung der Testressourcen. Nach Fehlern können Teile dieses
Zielprojekts zur Diagnose erhalten bleiben. Verwende für einen erneuten Test ein neues Ziel.
In-place-Restore und automatische Aufbewahrung sind weiterhin separate Schritte.

### Aufbewahrung vorab prüfen

```bash
python scripts/full_stack.py backup-prune --destination /pfad/zu/backups --days 14 --keep-min 3 --dry-run
```

Der Befehl gibt einen JSON-Plan aus. Nur Sicherungen mit bestandener Dateigrößen- und
SHA-256-Prüfung können als Kandidaten erscheinen. Kandidaten müssen älter als die
Altersgrenze sein. Die angegebene Mindestanzahl der neuesten geprüften Sicherungen
bleibt stets geschützt. Ungültige Sicherungen werden separat ausgewiesen und zählen
nicht zur Mindestanzahl. `backup-prune` unterstützt zunächst ausschließlich die Vorschau.

## Internes SearXNG

- JSON-Antwortformat für die SERP-Analyse ist in
  `deploy/searxng/settings.yml` aktiviert.
- Die URL `http://searxng:8080` gilt **innerhalb** des Compose-Netzwerks.
  Der Host kann diese Adresse im normalen Browser nicht auflösen.
- Die SearXNG-Instanz veröffentlicht **keinen Host-Port**. PostgreSQL ebenso nicht.
  Nur die SEO-Werkbank wird standardmäßig an 127.0.0.1:8000 veröffentlicht.
- Die SearXNG-Limiter-Funktion ist ausschließlich für diese abgeschottete
  Privatinstanz deaktiviert. Die Konfiguration darf **nicht unverändert als
  öffentlich erreichbare SearXNG-Instanz** betrieben werden.
- SearXNG verwendet externe Suchmaschinen. Einzelne Engines können
  CAPTCHA, Sperren, Verzögerungen oder unterschiedliche Resultate liefern.
  SearXNG ist **kein neutraler Google-Ranktracker**, keine Ahrefs-Datenbank und
  hat keine eingebauten Suchvolumen- oder Backlinkdaten.
- Das Image lässt sich über `SEARXNG_VERSION` in `.env` auf eine geprüfte
  feste Version pinnen. Der Standard `latest` muss für reproduzierbare
  produktive Updates bewusst durch eine getestete Version ersetzt werden.

## Sicherheit / Hosting

Veröffentliche die Instanz nicht ohne HTTPS-Reverse-Proxy,
Benutzerverwaltung, Netzwerk- und Backup-Konzept. Gib SearXNG und PostgreSQL
keine öffentlichen Ports. Die Anwendung speichert externe API-Tokens derzeit
in ihrer Anwendungsdatenbank ohne separate Feldverschlüsselung: Datenbankdateien
und Datenbank-Backups entsprechend schützen.

`SEO_BIND=0.0.0.0` ist nur hinter einem passend konfigurierten Reverse
Proxy vorgesehen. Datenbankzugriff bleibt im Docker-Netzwerk.

## Fehlersuche

1. `python scripts/full_stack.py ps` für Containerzustände.
2. `python scripts/full_stack.py logs` für Startprobleme.
3. Prüfe unter *Einstellungen → SERP-Anbieter*, ob ein bereits gespeicherter
   anderer Anbieter die Docker-Voreinstellung überschreibt.
4. Prüfe, dass Suchmaschinen SearXNG nicht blockieren. Die bloße HTTP-200-
   Antwort bedeutet **nicht**, dass alle Engines echte Treffer liefern.
5. Wenn eine bestehende `.env` ein schwaches Beispielpasswort enthält,
   wird der Start absichtlich verweigert. Bei vorhandenen Datenbank-Volumes
   Passwörter nicht blind austauschen.
