import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Download, Play, RefreshCw, SquareArrowOutUpRight } from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import {
  Badge, Button, Card, type Column, DataTable, EmptyState, ErrorBox, Field, Input, Notice, PageHeader, Pagination,
  SearchInput, Select, Spinner, Stat, StatusCode, Url,
} from "../components/ui";
import { api } from "../lib/api";
import { useSite } from "../lib/context";
import { fmtDateTime, fmtInt, fmtNum, shortUrl } from "../lib/format";

type Benchmark = "site" | "directory" | "page_type";
type Run = {
  id: number; crawl_id: number; job_id: number | null; status: string; config: Record<string, any>;
  summary: Record<string, any>; medians: Record<string, any>; error: string | null; created_at: string; finished_at: string | null;
};
type Score = { content: number | null; performance: number | null; total: number | null; rating: string | null };
type PortfolioRow = {
  id: number; page_id: number | null; work_item_id: number | null; url: string; directory: string; page_type: string;
  status_code: number | null; indexable: boolean; age_bucket: string; content_date: string | null; word_count: number;
  inlinks: number; gsc_clicks: number; gsc_impressions: number; analytics_sessions: number | null;
  backlinks_live: number; backlinks_unverified: number; interest: string | null; score: Score;
  todo_code: string; todo: string; todo_rule: number; data_complete: boolean;
};
type RowsResult = { total: number; page: number; per_page: number; items: PortfolioRow[] };

const ageLabels: Record<string, string> = {
  old: "Älter als 365 Tage", middle: "100–365 Tage", new: "Unter 100 Tage", evergreen_or_unknown: "Evergreen / unbekannt",
};
const pageTypeLabels: Record<string, string> = { article: "Artikel", product: "Produkt", listing: "Liste/Kategorie", utility: "Funktionsseite", page: "Seite" };

type SearchContext = { has_data: boolean; reason?: string; start_date?: string; end_date?: string; note?: string;
  items?: { query: string; impressions: number; clicks: number; search_intent: { intent: string; provider: string };
    intent_page_review: { reason: string; page_type_label?: string | null; page_type_source?: string | null; crawl_date?: string | null };
    other_url_count?: number; other_urls?: { best_url: string; impressions: number; clicks: number;
      intent_page_review: { reason: string; page_type_label?: string | null; page_type_source?: string | null } }[] }[] };

function RowSearchContext({ siteId, runId, rowId }: { siteId: number; runId: number; rowId: number }) {
  const q = useQuery<SearchContext>({ queryKey: ["portfolio-search-context", siteId, runId, rowId], enabled: false,
    queryFn: () => api.get(`/sites/${siteId}/url-portfolio/runs/${runId}/rows/${rowId}/search-context`) });
  return <div className="mt-2"><Button size="sm" loading={q.isFetching} onClick={() => void q.refetch()}>Suchanfragen prüfen</Button>
    {q.error && <ErrorBox error={q.error} />}
    {q.data && (q.data.has_data ? <div className="mt-2 space-y-2 text-xs text-slate-500">
      <p>{q.data.start_date} bis {q.data.end_date} · {q.data.note}</p>
      {q.data.items?.map((item) => <div key={item.query}><p><strong>{item.query}</strong> · {fmtInt(item.impressions)} Impressionen · {fmtInt(item.clicks)} Klicks<br />
        Intent: {item.search_intent.intent} ({item.search_intent.provider}) · Seitentyp: {item.intent_page_review.page_type_label ?? "unbekannt"}{item.intent_page_review.page_type_source === "manual" ? " (manuell)" : ""}<br />
        {item.intent_page_review.reason}{item.intent_page_review.crawl_date ? ` · Crawl ${item.intent_page_review.crawl_date.slice(0, 10)}` : ""}</p>
        {!!item.other_url_count && <div className="mt-1"><p>Weitere beobachtete URLs: {fmtInt(item.other_url_count)}{item.other_url_count > (item.other_urls?.length ?? 0) ? " (erste drei)" : ""}</p>
          <ul className="ml-4 list-disc">{item.other_urls?.map((other) => <li key={other.best_url}><Url href={other.best_url} /> · {fmtInt(other.impressions)} Impressionen · {fmtInt(other.clicks)} Klicks · {other.intent_page_review.page_type_label ?? "Seitentyp unbekannt"}{other.intent_page_review.page_type_source === "manual" ? " (manuell)" : ""} · {other.intent_page_review.reason}</li>)}</ul>
        </div>}</div>)}
    </div> : <p className="mt-2 text-xs text-slate-500">{q.data.reason}</p>)}
  </div>;
}

export default function UrlPortfolio() {
  const { site, crawlId } = useSite();
  const qc = useQueryClient();
  const [selected, setSelected] = useState<number | null>(null);
  const [analyticsSource, setAnalyticsSource] = useState("auto");
  const [gscDays, setGscDays] = useState("90");
  const [analyticsDays, setAnalyticsDays] = useState("180");
  const [benchmark, setBenchmark] = useState<Benchmark>("site");
  const [search, setSearch] = useState("");
  const [todo, setTodo] = useState("");
  const [age, setAge] = useState("");
  const [complete, setComplete] = useState("");
  const [sort, setSort] = useState("todo_rule");
  const [order, setOrder] = useState<"asc" | "desc">("asc");
  const [page, setPage] = useState(1);
  const [downloadError, setDownloadError] = useState<unknown>(null);

  const base = `/sites/${site?.id}/url-portfolio/runs`;
  const runs = useQuery<Run[]>({ queryKey: ["url-portfolio-runs", site?.id], queryFn: () => api.get(base), enabled: !!site });
  useEffect(() => {
    if (selected === null && runs.data?.length) setSelected(runs.data[0].id);
  }, [runs.data, selected]);

  const run = useQuery<Run>({
    queryKey: ["url-portfolio-run", site?.id, selected],
    queryFn: () => api.get(`${base}/${selected}`), enabled: !!site && selected !== null,
    refetchInterval: (query) => ["queued", "running"].includes(query.state.data?.status ?? "") ? 1000 : false,
  });
  const rows = useQuery<RowsResult>({
    queryKey: ["url-portfolio-rows", site?.id, selected, benchmark, search, todo, age, complete, sort, order, page],
    queryFn: () => api.get(`${base}/${selected}/rows`, {
      benchmark, q: search, todo, age, complete: complete === "" ? undefined : complete === "true", sort, order, page, per_page: 50,
    }),
    enabled: !!site && selected !== null && run.data?.status === "completed",
  });

  const start = useMutation<Run>({
    mutationFn: () => api.post(base, {
      crawl_id: crawlId, gsc_days: Number(gscDays), analytics_days: Number(analyticsDays), analytics_source: analyticsSource,
    }),
    onSuccess: (created) => {
      setSelected(created.id);
      void qc.invalidateQueries({ queryKey: ["url-portfolio-runs", site?.id] });
    },
  });
  const work = useMutation({
    mutationFn: (row: PortfolioRow) => api.post(`${base}/${selected}/rows/${row.id}/work`),
    onSuccess: () => void qc.invalidateQueries({ queryKey: ["url-portfolio-rows", site?.id, selected] }),
  });

  const toggleSort = (key: string) => {
    if (sort === key) setOrder((value) => value === "asc" ? "desc" : "asc");
    else { setSort(key); setOrder("asc"); }
    setPage(1);
  };
  const exportRows = async (format: "csv" | "xlsx") => {
    setDownloadError(null);
    try { await api.download(`${base}/${selected}/export`, { format, benchmark }, `url-portfolio.${format}`); }
    catch (error) { setDownloadError(error); }
  };

  const todoOptions = useMemo(() => Object.keys(run.data?.summary?.todos ?? {}).sort(), [run.data]);
  const columns: Column<PortfolioRow>[] = [
    { key: "status", header: "Status", render: (row) => <StatusCode code={row.status_code} /> },
    { key: "url", header: "URL", sortKey: "url", render: (row) => <div className="max-w-[28rem]">
      {row.page_id ? <Link className="font-medium text-brand-700 hover:underline dark:text-brand-300" to={`/pages/${run.data?.crawl_id}/${row.page_id}`}>{shortUrl(row.url, site?.url)}</Link>
        : <Url href={row.url} label={shortUrl(row.url, site?.url)} />}
      <div className="mt-1 flex flex-wrap gap-1"><Badge>{pageTypeLabels[row.page_type] ?? row.page_type}</Badge><Badge>{row.directory}</Badge>
        {!row.data_complete && <Badge tone="amber">Datenlücke</Badge>}</div>
    </div> },
    { key: "age", header: "Alter", render: (row) => <div className="max-w-36 text-xs"><div>{ageLabels[row.age_bucket] ?? row.age_bucket}</div>{row.content_date && <div className="text-slate-500">{row.content_date}</div>}</div> },
    { key: "content", header: "Content", sortKey: "words", align: "right", render: (row) => <div className="tabular-nums">{fmtInt(row.word_count)} W.<div className="text-xs text-slate-500">{fmtInt(row.inlinks)} Inlinks</div></div> },
    { key: "performance", header: "Performance", sortKey: "clicks", align: "right", render: (row) => <div className="tabular-nums">{fmtInt(row.gsc_clicks)} Klicks<div className="text-xs text-slate-500">{fmtInt(row.gsc_impressions)} Impr.</div></div> },
    { key: "score", header: "Score", sortKey: "score", align: "right", render: (row) => row.score.total === null
      ? <div><span className="font-semibold">C {fmtNum(row.score.content, 1)}</span><div className="text-xs text-slate-500">ohne Analytics</div></div>
      : <div><span className="font-semibold">{row.score.total > 0 ? "+" : ""}{fmtNum(row.score.total, 1)}</span><div className="text-xs text-slate-500">{row.score.rating}</div></div> },
    { key: "todo", header: "Prüf-To-do", sortKey: "todo_rule", render: (row) => <div className="max-w-[24rem] whitespace-normal"><div className="font-medium">{row.todo}</div><div className="text-xs text-slate-500">Regel {row.todo_rule} · {row.todo_code}</div>
      {site && selected !== null && <RowSearchContext siteId={site.id} runId={selected} rowId={row.id} />}</div> },
    { key: "action", header: "Aktion", render: (row) => row.work_item_id
      ? <Link to="/seo-work" className="inline-flex items-center gap-1 text-xs font-medium text-brand-700 hover:underline dark:text-brand-300">Maßnahme #{row.work_item_id}<SquareArrowOutUpRight className="h-3 w-3" /></Link>
      : <Button size="sm" loading={work.isPending && work.variables?.id === row.id} onClick={() => {
        if (window.confirm("Dieses Prüf-To-do als geplante SEO-Maßnahme anlegen? Es wird nichts an der Website geändert.")) work.mutate(row);
      }}>Prüfaufgabe</Button> },
  ];

  return <div className="space-y-4">
    <PageHeader title="URL-Portfolio" description="Bewertet jede gecrawlte URL relativ zur eigenen Website und leitet sichere Prüf-To-dos für Pflege, Zusammenlegung oder technische Korrekturen ab." />
    {!site ? <Card><EmptyState title="Keine Website ausgewählt" description="Wähle zuerst eine Website aus." /></Card> : <>
      <Card title="Neuen Portfolio-Lauf starten" description="Ein Lauf speichert eine reproduzierbare Momentaufnahme. Empfehlungen ändern niemals automatisch Inhalte, Weiterleitungen oder Indexierung.">
        <div className="grid gap-3 md:grid-cols-4">
          <Field label="Analytics-Quelle"><Select value={analyticsSource} onChange={(event) => setAnalyticsSource(event.target.value)}>
            <option value="auto">Automatisch (Matomo, dann GA4)</option><option value="none">Ohne Analytics</option>
            <option value="matomo">Matomo</option><option value="ga4">Google Analytics 4</option>
          </Select></Field>
          <Field label="GSC-Zeitraum"><Input type="number" min={7} max={480} value={gscDays} onChange={(event) => setGscDays(event.target.value)} /></Field>
          <Field label="Analytics-Zeitraum"><Input type="number" min={7} max={365} value={analyticsDays} onChange={(event) => setAnalyticsDays(event.target.value)} /></Field>
          <div className="flex items-end"><Button variant="primary" icon={<Play className="h-4 w-4" />} loading={start.isPending} disabled={!crawlId} onClick={() => start.mutate()}>Portfolio bewerten</Button></div>
        </div>
        {!crawlId && <p className="mt-3 text-xs text-amber-700 dark:text-amber-300">Zuerst einen Crawl abschließen.</p>}
        {start.error && <div className="mt-3"><ErrorBox error={start.error} /></div>}
      </Card>

      {runs.isLoading && <Card><Spinner /></Card>}
      {runs.error && <ErrorBox error={runs.error} onRetry={() => runs.refetch()} />}
      {!!runs.data?.length && <Card title="Gespeicherte Läufe"><div className="flex flex-wrap items-end gap-3">
        <Field label="Lauf"><Select value={selected ?? ""} onChange={(event) => { setSelected(Number(event.target.value)); setPage(1); }}>
          {runs.data.map((item) => <option key={item.id} value={item.id}>#{item.id} · {fmtDateTime(item.created_at)} · {item.status}</option>)}
        </Select></Field>
        <Button size="sm" icon={<RefreshCw className="h-3.5 w-3.5" />} onClick={() => { void runs.refetch(); void run.refetch(); }}>Aktualisieren</Button>
      </div></Card>}
      {!runs.isLoading && runs.data?.length === 0 && <Card><EmptyState title="Noch kein URL-Portfolio" description="Starte oben den ersten Lauf." /></Card>}

      {run.isLoading && selected !== null && <Card><Spinner /></Card>}
      {run.error && <ErrorBox error={run.error} onRetry={() => run.refetch()} />}
      {run.data && ["queued", "running"].includes(run.data.status) && <Card><Spinner label="URL-Portfolio wird berechnet…" /></Card>}
      {run.data?.status === "failed" && <ErrorBox error={run.data.error || "Portfolio-Lauf fehlgeschlagen"} />}
      {run.data?.status === "completed" && <>
        <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
          <Stat label="URLs" value={fmtInt(run.data.summary.urls)} hint={`${fmtInt(run.data.summary.indexable)} indexierbar`} />
          <Stat label="Modus" value={run.data.summary.mode === "full" ? "Voll" : "GSC"} hint={run.data.summary.mode === "full" ? "mit Analytics" : "ohne erfundenen Performance-Score"} />
          <Stat label="Analytics" value={run.data.summary.analytics?.source === "none" ? "–" : run.data.summary.analytics?.source?.toUpperCase() || "–"} hint={`${fmtInt(run.data.summary.analytics?.rows)} URL-Werte`} />
          <Stat label="Backlinks" value={run.data.summary.backlink_coverage ? "vorhanden" : "fehlen"} tone={run.data.summary.backlink_coverage ? "good" : "warn"} hint="Fehlende Daten sperren Löschhinweise" />
        </div>
        {!run.data.summary.gsc?.available && <Notice tone="warn">Keine URL-bezogenen GSC-Daten gefunden. Klicks und Impressionen werden als Datenlücke behandelt.</Notice>}
        {run.data.summary.analytics?.warning && <Notice tone="warn">Analytics konnten nicht geladen werden: {run.data.summary.analytics.warning}. Der Lauf nutzt den GSC-Fallback.</Notice>}
        {!run.data.summary.backlink_coverage && <Notice tone="warn">Ohne Backlinkdaten erzeugt das Portfolio keine Lösch- oder Weiterleitungsempfehlung.</Notice>}

        <Card title="URL-Bewertungen" description="Benchmark und Filter verändern nur die Ansicht des gespeicherten Laufs." padded={false}
          actions={<><Button size="sm" icon={<Download className="h-3.5 w-3.5" />} onClick={() => exportRows("csv")}>CSV</Button>
            <Button size="sm" icon={<Download className="h-3.5 w-3.5" />} onClick={() => exportRows("xlsx")}>Excel</Button></>}>
          <div className="flex flex-wrap items-end gap-2 border-b border-slate-100 p-3 dark:border-slate-800">
            <SearchInput value={search} onChange={(value) => { setSearch(value); setPage(1); }} placeholder="URL filtern…" />
            <Field label="Benchmark"><Select value={benchmark} onChange={(event) => { setBenchmark(event.target.value as Benchmark); setPage(1); }} className="w-auto">
              <option value="site">Gesamte Website</option><option value="directory">URL-Verzeichnis</option><option value="page_type">Seitentyp</option>
            </Select></Field>
            <Field label="To-do"><Select value={todo} onChange={(event) => { setTodo(event.target.value); setPage(1); }} className="w-auto"><option value="">Alle</option>{todoOptions.map((value) => <option key={value} value={value}>{value} ({run.data?.summary.todos?.[value] ?? 0})</option>)}</Select></Field>
            <Field label="Alter"><Select value={age} onChange={(event) => { setAge(event.target.value); setPage(1); }} className="w-auto"><option value="">Alle</option>{Object.entries(ageLabels).map(([value, label]) => <option key={value} value={value}>{label}</option>)}</Select></Field>
            <Field label="Daten"><Select value={complete} onChange={(event) => { setComplete(event.target.value); setPage(1); }} className="w-auto"><option value="">Alle</option><option value="true">vollständig</option><option value="false">mit Lücke</option></Select></Field>
          </div>
          {rows.isLoading ? <Spinner /> : rows.error ? <div className="p-3"><ErrorBox error={rows.error} onRetry={() => rows.refetch()} /></div>
            : <><DataTable columns={columns} rows={rows.data?.items ?? []} rowKey={(row) => row.id} sort={sort} order={order} onSort={toggleSort}
              empty={<EmptyState title="Keine passenden URLs" description="Filter zurücksetzen oder einen anderen Benchmark wählen." />} />
              <Pagination page={page} perPage={50} total={rows.data?.total ?? 0} onPage={setPage} /></>}
        </Card>
        {work.error && <ErrorBox error={work.error} />}
        {downloadError && <ErrorBox error={downloadError} />}
      </>}
    </>}
  </div>;
}
