import { useQuery } from "@tanstack/react-query";
import { api } from "../lib/api";
import { fmtNum } from "../lib/format";
import { Badge, ErrorBox, Spinner } from "./ui";

type Delta = { clicks_pct?: number | null; impressions_pct?: number | null; position_change?: number | null };
type Checkpoint = {
  days: number; due_date: string; due: boolean;
  result: { has_data: boolean; reason?: string; run_status?: string; days_elapsed_post_change?: number; delta?: Delta };
};

const pct = (v?: number | null) => v == null ? "–" : `${v > 0 ? "+" : ""}${fmtNum(v)} %`;
const pos = (v?: number | null) => v == null ? "–" : v < 0 ? `↑ ${fmtNum(-v)}` : v > 0 ? `↓ ${fmtNum(v)}` : "±0";

/** Measured before/after comparison 14, 28 and 56 days after a published content change. */
export function ExperimentCheckpoints({ siteId, experimentId }: { siteId: number; experimentId: number }) {
  const q = useQuery<{ checkpoints: Checkpoint[] }>({
    queryKey: ["experiment-checkpoints", siteId, experimentId],
    queryFn: () => api.get(`/sites/${siteId}/experiments/${experimentId}/checkpoints`),
  });
  if (q.isLoading) return <Spinner label="Messpunkte werden berechnet…" />;
  if (q.error) return <ErrorBox error={q.error} onRetry={() => q.refetch()} />;
  return <div className="mt-3 grid gap-2 sm:grid-cols-3">
    {q.data?.checkpoints.map((c) => {
      const d = c.result.delta;
      return <div key={c.days} className="rounded-md border border-slate-200 p-2 text-xs dark:border-slate-700">
        <div className="mb-1 flex items-center justify-between gap-2">
          <strong>{c.days} Tage</strong>
          {c.due ? <Badge tone="green">fällig</Badge> : <Badge tone="gray">ab {c.due_date}</Badge>}
        </div>
        {!c.result.has_data ? <p className="text-slate-500">{c.result.reason ?? "Noch keine GSC-Daten"}</p> : <>
          <p>Klicks {pct(d?.clicks_pct)} · Impr. {pct(d?.impressions_pct)}</p>
          <p>Position {pos(d?.position_change)}</p>
          {!c.due && <p className="mt-1 text-slate-500">Zwischenstand: {c.result.days_elapsed_post_change ?? 0} von {c.days} Tagen</p>}
        </>}
      </div>;
    })}
    <p className="text-xs text-slate-500 sm:col-span-3">Gleich lange Zeiträume vor und nach der Änderung, nur gemessene GSC-Daten der Ziel-URL. Saison und Google-Updates manuell gegenprüfen.</p>
  </div>;
}
