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
  resume_update: { title: "Update fortsetzen", confirm: "Der Host überprüft den letzten Update-Versuch und setzt ihn bei gültigem Recovery-Punkt fort." },
} satisfies Record<string, { title: string; confirm?: string; backup?: boolean }>;
type Action = keyof typeof ACTIONS;
type ControlStatus = {
  enabled: boolean;
  online: boolean;
  busy: boolean;
  project: string | null;
  actions: Action[];
  latest: { id: string; action: Action; phase: keyof typeof PHASES; backup_id?: string; recovery_image_id?: string } | null;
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
    mutationFn: (body: { action: Action; backup_id?: string; confirmed: boolean }) => api.post("/admin/maintenance/actions", body),
    onSuccess: () => void controls.refetch(),
  });
  const data = controls.data;
  const latest = data?.latest;
  const phase = latest?.phase;
  useEffect(() => {
    if (phase === "succeeded" || phase === "failed" || phase === "interrupted") {
      void client.invalidateQueries({ queryKey: ["maintenance-status"] });
    }
  }, [client, latest?.id, phase]);
  return <Card title="Docker-Wartung" description={data?.project ? `Compose-Projekt · ${data.project}` : undefined}>
    {controls.isLoading && <Spinner label="Wartungsdienst prüfen…" />}
    {controls.isError && <ErrorBox error={controls.error} onRetry={() => void controls.refetch()} />}
    {data && !data.enabled && <Notice tone="warn">Die Docker-Steuerung muss einmal auf dem Host eingerichtet werden.</Notice>}
    {data?.enabled && !data.online && !data.busy && <Notice tone="warn">Der Wartungsdienst ist derzeit nicht erreichbar.</Notice>}
    {!!data?.actions.length && <div className="space-y-3">
      {data.actions.some((action) => "backup" in ACTIONS[action]) && (
        <label className="block max-w-sm text-sm font-medium">
          Backup-ID für Prüfung oder Update
          <Input className="mt-1" value={backupId} onChange={(event) => setSelected(event.target.value)} />
        </label>
      )}
      <div className="flex flex-wrap gap-2">
        {data.actions.map((action) => {
          const item = ACTIONS[action];
          const withBackup = "backup" in item;
          const confirm = "confirm" in item ? item.confirm : undefined;
          return <Button key={action} size="sm"
            disabled={!data.online || data.busy || request.isPending || (withBackup && !/^[0-9]{8}T[0-9]{6}Z-[a-f0-9]{8}$/.test(backupId))}
            onClick={() => {
              if (confirm && !window.confirm(confirm)) return;
              request.mutate({ action, backup_id: withBackup ? backupId : undefined, confirmed: !!confirm });
            }}>{item.title}</Button>;
        })}
      </div>
    </div>}
    {request.isError && <ErrorBox error={request.error} />}
    {latest && <div role="status" className="mt-4">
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
