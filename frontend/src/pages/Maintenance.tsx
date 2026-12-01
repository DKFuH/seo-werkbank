import { useQuery } from "@tanstack/react-query";
import { Wrench } from "lucide-react";
import { Card, ErrorBox, KeyValue, PageHeader, Spinner, Stat } from "../components/ui";
import { api } from "../lib/api";
import { useAuth } from "../lib/context";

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
    <div>
      <PageHeader title="System & Wartung" description="Read-only-Status aus einer vom Host verwalteten, allowlist-basierten Datei." />
      {!data?.available ? (
        <Card title="Status nicht verfügbar">
          <ErrorBox error={data?.reason === "missing" ? "Der Host hat noch keine Statusdatei erzeugt." : `Statusdatei ist ${data?.reason ?? "unbekannt"}.`} />
        </Card>
      ) : (
        <div className="space-y-4">
          {!data.fresh && <ErrorBox error="Die Statusdatei ist älter als 24 Stunden oder trägt einen ungültigen Zeitstempel." />}
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
            <Stat label="Deployment" value={deployment.phase ?? "unknown"} tone={deployment.phase === "healthy" ? "good" : deployment.phase === "failed" ? "bad" : "warn"} />
            <Stat label="Update" value={deployment.update_available ? "verfügbar" : "nicht verfügbar"} />
            <Stat label="Backup" value={backup.integrity ?? "unknown"} tone={backup.integrity === "verified" ? "good" : backup.integrity === "failed" ? "bad" : "warn"} />
            <Stat label="Restore-Test" value={backup.restore_test_at ?? "nicht verzeichnet"} />
          </div>
          <Card title="Komponenten" actions={<Wrench className="h-4 w-4 text-slate-400" />}>
            <KeyValue items={[
              ["PostgreSQL", components.postgres ?? "unknown"],
              ["SearXNG", components.searxng ?? "unknown"],
              ["Chromium", components.chromium ?? "unknown"],
              ["Ollama", components.ollama ?? "unknown"],
            ]} />
          </Card>
          {status?.generated_at && <p className="text-xs text-slate-500">Erzeugt: {status.generated_at}</p>}
        </div>
      )}
    </div>
  );
}
