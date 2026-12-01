import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Link } from "react-router-dom";
import { aiResultLabel } from "../components/AiJob";
import { Badge, Button, Card, EmptyState, ErrorBox, Field, Input, Notice, PageHeader, Pagination, Spinner } from "../components/ui";
import { api } from "../lib/api";
import { useSite } from "../lib/context";
import { fmtDateTime } from "../lib/format";
import { AiResult } from "./IssueDetail";

const TASKS: Record<string, { label: string; href: string }> = {
  project_chat: { label: "Projektfrage", href: "/project-assistant" },
  explain_issue: { label: "Befund erklärt", href: "/audit" },
  prioritise_fixes: { label: "Priorisierte Befunde", href: "/audit" },
  action_plan: { label: "Maßnahmenplan", href: "/audit" },
  titles: { label: "Titelvorschläge", href: "/crawler" },
  meta_descriptions: { label: "Meta-Beschreibungen", href: "/crawler" },
  schema: { label: "Schema-Vorschlag", href: "/schema" },
  internal_links: { label: "Interne Linkvorschläge", href: "/internal-links" },
  competitor_analysis: { label: "Wettbewerberanalyse", href: "/competitors" },
  content_gaps: { label: "Inhaltslücken", href: "/competitors" },
  content_brief: { label: "Content-Briefing", href: "/serp" },
  ranking_decline: { label: "Ranking-Rückgang", href: "/search-console" },
};

interface Entry {
  id: number;
  finished_at: string | null;
  outdated: boolean;
  result: {
    task: string;
    output: string;
    provider?: string;
    model?: string;
    profile?: string;
    context?: { crawl_id?: number; page_id?: number; rule_id?: string };
  };
}

function ProjectResults({ siteId }: { siteId: number }) {
  const [page, setPage] = useState(1);
  const [selectedId, setSelectedId] = useState<number>();
  const [retention, setRetention] = useState("90");
  const [deletedCount, setDeletedCount] = useState<number>();
  const client = useQueryClient();
  const path = `/sites/${siteId}/ai/results`;
  const queryKey = ["ai-result-history", siteId] as const;
  const perPage = 20;
  const history = useQuery({
    queryKey: [...queryKey, "all", page],
    queryFn: () => api.get<{ items: Entry[]; total: number }>(path, { page, per_page: perPage }),
  });
  const preview = useMutation({
    mutationFn: (days: number) => api.get<{ count: number; cutoff: string }>(`${path}/expiry`, { older_than_days: days }),
  });
  const remove = useMutation({
    mutationFn: (id: number) => api.del(`${path}/${id}`),
    onSuccess: (_data, id) => {
      if (id === selectedId) setSelectedId(undefined);
      if (page > 1 && history.data?.items.length === 1) setPage(page - 1);
      void client.removeQueries({ queryKey: ["job", id], exact: true });
      void client.invalidateQueries({ queryKey });
    },
  });
  const purge = useMutation({
    mutationFn: (cutoff: string) => api.del<{ deleted: number }>(`${path}/expiry?before=${encodeURIComponent(cutoff)}`),
    onSuccess: (result) => {
      setDeletedCount(result.deleted);
      setSelectedId(undefined);
      setPage(1);
      preview.reset();
      void client.invalidateQueries({ queryKey });
      void client.invalidateQueries({ queryKey: ["job"] });
    },
  });
  const selected = history.data?.items.find((entry) => entry.id === selectedId);
  const selectedContext = selected?.result.context;
  const target = selectedContext?.rule_id ? `/audit/issues/${encodeURIComponent(selectedContext.rule_id)}`
    : selectedContext?.page_id && selectedContext.crawl_id ? `/pages/${selectedContext.crawl_id}/${selectedContext.page_id}`
    : selected ? TASKS[selected.result.task]?.href : undefined;

  return <div className="space-y-4">
    <Card title="Gespeicherte Antworten" description="Abgeschlossene KI-Aufträge des ausgewählten Projekts.">
      {history.isLoading && <Spinner />}
      {history.error && <ErrorBox error={history.error} onRetry={() => history.refetch()} />}
      {remove.error && <ErrorBox error={remove.error} />}
      {history.data?.total === 0 && <EmptyState title="Noch keine gespeicherten Antworten" />}
      {!!history.data?.total && <>
        <ul className="divide-y divide-slate-100 dark:divide-slate-800">
          {history.data.items.map((entry) => <li key={entry.id} className="flex flex-wrap items-center gap-2 py-2 text-sm">
            <Button size="sm" variant="ghost" aria-pressed={selectedId === entry.id} onClick={() => setSelectedId(entry.id)}>
              {TASKS[entry.result.task]?.label ?? entry.result.task} · {fmtDateTime(entry.finished_at)}
            </Button>
            <span className="text-xs text-slate-600 dark:text-slate-300">{aiResultLabel(entry.result)}</span>
            {entry.outdated && <Badge tone="amber">Älterer Kontext</Badge>}
            <Button size="sm" variant="ghost" className="ml-auto" disabled={remove.isPending}
              onClick={() => { if (window.confirm("Diese gespeicherte Antwort löschen?")) remove.mutate(entry.id); }}>Löschen</Button>
          </li>)}
        </ul>
        <Pagination page={page} perPage={perPage} total={history.data.total} onPage={(next) => { setSelectedId(undefined); setPage(next); }} />
      </>}
    </Card>
    {selected && <>
      {selected.outdated && <Notice tone="warn">Der Crawl oder die Prompt-Version hat sich seit dieser Antwort geändert.</Notice>}
      <AiResult run={{ data: selected.result, isPending: false, error: null }} title="Gespeicherte Antwort" />
      {target && <Link className="inline-block text-sm font-medium text-brand-700 hover:underline dark:text-brand-300"
        to={target}>Zur Aufgabe und bei Bedarf neu erzeugen</Link>}
    </>}
    <Card title="Aufbewahrung aufräumen" description="Prüfe zuerst, wie viele Antworten älter als der gewählte Zeitraum sind.">
      <form className="flex flex-wrap items-end gap-2" onSubmit={(event) => {
        event.preventDefault();
        setDeletedCount(undefined);
        preview.mutate(Number(retention));
      }}>
        <Field label="Aufbewahrung in Tagen">
          <Input type="number" min={1} max={3650} required value={retention} onChange={(event) => {
            setRetention(event.target.value);
            preview.reset();
          }} />
        </Field>
        <Button type="submit" loading={preview.isPending} disabled={purge.isPending}>Anzahl prüfen</Button>
      </form>
      {preview.error && <ErrorBox error={preview.error} />}
      {purge.error && <ErrorBox error={purge.error} />}
      {preview.data && <div className="mt-3 flex flex-wrap items-center gap-2 text-sm">
        <span>{preview.data.count} ältere Antworten gefunden.</span>
        {preview.data.count > 0 && <Button loading={purge.isPending} onClick={() => {
          if (preview.data && window.confirm(`${preview.data.count} ältere Antworten aus diesem Projekt löschen?`)) purge.mutate(preview.data.cutoff);
        }}>Ältere Antworten löschen</Button>}
      </div>}
      {deletedCount !== undefined && <p className="mt-2 text-sm" role="status">{deletedCount} Antworten gelöscht.</p>}
    </Card>
  </div>;
}

export default function AiResults() {
  const { site, loading } = useSite();
  return <>
    <PageHeader title="KI-Ergebnisse" description={site?.name} />
    {loading ? <Spinner /> : site ? <ProjectResults key={site.id} siteId={site.id} /> : <EmptyState title="Wähle eine Website" />}
  </>;
}
