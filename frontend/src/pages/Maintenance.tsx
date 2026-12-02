import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { Button, Card, ErrorBox, KeyValue, Notice, PageHeader, Spinner, Stat } from "../components/ui";
import { api } from "../lib/api";
import { useAuth } from "../lib/context";
import { fmtBytes, fmtDateTime } from "../lib/format";

const STATUS: Record<string, string> = {
  unknown: "Unbekannt", healthy: "Funktionsfähig", available: "Erreichbar", unavailable: "Nicht erreichbar",
  running: "Container läuft",
  verified: "Integrität geprüft", failed: "Fehlgeschlagen", smoke_test_passed: "Funktionstest bestanden",
  planned: "Geplant", backed_up: "Backup geprüft", built: "Image gebaut", deploying: "Wird bereitgestellt", verifying: "Wird geprüft",
};
const COMMANDS = [
  "python scripts/full_stack.py update --dry-run",
  "python scripts/full_stack.py backup --destination /pfad/zu/backups",
  "python scripts/full_stack.py backup-verify BACKUP_ID --destination /pfad/zu/backups",
  "python scripts/full_stack.py rollback --plan",
];
const label = (value: string | null | undefined) => STATUS[value ?? "unknown"] ?? STATUS.unknown;

function MaintenanceCommands() {
  const [message, setMessage] = useState("");
  return <Card title="Befehle für den Docker-Full-Stack" description="Ersetze Platzhalter durch die Werte deiner Installation.">
    <ul className="space-y-2">
      {COMMANDS.map((command) => <li key={command} className="flex flex-wrap items-center justify-between gap-2 rounded-lg bg-slate-50 p-2 dark:bg-slate-800">
        <code className="break-all text-xs">{command}</code>
        <Button size="sm" onClick={async () => {
          try { await navigator.clipboard.writeText(command); setMessage("Befehl kopiert."); }
          catch { setMessage("Kopieren nicht verfügbar. Markiere den Befehl und kopiere ihn manuell."); }
        }}>Kopieren</Button>
      </li>)}
    </ul>
    <p role="status" className="mt-2 text-sm">{message}</p>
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
  if (q.isLoading) return <Spinner label="Wartungsstatus laden…" />;
  if (q.error) return <ErrorBox error={q.error} onRetry={() => void q.refetch()} />;

  const data = q.data;
  const status = data?.status;
  const deployment = status?.deployment ?? {};
  const backup = status?.backup ?? {};
  const components = status?.components ?? {};

  return (
    <div className="space-y-4">
      <PageHeader title="System & Wartung" description={data?.app_version ? `Laufende App-Version · ${data.app_version}` : undefined} />
      {!data?.available ? (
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
      <MaintenanceCommands />
    </div>
  );
}
