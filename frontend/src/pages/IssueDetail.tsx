import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowLeft, ArrowRight, Sparkles } from "lucide-react";
import { type ReactNode, useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { Badge, Button, Card, type Column, DataTable, EmptyState, ErrorBox, NeedsCrawl, Notice, PageHeader, Pagination, SeverityBadge, Spinner, StatusCode, Url, SearchInput } from "../components/ui";
import { ClassificationBadge, ProvenanceCard } from "../components/AuditProvenance";
import { AiJobProgress, AiOutputLimitNotice, aiResultLabel, AiStoppedPartial, useAiJob } from "../components/AiJob";
import { SnippetEvidence } from "../components/SnippetEvidence";
import { api } from "../lib/api";
import { useAuth, useSite } from "../lib/context";
import { fmtBytes, fmtDateTime, fmtInt, fmtMs, shortUrl, titleCase } from "../lib/format";

/* ------------------------------------------------------------------ issue details renderer (shared with the page detail view) */
const isUrl = (v: unknown): v is string => typeof v === "string" && /^https?:\/\//i.test(v);
const LABELS: Record<string, string> = { ttfb_ms: "Zeit bis zum ersten Byte", other_urls: "Auch auf", points_to: "Verweist auf", x_robots_tag: "X-Robots-Tag", html_lang: "HTML lang", h1: "H1-Überschriften", ids: "Doppelte IDs" };
const label = (k: string) => LABELS[k] ?? titleCase(k);

function scalar(key: string, v: unknown, base?: string): ReactNode {
  if (typeof v === "boolean") return v ? "yes" : "no";
  if (typeof v === "number") return key.endsWith("_ms") ? fmtMs(v) : key === "bytes" ? fmtBytes(v) : fmtInt(v);
  if (isUrl(v)) return <Url href={v} label={shortUrl(v, base)} />;
  return String(v);
}

/** One object inside a list (a broken link, an image, an hreflang alternate…): URL first, then compact facts. */
function ObjectLine({ item, base }: { item: Record<string, any>; base?: string }) {
  const url = item.url ?? item.href ?? item.src;
  const rest = Object.entries(item).filter(([k, v]) => !["url", "href", "src", "status", "error"].includes(k) && v !== null && v !== undefined && v !== "" && !(Array.isArray(v) && !v.length));
  return (
    <span className="inline-flex flex-wrap items-center gap-x-1.5 gap-y-0.5">
      {isUrl(url) ? <Url href={url} label={shortUrl(url, base)} /> : url ? <span className="break-all">{String(url)}</span> : null}
      {(item.status != null || !!item.error) && <StatusCode code={item.status ?? null} error={item.error} />}
      {item.status == null && item.error && <span className="text-xs text-slate-500 dark:text-slate-400">{String(item.error)}</span>}
      {rest.map(([k, v]) => (
        <span key={k} className="text-xs text-slate-500 dark:text-slate-400">
          {label(k).toLowerCase()}: <span className="text-slate-700 dark:text-slate-300">{Array.isArray(v) ? v.map(String).join("; ") : typeof v === "object" ? Object.values(v).map(String).join(", ") : scalar(k, v, base)}</span>
        </span>
      ))}
    </span>
  );
}

function ListValue({ k, items, base }: { k: string; items: any[]; base?: string }) {
  const [all, setAll] = useState(false);
  if (k === "chain") {
    return (
      <span className="inline-flex flex-wrap items-center gap-x-1 gap-y-0.5">
        {items.map((c, i) => (
          <span key={i} className="inline-flex items-center gap-1">
            {i > 0 && <ArrowRight className="h-3 w-3 shrink-0 text-slate-400" />}
            {isUrl(c) ? <Url href={c} label={shortUrl(c, base)} /> : String(c)}
          </span>
        ))}
      </span>
    );
  }
  if (items.every((i) => typeof i !== "object" && !isUrl(i)) && items.join(", ").length < 90) return <>{items.map(String).join(", ")}</>;
  const shown = all ? items : items.slice(0, 4);
  return (
    <span className="block">
      <span className="block space-y-0.5">
        {shown.map((it, i) => (
          <span key={i} className="block">
            {it !== null && typeof it === "object" && !Array.isArray(it) ? <ObjectLine item={it} base={base} /> : isUrl(it) ? <Url href={it} label={shortUrl(it, base)} /> : <span className="break-words">{String(it)}</span>}
          </span>
        ))}
      </span>
      {items.length > 4 && (
        <button type="button" onClick={(e) => { e.stopPropagation(); setAll(!all); }} className="mt-0.5 text-xs font-medium text-brand-700 hover:underline dark:text-brand-300">
          {all ? "Weniger anzeigen" : `+${items.length - 4} weitere`}
        </button>
      )}
    </span>
  );
}

/** Readable rendering of an issue's `details` object. Never prints raw JSON. */
export function IssueDetails({ details, base }: { details: Record<string, any> | null | undefined; base?: string }) {
  const entries = Object.entries(details ?? {}).filter(([, v]) => v !== null && v !== undefined && v !== "" && !(Array.isArray(v) && !v.length));
  if (!entries.length) return <span className="text-slate-400">–</span>;
  // a `count` next to the list it counts is noise
  const hasList = entries.some(([, v]) => Array.isArray(v));
  return (
    <div className="max-w-[36rem] space-y-1 whitespace-normal break-words text-sm">
      {entries.filter(([k]) => !(k === "count" && hasList)).map(([k, v]) => (
        <div key={k}>
          <span className="text-xs font-medium text-slate-500 dark:text-slate-400">{label(k)}{Array.isArray(v) && v.length > 1 ? ` (${v.length})` : ""}: </span>
          {k === "snippet_limits" ? <SnippetEvidence limits={v} />
            : Array.isArray(v) ? <ListValue k={k} items={v} base={base} />
            : typeof v === "object" ? <ObjectLine item={v} base={base} />
            : <span className="text-slate-800 dark:text-slate-200">{scalar(k, v, base)}</span>}
        </div>
      ))}
    </div>
  );
}

/* ------------------------------------------------------------------ AI helper (shared with the page detail view) */
type ExplanationEvidence = {
  sources: {
    engine: string;
    url: string;
    section: string;
    checked_on: string;
    evidence_class: "documented_directive" | "documented_guidance" | "related_topic";
    summary: string | null;
  }[];
  audit_rule: string;
  audit_method: string | null;
  missing_source_note: string | null;
};

const EVIDENCE_LABELS = {
  documented_directive: "Dokumentierte Direktive",
  documented_guidance: "Dokumentierter Leitlinienhinweis",
  related_topic: "Themenbezug",
};

function ExplanationSources({ evidence }: { evidence: ExplanationEvidence }) {
  return (
    <div className="space-y-2 border-b border-slate-100 pb-3 text-sm dark:border-slate-800">
      <h3 className="font-medium">Dokumentation der Suchmaschinen</h3>
      {evidence.missing_source_note && <p>{evidence.missing_source_note}</p>}
      {evidence.sources.length > 0 && (
        <ul className="space-y-2">
          {evidence.sources.map((source) => (
            <li key={`${source.engine}:${source.section}`}>
              <Url href={source.url} label={`${source.engine} – ${source.section}`} />
              <p className="text-xs text-slate-500">{EVIDENCE_LABELS[source.evidence_class]} · Geprüft am {source.checked_on}</p>
              {source.summary && <p>{source.summary}</p>}
            </li>
          ))}
        </ul>
      )}
      <h3 className="font-medium">Einordnung der Prüfregel</h3>
      <p>{evidence.audit_rule}{evidence.audit_method ? ` · ${evidence.audit_method}` : ""}</p>
    </div>
  );
}

export function AiResult({ run, title = "AI suggestion" }: { run: { data?: any; error: unknown; isPending: boolean; progress?: ReturnType<typeof useAiJob>["progress"] }; title?: string }) {
  if (run.isPending) return <Card title={title}>{run.progress ? <AiJobProgress progress={run.progress} /> : <Spinner label="KI-Anbieter wird gefragt…" />}</Card>;
  if (run.error) return <><ErrorBox error={run.error} /><AiStoppedPartial progress={run.progress} /></>;
  if (!run.data) return null;
  return (
    <Card title={title} description={aiResultLabel(run.data) || undefined}>
      {run.data.explanation_evidence && (
        <>
          <ExplanationSources evidence={run.data.explanation_evidence} />
          <h3 className="mb-1 mt-3 text-sm font-medium">Einordnung des KI-Modells</h3>
        </>
      )}
      {run.data.truncated && <AiOutputLimitNotice />}
      <div className="prose-ai whitespace-pre-wrap break-words text-sm text-slate-700 dark:text-slate-300">{run.data.output}</div>
      {run.data.grounding && <p className="mt-3 border-t border-slate-100 pt-2 text-xs text-slate-500 dark:border-slate-800 dark:text-slate-400">{run.data.grounding}</p>}
    </Card>
  );
}

/* ------------------------------------------------------------------ page */
const backLink = (
  <Link to="/audit" className="mb-3 inline-flex items-center gap-1 text-sm font-medium text-slate-500 hover:text-slate-800 dark:text-slate-400 dark:hover:text-slate-200">
    <ArrowLeft className="h-4 w-4" /> Zurück zum Site-Audit
  </Link>
);

interface SavedExplanation {
  id: number;
  finished_at: string | null;
  outdated: boolean;
  result: { provider?: string; model?: string; profile?: string; context?: { crawl_id?: number } };
}

function IssueExplanations({ siteId, crawlId, ruleId }: { siteId: number; crawlId: number; ruleId: string }) {
  const { user } = useAuth();
  const [page, setPage] = useState(1);
  const [selectedId, setSelectedId] = useState<number>();
  const client = useQueryClient();
  const path = `/sites/${siteId}/ai/results`;
  const history = useQuery({
    queryKey: ["ai-result-history", siteId, ruleId, page],
    queryFn: () => api.get<{ items: SavedExplanation[]; total: number }>(path, { rule_id: ruleId, page, per_page: 10 }),
  });
  const resumeKey = `seo-werkbank:ai-issue:${user?.id}:${siteId}:${crawlId}:${ruleId}`;
  const ai = useAiJob(() => ({ task: "explain_issue", site_id: siteId, crawl_id: crawlId, rule_id: ruleId }), resumeKey);
  const { completedJobId, mutate } = ai;
  useEffect(() => {
    if (!completedJobId) return;
    setPage(1);
    setSelectedId(completedJobId);
    void client.invalidateQueries({ queryKey: ["ai-result-history", siteId, ruleId] });
  }, [client, siteId, ruleId, completedJobId]);
  const remove = useMutation({
    mutationFn: (id: number) => api.del(`${path}/${id}`),
    onSuccess: (_data, id) => {
      if (selectedId === id) setSelectedId(undefined);
      if (completedJobId === id) {
        try { sessionStorage.removeItem(resumeKey); } catch { /* storage disabled */ }
      }
      if (page > 1 && history.data?.items.length === 1) setPage(page - 1);
      void client.removeQueries({ queryKey: ["job", id], exact: true });
      void client.invalidateQueries({ queryKey: ["ai-result-history", siteId, ruleId] });
    },
  });
  const selected = history.data?.items.find((item) => item.id === selectedId);

  return <>
    <Card title="KI-Erklärungen" description="Abgeschlossene Antworten werden für diesen Befund gespeichert." actions={
      <Button icon={<Sparkles className="h-4 w-4" />} loading={ai.isPending} onClick={() => mutate()}>
        {history.data?.total ? "Neue Erklärung erzeugen" : "Mit KI erklären"}
      </Button>
    }>
      {history.isLoading && <Spinner />}
      {history.error && <ErrorBox error={history.error} onRetry={() => history.refetch()} />}
      {remove.error && <ErrorBox error={remove.error} />}
      {history.data && history.data.total === 0 && <p className="text-sm text-slate-500">Noch keine gespeicherte Erklärung.</p>}
      {!!history.data?.total && <>
        <ul className="divide-y divide-slate-100 dark:divide-slate-800">
          {history.data.items.map((item) => <li key={item.id} className="flex flex-wrap items-center gap-2 py-2 text-sm">
            <Button size="sm" variant="ghost" aria-pressed={selectedId === item.id} onClick={() => setSelectedId(item.id)}>
              {fmtDateTime(item.finished_at)}
            </Button>
            <span>{aiResultLabel(item.result)}</span>
            {(item.outdated || item.result.context?.crawl_id !== crawlId) && <Badge tone="amber">Älterer Kontext</Badge>}
            <Button size="sm" variant="ghost" className="ml-auto" disabled={remove.isPending}
              onClick={() => { if (window.confirm("Diese gespeicherte KI-Erklärung löschen?")) remove.mutate(item.id); }}>Löschen</Button>
          </li>)}
        </ul>
        <Pagination page={page} perPage={10} total={history.data.total} onPage={setPage} />
      </>}
    </Card>
    {(ai.isPending || ai.error) && <AiResult run={ai} title="Neue KI-Erklärung" />}
    {selected && <>
      {(selected.outdated || selected.result.context?.crawl_id !== crawlId) && <Notice tone="warn">Diese Erklärung basiert auf einem älteren Crawl oder einer älteren Prompt-Version.</Notice>}
      <AiResult run={{ data: selected.result, isPending: false, error: null }} title="Gespeicherte KI-Erklärung" />
    </>}
  </>;
}

export default function IssueDetail() {
  const { ruleId = "" } = useParams();
  const { site, crawlId, loading } = useSite();
  const navigate = useNavigate();
  const [page, setPage] = useState(1);
  const [search, setSearch] = useState("");
  const q = useQuery({
    queryKey: ["issue", crawlId, ruleId, search, page],
    queryFn: () => api.get(`/crawls/${crawlId}/issues/${encodeURIComponent(ruleId)}`, { q: search || undefined, page, per_page: 50 }),
    enabled: crawlId !== null,
    placeholderData: keepPreviousData,
  });

  if (loading) return <Spinner />;
  if (crawlId === null) return <>{backLink}<PageHeader title="Befund" /><NeedsCrawl hasSite={!!site} running={!!site?.active_crawl} /></>;
  if (q.isLoading) return <>{backLink}<Spinner /></>;
  if (q.error) return <>{backLink}<ErrorBox error={q.error} onRetry={() => q.refetch()} /></>;

  const rule = q.data.rule;
  const columns: Column<any>[] = [
    { key: "url", header: "Betroffene URL", render: (i) => (
      <div className="max-w-[26rem] break-all">
        {i.page_id !== null ? <span className="font-medium text-brand-700 dark:text-brand-300">{shortUrl(i.url, site?.url)}</span>
          : <span className="inline-flex flex-wrap items-center gap-1.5"><Url href={i.url} label={shortUrl(i.url)} /><Badge>websiteweit</Badge></span>}
      </div>
    ) },
    { key: "details", header: "Details", render: (i) => <IssueDetails details={i.details} base={site?.url} /> },
  ];

  return (
    <>
      {backLink}
      <PageHeader title={rule.title}
        description={<span className="inline-flex flex-wrap items-center gap-2"><SeverityBadge severity={rule.severity} /><Badge>{titleCase(rule.category)}</Badge><ClassificationBadge rule={rule} />{rule.scope === "site" && <Badge tone="purple">websiteweite Prüfung</Badge>}<span>{fmtInt(q.data.total)} {search ? "Treffer" : "betroffen"}</span></span>} />
      <div className="space-y-4">
        <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
          <Card title="Warum es wichtig ist"><p className="text-sm leading-relaxed text-slate-700 dark:text-slate-300">{rule.description}</p></Card>
          <Card title="So behebst du es" description={rule.remediation ? `Regelbasierte Anleitung · Version ${rule.remediation.version}` : undefined}>
            {rule.remediation ? (
              <ol className="list-decimal space-y-2 pl-5 text-sm leading-relaxed text-slate-700 dark:text-slate-300">
                {rule.remediation.steps.map((step: string) => <li key={step}>{step}</li>)}
              </ol>
            ) : <p className="text-sm leading-relaxed text-slate-700 dark:text-slate-300">{rule.fix}</p>}
          </Card>
        </div>
        <ProvenanceCard rule={rule} />
        {site && <IssueExplanations key={`${site.id}:${crawlId}:${ruleId}`} siteId={site.id} crawlId={crawlId} ruleId={ruleId} />}
        <Card title="Betroffene URLs" description={rule.scope === "site" ? "Diese Prüfung gilt für die Website als Ganzes." : "Zeile anklicken, um den vollständigen Seitenbericht zu öffnen."} padded={false}
          actions={<SearchInput value={search} onChange={(v) => { setSearch(v); setPage(1); }} placeholder="URL suchen…" />}>
          <div className={q.isPlaceholderData ? "opacity-60 transition-opacity" : ""}>
            <DataTable columns={columns} rows={q.data.items} rowKey={(_, i) => i}
              onRowClick={(i) => { if (i.page_id !== null) navigate(`/pages/${crawlId}/${i.page_id}`); }}
              empty={search ? undefined : <EmptyState title="Keine betroffenen URLs" description="Der Befund tritt im letzten Crawl nicht auf. Vielleicht wurde er inzwischen behoben." />} />
            <Pagination page={page} perPage={q.data.per_page} total={q.data.total} onPage={setPage} />
          </div>
        </Card>
      </div>
    </>
  );
}
