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
konfiguriert war. Bei einem lokalen Schlüssel prüft der Backup-Befehl vor dem Datenbank-Dump,
ob die Schlüsseldatei im Volume vorhanden und nicht leer ist. Der Restore prüft diese Datei
im Archiv, bevor er Container startet. SQLite erfordert einen getrennten Sicherungsweg.

### Wartungsstatus im Browser anzeigen

Erzeuge den Status vor dem Start des Full-Stacks. Bei laufender Installation aktualisiert der Befehl
die Datei im bereits eingebundenen Verzeichnis atomar.

```bash
python scripts/maintenance_status.py
python scripts/maintenance_status.py --inspect-compose --backup-dir /pfad/zu/backups --backup-id BACKUP_ID
```

In der App lesen Administratoren den Status unter **System & Wartung**. Das eingebundene
Verzeichnis enthält ausschließlich den Status. Die Datei enthält ausschließlich freigegebene
Metadaten und ist für die unprivilegierte App lesbar. Speichere dort keine Sicherungen oder
Schlüssel. Eine erfolgreiche SHA-256-Prüfung bestätigt die Integrität der Dateien.
Nach erfolgreichem isoliertem Restore speichert der Host für das Quellprojekt
den Testzeitpunkt und die getestete Backup-ID im Backup-Verzeichnis. Der nächste
Status-Export mit einer Backup-ID desselben Projekts zeigt beide Werte an.
Bei einem schreibgeschützten Backup-Ziel bleibt der Restore möglich und der
Host meldet, dass er die Bestätigung nicht speichern konnte.

### Docker direkt aus der Wartungsseite steuern

Starte den optionalen Host-Dienst mit demselben Checkout, Docker-Kontext, Compose-Projekt,
denselben Overrides und derselben Env-Datei wie den Full-Stack. Der Webcontainer gibt
Wartungsaufträge über ein eigenes Verzeichnis an den Dienst weiter. Der Docker-Socket
und das private Backup-Verzeichnis bleiben beim Host. Die Browser-Aktionen stehen
Anwendungsadministratoren zur Verfügung.

Lege `data/maintenance-requests` an. Unter Linux muss das Verzeichnis für den
Host-Dienstbenutzer und die Gruppe des App-Containers (GID 1000) beschreibbar sein,
zum Beispiel mit Verzeichnismodus `0770` und dem Host-Dienstbenutzer als Eigentümer.
Lege auch `data/maintenance-status` an und gib dem Host-Dienst Schreibrechte.
Die App liest den Status über den vorhandenen Read-only-Mount. Die Verzeichnisse
bleiben getrennt. Prüfe bei Docker Desktop die Schreibfreigabe des Request-Verzeichnisses.

```bash
python scripts/full_stack.py up -f docker-compose.maintenance.yml
python scripts/maintenance_worker.py -f docker-compose.maintenance.yml --backup-dir /pfad/zu/backups
```

Der zweite Befehl läuft dauerhaft auf dem Host, etwa unter einem Dienstmanager.
Füge bei angepasster Installation dieselben Optionen `-p`, `-f` und `--env-file`
hinzu. Der Host-Dienst muss auf das private Backup-Verzeichnis außerhalb des
Checkouts zugreifen können. Richte diesen Zugang nur ein, wenn die App-Administratoren
die freigegebenen Wartungsaufgaben übernehmen dürfen.

Die Seite bietet Statusprüfung, Update-Suche, Backup, Integritätsprüfung,
App-Neustart und den aufgezeichneten Wiederherstellungsplan. Mit der Host-Option
`--enable-updates` werden Installation und Wiederaufnahme von Updates freigegeben.

Der laufende Host-Dienst prüft beim Start und danach etwa alle 24 Stunden den
`main`-Commit des konfigurierten GitHub-Origin und vergleicht ihn mit dem
laufenden App-Image. Das Ergebnis und der Prüfzeitpunkt stehen auf der
Wartungsseite; ohne bekannten laufenden Commit bleibt die Verfügbarkeit offen.
Die Prüfung benötigt Netzwerkzugang und findet nur statt, solange der Dienst läuft.
Sie prüft Commits, keine veröffentlichten Versionsnummern. Sie installiert nichts.

**Update installieren** prüft Git und den laufenden Stack, erstellt ein frisches
Backup und prüft dessen Integrität und Zuordnung zum laufenden App-Image. Für
die Installation brauchst du keine Backup-ID. Der Dienst sichert das bisherige
Image, übernimmt den geprüften Ziel-Commit und baut das neue App-Image.
Ein Backup aus dem Browser hält die App an und startet sie anschließend wieder.
Laufende Jobs werden beim Anhalten unterbrochen. Während des Builds läuft die
App auf dem bisherigen Image. Nach der Bereitstellung prüft der Dienst Image-ID,
Healthcheck und Datenbankverbindung. Die Seite zeigt die Phasen und nach Erfolg
den laufenden Commit. Der Wartungsdienst lädt anschließend seinen aktualisierten
Code automatisch und behält dabei seine Startoptionen.

Verwende für lokale Sicherungskopien von Compose- oder Env-Dateien ein geschütztes
Verzeichnis außerhalb des Git-Checkouts. Auch unversionierte Dateien im Checkout
blockieren die Update-Vorprüfung. Wenn ein Update nach dem Sichern des bisherigen
Images fehlschlägt, zeigt die Seite die Fehlerphase. Mit **Update fortsetzen**
prüft der Host den aufgezeichneten Ziel-Commit und das ursprüngliche Backup erneut.
**Wiederherstellungsdaten anzeigen** liefert Backup-ID und bisheriges Image für
den Wiederherstellungsplan. Bleibt die App nach der Bereitstellung unerreichbar,
nutze den hostseitigen [Update- und Wiederherstellungsplan](#sicheren-update-plan-prüfen).
Ein Image-Rollback setzt die Prüfung der Schema- und Konfigurationskompatibilität
voraus. Der isolierte Restore ist als eigener Host-Ablauf verfügbar.

### Geplante Wartung hinter Nginx anzeigen

Lege auf dem Host das Verzeichnis `/var/lib/seo-werkbank/maintenance-page` an.
Der Benutzer des Wartungsdienstes braucht Schreibrechte. Nginx braucht Lese- und
Suchrechte. Verwende ein eigenes Verzeichnis für die öffentlich ausgelieferte
Wartungsseite. Erweitere den bestehenden Startbefehl des Wartungsdienstes um
`--proxy-maintenance-dir /var/lib/seo-werkbank/maintenance-page`.

Binde im **bestehenden Nginx-HTTPS-Virtual-Host** die beiden Snippets ein. Setze
den absoluten Checkout-Pfad entsprechend deiner Installation und ergänze die
Location-Datei in jedem Location-Block, der Anfragen an die App weiterleitet.
Behalte den vorhandenen Upstream, TLS und die Proxy-Header bei.

```nginx
# Im bestehenden server-Block
include /opt/seo-werkbank/deploy/nginx/maintenance-server.conf;

# Im bestehenden location-Block für den App-Upstream
include /opt/seo-werkbank/deploy/nginx/maintenance-location.conf;
```

Prüfe die Nginx-Konfiguration mit `nginx -t`, bevor du sie neu lädst. Die
Snippets verwenden Nginx-Dateiprüfung, interne Fehlerseiten und
`add_header ... always` für die 503-Antwort.
[Nginx-Fehlerseiten](https://nginx.org/en/docs/http/ngx_http_core_module.html#error_page)
[Nginx-Antwortheader](https://nginx.org/en/docs/http/ngx_http_headers_module.html#add_header)

Der Wartungsdienst veröffentlicht die Seite vor dem Anhalten oder Ersetzen
der App. Bei Updates beginnt die Unterbrechung erst nach dem erfolgreichen
Build. Neue Anfragen in dieser Phase erhalten HTTP 503 mit `Retry-After: 15`.
Die statische Seite lädt sich alle 15 Sekunden neu. Sobald Container-Healthcheck
und Datenbankverbindung bestätigt sind, nimmt Nginx den normalen Betrieb wieder
auf. Schlägt der Wiederanlauf fehl, erscheint ein Fehlertext. Der laufende
Wartungsdienst prüft die App in diesem Fall weiter. Ein Upstream-Ausfall ohne
Wartungsseite bleibt am üblichen Nginx-Fehlercode erkennbar.

Wird der Wartungsdienst hart beendet, startet die Gesundheitsprüfung beim
nächsten regulären Dienststart wieder. Bleibt dabei eine Wartungssperre bestehen,
prüfe den Host und die laufenden Wartungsprozesse nach dem Abschnitt zum
Update-Wiederanlauf.

`--inspect-compose` erfasst im ausgewählten Compose-Projekt App, PostgreSQL und SearXNG.
Die Oberfläche zeigt den ausgecheckten Commit, das tatsächlich laufende App-Image, die Startzeit
und den letzten Docker-Healthcheck. Der Container-Commit ist verfügbar, wenn das Image das
OCI-Label `org.opencontainers.image.revision` trägt. Bei einem Dienst ohne Docker-Healthcheck
meldet die Ansicht nur, ob der Container läuft. Die Option führt lokale Abfragen aus.
Für eine abweichende Installation gib dieselben Optionen `--project-name`, `--env-file`
und `-f` wie beim Start an und setze `--status-dir` auf das für diese Installation
eingebundene Verzeichnis. Verwende pro Installation ein eigenes Verzeichnis.

Mit `--check-update` fragt das Skript zusätzlich den `main`-Stand des konfigurierten
GitHub-Remotes `origin` ab. Der Browser löst diese Abfrage nicht aus. Kombiniere
`--check-update` mit `--inspect-compose`, damit der Vergleich den laufenden App-Stand verwenden kann.
Bei fehlendem Revisionsnachweis zeigt die Oberfläche den ermittelten Commit am Update-Kanal
und lässt die Update-Verfügbarkeit offen.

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

### Sicheren Update-Plan prüfen

```bash
python scripts/full_stack.py check-update
python scripts/full_stack.py update --dry-run
python scripts/full_stack.py rollback --plan
```

`check-update` liest den Stand von `origin/main` und vergleicht ihn mit HEAD und dem
zuletzt aufgezeichneten Deployment. `update --dry-run` zeigt zusätzlich einen schmutzigen
Arbeitsbaum an. Beide lesen den Remote-Stand via `git ls-remote`, ohne lokale Git-Referenzen,
Container oder Daten zu verändern. Ein Update über die CLI verlangt eine prüfbare Backup-ID
für dasselbe Compose-Projekt und dasselbe bisherige App-Image sowie einen sauberen Arbeitsbaum:

```bash
python scripts/full_stack.py update --backup-id 20261201T120000Z-1234abcd \
  --destination /pfad/zu/backups
```

Gib bei Backup und Update denselben Projektnamen, dieselben Compose-Overrides und dieselbe
Env-Datei an. Der Update-Lauf erstellt nur den App-Service neu und prüft das tatsächlich
laufende Image, den Container-Healthcheck und die Datenbankverbindung. Bei einer Unterbrechung
kannst du `update --resume --destination /pfad/zu/backups` mit denselben Compose-Optionen
aufrufen. Der gespeicherte Ziel-Commit und das Backup müssen weiterhin gültig sein.
`rollback --plan -p PROJEKT` zeigt die Image-ID vor dem Update und den lokalen
Tag `seo-werkbank-recovery:<Image-ID>`. Belasse diesen Tag, solange ein Backup
das Image für einen Restore benötigt. Ein Datenbank-Rollback ist ein eigener,
manueller Wiederherstellungsschritt.

Backup, Restore und Update teilen sich eine Sperre in `data/maintenance.lock`. Nach einem
hart beendeten Prozess kann sie bestehen bleiben. Prüfe in diesem Fall zuerst, dass keine
Wartung mehr läuft, und entferne erst dann die Sperrdatei.

Der Lauf verwendet ausschließlich `origin` mit `main`, führt einen Fast-Forward durch,
baut das App-Image und ersetzt nur den App-Service. Ein Phasenstand wird in
`data/deployment-state.json` gespeichert. Bei Build-, Deploy- oder Healthcheckfehlern
nimmt die Anwendung den aktuellen Fehlerstatus an und ersetzt keine Datenbank.
`rollback --plan` zeigt einen Wiederherstellungsplan, führt aber keinen automatischen
DB- oder Image-Rollback aus. Dieser muss nach Prüfung von Schema- und
Konfigurationskompatibilität manuell bestätigt werden.

### Backup-Aufbewahrung prüfen und anwenden

```bash
python scripts/full_stack.py backup-prune --destination /pfad/zu/backups -p seo-werkbank-full --days 14 --keep-min 3 --dry-run
python scripts/full_stack.py backup-prune --destination /pfad/zu/backups -p seo-werkbank-full --days 14 --keep-min 3 --apply
```

Der projektbezogene Dry-Run zeigt dieselben Auswahlkriterien wie `--apply`. Beide
geben JSON aus und teilen sich die Wartungssperre mit Backup, Restore und Update.
Nur vollständig geprüfte Sicherungen des angegebenen Projekts kommen infrage. Die neuesten
geprüften Sicherungen bis zur Mindestanzahl, der im Deployment-Status hinterlegte
Recovery-Punkt und Sicherungen innerhalb der Altersgrenze bleiben erhalten.
Fremde, nicht zuordenbare und ungeprüfte Sicherungen zählen nicht zur Mindestanzahl.
Der bisherige projektübergreifende Dry-Run ohne `-p` bleibt für die Bestandsübersicht verfügbar.

`--apply` prüft jeden Kandidaten vor der Entfernung erneut und benennt dessen Verzeichnis
zuerst atomar in `.pruning-BACKUP_ID` um. Bei einem Abbruch bleiben dort gegebenenfalls
Restdateien liegen. Der nächste Lauf führt diese Verzeichnisse unter `previously_interrupted`
auf. Prüfe sie im Wartungsfenster vor einer manuellen Bereinigung. Ein aktueller
Löschfehler erscheint unter `failed` und liefert Exit-Code 2. Verwende ein privates
Zielverzeichnis und für ein gemeinsam genutztes Ziel denselben Wartungs-Checkout.

### Zeitplanung und Wiederherstellungsziele

Plane die Sicherung so häufig, wie es der maximal tolerierbare Datenverlust (RPO)
erfordert. Bei einem täglichen Lauf kann der letzte gültige Stand bereits 24 Stunden
alt sein, nach einem fehlgeschlagenen Lauf auch länger. Miss die Wiederherstellungszeit
(RTO) mit einem isolierten Restore, einschließlich Beschaffung der Images und Schlüssel
sowie Datenprüfung. Die Aufbewahrung ersetzt weder den Restore-Test noch eine separat
geschützte, verschlüsselte Kopie.

Unter Linux kann ein systemd-Timer die projektbezogene Aufbewahrung starten. Verwende
die tatsächlichen absoluten Pfade und einen Dienstbenutzer mit Zugriff auf das private
Backup-Ziel und die Wartungssperre.

```ini
# seo-werkbank-retention.service
[Service]
Type=oneshot
User=seo-werkbank
WorkingDirectory=/opt/seo-werkbank
ExecStart=/usr/bin/python3 /opt/seo-werkbank/scripts/full_stack.py backup-prune --destination /srv/private/seo-backups -p seo-werkbank-full --days 14 --keep-min 3 --apply
```

```ini
# seo-werkbank-retention.timer
[Timer]
OnCalendar=daily
Persistent=true

[Install]
WantedBy=timers.target
```

In der Windows-Aufgabenplanung verwende den absoluten Pfad zu `python.exe` als
Programm und übergib Skriptpfad sowie dieselben CLI-Argumente separat. Setze das
Arbeitsverzeichnis auf den Checkout. Unter macOS hinterlege Interpreter, Skript und
jedes Argument einzeln in `ProgramArguments` eines `launchd`-Jobs und plane die Uhrzeit
mit `StartCalendarInterval`. Wähle auf beiden Plattformen ein Zeitfenster nach dem
Backup und prüfe beim ersten Lauf JSON-Ausgabe und Exit-Code.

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


## Optional: Playwright / Chromium (Linux Docker)

For JavaScript crawls and Tracking & Rendering diagnostics, add the rendering overlay to the **same** full stack:

```bash
docker compose -f docker-compose.full.yml -f docker-compose.render.yml up -d --build
```

Use both Compose files for subsequent builds and updates. Existing PostgreSQL and application volumes are retained; never use `down -v` for this upgrade. Back up the database and application data before upgrading. The normal full stack remains browser-free.

The build installs libatomic1 before invoking the Playwright driver, then installs the pinned Playwright version and matching Chromium with system dependencies in a shared browser directory. The runtime remains the non-root seo user, with all container capabilities dropped, no-new-privileges, init, 512 MiB shared memory and Chromium sandbox enabled. The overlay uses a checked-in seccomp profile derived from [Playwright's Docker profile](https://github.com/microsoft/playwright/blob/main/utils/docker/seccomp_profile.json), upstream Git blob fddc05fb520affb145404e6f6f647ca96af8087d. The profile additionally permits the chroot syscall, without granting CAP_SYS_CHROOT, for Chromium's nested namespace sandbox. This broadens the default Docker syscall policy; review it before deployment. Do not disable AppArmor or the browser sandbox, use privileged mode or add SYS_ADMIN to resolve launch errors. Host policies can still prevent sandbox startup.

Smoke test using the merged Compose configuration and an HTTP fixture on loopback. It starts no database
or SearXNG service and uses no production data. Run it from the repository root after building the rendering image:

```bash
docker compose -f docker-compose.full.yml -f docker-compose.render.yml \
  run --rm --no-deps -T --entrypoint python app - < scripts/render_smoke.py
```

The version pin must be reviewed regularly for browser security updates. The browser shares the application container and its network access; the existing renderer's DNS-rebinding limitations remain. Do not treat this configuration as a hardened hostile multi-tenant browser service.

For existing custom VPS overrides, keep the same Compose project and volumes, back up configuration, and remove custom Dockerfile, seccomp and rendering build settings from the local override before using the repository overlay. Retain independent resource limits and localhost port binding. Update any local build/backup scripts to include the rendering overlay and stop regenerating custom Dockerfiles. Check the merged Compose configuration without exposing credentials. To disable rendering, rebuild and recreate only the app using the original full stack and applicable non-rendering local overrides.
