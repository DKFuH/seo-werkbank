import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { Button, Card, ErrorBox, Input, KeyValue, Notice, PageHeader, Spinner, Stat } from "../components/ui";
import { api } from "../lib/api";
import { useAuth } from "../lib/context";
import { fmtBytes, fmtDateTime } from "../lib/format";

const STATUS: Record<string, string> = {
  unknown: "Unbekannt", healthy: "Funktionsfähig", available: "Erreichbar", unavailable: "Nicht erreichbar",
  running: "Container läuft",
  verified: "Integrität geprüft", failed: "Fehlgeschlagen", smoke_test_passed: "Funktionstest bestanden",
  planned: "Geplant", backed_up: "Backup geprüft", built: "Image gebaut", deploying: "Wird bereitgestellt", verifying: "Wird geprüft",
};
const label = (value: string | null | undefined) => STATUS[value ?? "unknown"] ?? STATUS.unknown;
const ACTIONS = {
  refresh: { title: "Status aktualisieren" },
  check_update: { title: "Nach Updates suchen" },
  backup: { title: "Backup erstellen", confirm: "Die App pausiert während des Backups. Laufende Aufgaben werden unterbrochen." },
  verify_backup: { title: "Backup prüfen", backup: true },
  restart_app: { title: "App neu starten", confirm: "Die App ist während des Neustarts kurz nicht erreichbar. Laufende Aufgaben werden unterbrochen." },
  rollback_plan: { title: "Wiederherstellungsdaten anzeigen" },
  update: { title: "Update installieren", backup: true, confirm: "Der Host verwendet das gewählte Backup und ersetzt bei erfolgreichem Build den App-Container." },
  update_auto: { title: "Update installieren", confirm: "Die Werkbank prüft den Update-Kanal, sichert die laufende Installation und installiert das Update. Während der Sicherung und Bereitstellung pausiert die App kurz." },
  resume_update: { title: "Update fortsetzen", confirm: "Der Host überprüft den letzten Update-Versuch und setzt ihn bei gültigem Recovery-Punkt fort." },
} satisfies Record<string, { title: string; confirm?: string; backup?: boolean }>;
type Action = keyof typeof ACTIONS;
const UPDATE_STEPS = {
  preflight: "Host und Update-Kanal prüfen",
  backup: "Backup erstellen",
  verify_backup: "Backup-Integrität und Image prüfen",
  recovery_image: "Bisheriges Image für die Wiederherstellung sichern",
  download: "Checkout auf den Ziel-Commit aktualisieren",
  build: "Neues App-Image bauen",
  deploy: "App-Container bereitstellen",
  healthcheck: "Laufendes Image und Datenbankverbindung prüfen",
  restart_worker: "Wartungsdienst neu starten",
};
type Stage = keyof typeof UPDATE_STEPS;
const UPDATE_ERRORS: Record<string, string> = {
  dirty_worktree: "Im Git-Checkout liegen lokale Änderungen oder unversionierte Dateien. Verschiebe dort abgelegte Sicherungskopien aus dem Checkout und prüfe lokale Änderungen.",
  maintenance_locked: "Auf dem Host läuft bereits eine andere Wartungsaktion. Versuche es nach deren Abschluss erneut.",
  update_check_failed: "Der konfigurierte GitHub-Update-Kanal konnte nicht geprüft werden.",
  source_unhealthy: "Die App ist auf dem bisherigen Image noch nicht einsatzbereit. Prüfe den App-Status vor dem Update.",
  resume_unavailable: "Zum aktuellen Ziel-Commit liegt kein fortsetzbares Update vor. Prüfe die aufgezeichneten Wiederherstellungsdaten.",
  recovery_pending: "Ein früheres Update wartet auf Wiederherstellung. Wähle „Update fortsetzen“ oder prüfe die Wiederherstellungsdaten.",
  backup_project_mismatch: "Das Backup gehört zu einem anderen Docker-Compose-Projekt.",
  backup_image_mismatch: "Das Backup wurde für ein anderes App-Image erstellt. „Update installieren“ erstellt eine neue Sicherung passend zum laufenden Image.",
  recovery_image_mismatch: "Das laufende Image weicht vom Wiederherstellungsstand ab. Prüfe die aufgezeichneten Wiederherstellungsdaten.",
  compose_changed: "Der Ziel-Commit ändert den Compose-Projektnamen oder den Namen des App-Images. Die Bereitstellung wurde gestoppt.",
  action_disabled: "Diese Aktion ist auf dem Docker-Host nicht freigegeben.",
  target_not_fast_forward: "Der Ziel-Commit ist nicht abrufbar oder der lokale Git-Verlauf weicht vom Update-Kanal ab.",
};
const STAGE_ERRORS: Record<Stage, string> = {
  preflight: "Git-Checkout, Compose-Konfiguration oder aktueller App-Status konnten nicht geprüft werden.",
  backup: "Die Sicherung oder der anschließende Start auf dem bisherigen Image ist fehlgeschlagen.",
  verify_backup: "Die Sicherung fehlt oder ihre Integrität konnte nicht bestätigt werden.",
  recovery_image: "Das bisherige App-Image konnte nicht für die Wiederherstellung gesichert werden.",
  download: "Der Ziel-Commit konnte nicht geladen oder per Fast-Forward übernommen werden.",
  build: "Docker konnte das App-Image für den Ziel-Commit nicht bereitstellen.",
  deploy: "Der neue App-Container konnte nicht gestartet werden oder erhielt keinen erfolgreichen Docker-Healthcheck.",
  healthcheck: "Das laufende Image oder die Datenbankverbindung konnte nicht bestätigt werden.",
  restart_worker: "Der Wartungsdienst konnte seinen Neustart nicht bestätigen.",
};
type ControlStatus = {
  enabled: boolean;
  online: boolean;
  busy: boolean;
  project: string | null;
  actions: Action[];
  latest: {
    id: string; action: Action; phase: keyof typeof PHASES; stage?: Stage | "up_to_date";
    backup_id?: string; recovery_image_id?: string; error_code?: string; deployed_commit?: string;
  } | null;
};
const PHASES = { queued: "Wartet", running: "Läuft", succeeded: "Abgeschlossen", failed: "Fehlgeschlagen", interrupted: "Unterbrochen" };

function MaintenanceControls({ latestBackup }: { latestBackup?: string }) {
  const [selected, setSelected] = useState<string>();
  const backupId = (selected ?? latestBackup ?? "").trim();
  const client = useQueryClient();
  const controls = useQuery({
    queryKey: ["maintenance-actions"],
    queryFn: () => api.get<ControlStatus>("/admin/maintenance/actions"),
    refetchInterval: 3000,
  });
  const request = useMutation({
    mutationFn: (body: { action: Action; backup_id?: string; confirmed: boolean }) => api.post<{ id: string }>("/admin/maintenance/actions", body),
    onSuccess: ({ id }, { action, backup_id }) => {
      if (id) {
        client.setQueryData<ControlStatus>(["maintenance-actions"], (status) => status && ({
          ...status, busy: true, latest: { id, action, backup_id, phase: "queued" },
        }));
      }
      void controls.refetch();
    },
  });
  const data = controls.data;
  const latest = data?.latest;
  const phase = latest?.phase;
  const stage = latest?.stage;
  const steps = (Object.keys(UPDATE_STEPS) as Stage[]).filter((step) => step !== "backup" || latest?.action === "update_auto");
  const stageIndex = stage && stage !== "up_to_date" ? steps.indexOf(stage) : -1;
  const actions = (data?.actions ?? []).filter((action) => action !== "update" || !data?.actions.includes("update_auto"));
  const detail = phase === "failed" && (
    (latest?.error_code && UPDATE_ERRORS[latest.error_code]) ||
    (stage && stage !== "up_to_date" && STAGE_ERRORS[stage]) ||
    (latest?.action === "verify_backup" ? STAGE_ERRORS.verify_backup : "Die Aktion konnte auf dem Docker-Host nicht abgeschlossen werden.")
  );
  useEffect(() => {
    if (phase === "succeeded" || phase === "failed" || phase === "interrupted") {
      void client.invalidateQueries({ queryKey: ["maintenance-status"] });
    }
  }, [client, latest?.id, phase]);
  return <Card title="Docker-Wartung" description={data?.project ? `Compose-Projekt · ${data.project}` : undefined}>
    {controls.isLoading && <Spinner label="Wartungsdienst prüfen…" />}
    {controls.isError && (data?.busy
      ? <Notice>Die App antwortet während der Wartung kurzzeitig nicht. Der Status wird automatisch erneut geladen.</Notice>
      : <ErrorBox error={controls.error} onRetry={() => void controls.refetch()} />)}
    {data && !data.enabled && <Notice tone="warn">Die Docker-Steuerung muss einmal auf dem Host eingerichtet werden.</Notice>}
    {data?.enabled && !data.online && !data.busy && <Notice tone="warn">Der Wartungsdienst ist derzeit nicht erreichbar.</Notice>}
    {data?.enabled && !data.online && stage === "restart_worker" && phase === "running" && (
      <Notice>Die App läuft auf dem bestätigten Commit <code className="break-all">{latest?.deployed_commit}</code>. Die Bestätigung des Wartungsdienstes steht aus.</Notice>
    )}
    {data && actions.length > 0 && <div className="space-y-3">
      <div className="flex flex-wrap gap-2">
        {actions.map((action) => {
          const item = ACTIONS[action];
          const withBackup = "backup" in item;
          const confirm = "confirm" in item ? item.confirm : undefined;
          return <Button key={action} size="sm" variant={action === "update_auto" ? "primary" : "secondary"}
            disabled={!data.online || data.busy || request.isPending || (withBackup && !/^[0-9]{8}T[0-9]{6}Z-[a-f0-9]{8}$/.test(backupId))}
            onClick={() => {
              if (confirm && !window.confirm(confirm)) return;
              request.mutate({ action, backup_id: withBackup ? backupId : undefined, confirmed: !!confirm });
            }}>{item.title}</Button>;
        })}
      </div>
      {actions.some((action) => "backup" in ACTIONS[action]) && (
        <label className="block max-w-sm text-sm font-medium">
          {actions.includes("update") ? "Backup-ID für Prüfung oder Update" : "Backup-ID für Integritätsprüfung"}
          <Input className="mt-1" value={backupId} onChange={(event) => setSelected(event.target.value)} />
        </label>
      )}
    </div>}
    {request.isError && <ErrorBox error={request.error} />}
    {latest && <div role="status" className="mt-4 space-y-3">
      {phase === "succeeded" && latest.deployed_commit && (
        <Notice tone="success">{stage === "up_to_date" ? "Die App ist bereits aktuell." : "Update erfolgreich installiert."}{" "}
          Laufender Commit <code className="break-all">{latest.deployed_commit}</code>
        </Notice>
      )}
      {detail && <Notice tone="warn">{detail}</Notice>}
      {phase === "failed" && (stage === "recovery_image" || stage === "download" || stage === "build" || stage === "deploy" || stage === "healthcheck") && (
        <p className="text-sm">Wähle „Update fortsetzen“ für einen erneuten Versuch mit derselben Sicherung oder öffne die Wiederherstellungsdaten.</p>
      )}
      {(latest.action === "update_auto" || latest.action === "update" || latest.action === "resume_update")
        && stage !== "up_to_date" && (phase === "queued" || stageIndex >= 0) && (
        <ol aria-label="Update-Fortschritt" className="list-decimal space-y-1 pl-5 text-sm">
          {steps.map((step, index) => {
            const current = index === stageIndex && phase !== "succeeded";
            return <li key={step} aria-current={current ? "step" : undefined} className={current ? "font-semibold" : undefined}>
              {UPDATE_STEPS[step]}{index < stageIndex || phase === "succeeded" ? " ✓" : current ? ` · ${PHASES[latest.phase]}` : ""}
            </li>;
          })}
        </ol>
      )}
      <KeyValue items={[
        ["Letzter Auftrag", ACTIONS[latest.action].title],
        ["Ergebnis", PHASES[latest.phase]],
        ["Backup-ID", latest.backup_id],
        ["Vorheriges Image", latest.recovery_image_id],
      ]} />
    </div>}
  </Card>;
}

export default function Maintenance() {
  const { user } = useAuth();
  const q = useQuery({
    queryKey: ["maintenance-status"],
    queryFn: () => api.get("/admin/maintenance/status"),
    enabled: !!user?.is_admin,
  });

  if (!user?.is_admin) return <ErrorBox error="Nur Administratoren können Wartungsstatuswerte sehen." />;
  const data = q.data;
  const status = data?.status;
  const deployment = status?.deployment ?? {};
  const backup = status?.backup ?? {};
  const components = status?.components ?? {};

  return (
    <div className="space-y-4">
      <PageHeader title="System & Wartung" description={data?.app_version ? `Laufende App-Version · ${data.app_version}` : undefined} />
      <MaintenanceControls latestBackup={backup.last_backup_id} />
      {q.isLoading ? <Spinner label="Wartungsstatus laden…" /> : q.error ? <ErrorBox error={q.error} onRetry={() => void q.refetch()} /> : !data?.available ? (
        <Card title="Status nicht verfügbar">
          <ErrorBox error={data?.reason === "missing" ? "Der Host hat noch keine Statusdatei erzeugt." : `Statusdatei ist ${data?.reason ?? "unbekannt"}.`} />
        </Card>
      ) : (
        <div className="space-y-4">
          {!data.fresh && <Notice tone="warn">{data.reason === "future"
            ? "Die Statusdatei trägt einen Zeitpunkt in der Zukunft." : "Die Statusdatei ist älter als 24 Stunden."} Die Werte sind nicht aktuell bestätigt.</Notice>}
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
            <Stat label="Deployment" value={label(deployment.phase)} tone={deployment.phase === "healthy" && data.fresh ? "good" : deployment.phase === "failed" ? "bad" : "warn"} />
            <Stat label="Update" value={deployment.update_check === "failed" ? "Prüfung fehlgeschlagen"
              : deployment.update_available == null ? "Unbekannt" : deployment.update_available ? "Kanalstand weicht ab" : "Aktuell"} />
            <Stat label="Backup" value={label(backup.integrity)} tone={backup.integrity === "verified" && data.fresh ? "good" : backup.integrity === "failed" ? "bad" : "warn"} />
            <Stat label="Restore-Test" value={backup.restore_test_at ? fmtDateTime(backup.restore_test_at) : "Nicht verzeichnet"} />
          </div>
          <Card title="Deployment und Sicherung">
            <KeyValue items={[
              ["Ausgecheckter Commit", deployment.checked_out_commit],
              ["Commit des laufenden Containers", deployment.running_commit],
              ["Zuletzt bestätigter Deployment-Commit", deployment.deployed_commit],
              ["Ziel-Commit", deployment.target_commit],
              ["Commit am Update-Kanal", deployment.available_commit],
              ["Image des laufenden Containers", deployment.running_image_id],
              ["Zuletzt bestätigtes Deployment-Image", deployment.deployed_image_id],
              ["Startzeit der App", fmtDateTime(deployment.started_at)],
              ["Letzter Docker-Healthcheck der App", fmtDateTime(deployment.last_healthcheck_at)],
              ["Letzter Update-Check", fmtDateTime(deployment.checked_at)],
              ["Letztes geprüftes Backup", fmtDateTime(backup.last_success_at)],
              ["Beim Restore getestete Sicherung", backup.restore_test_backup_id],
              ["Größe des Backups", fmtBytes(backup.size_bytes)],
              ["Letzte fehlgeschlagene Prüfung", fmtDateTime(backup.last_failed_at)],
            ]} />
          </Card>
          <Card title="Komponenten">
            <KeyValue items={[
              ["App", label(components.app)],
              ["PostgreSQL", label(components.postgres)],
              ["SearXNG", label(components.searxng)],
              ["Chromium", label(components.chromium)],
              ["Ollama", label(components.ollama)],
            ]} />
          </Card>
          {status?.generated_at && <p className="text-xs text-slate-500">Erzeugt · {fmtDateTime(status.generated_at)}</p>}
        </div>
      )}
    </div>
  );
}
