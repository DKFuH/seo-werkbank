import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { FileDown, Play, Plus, Sparkles, Trash2, Users } from "lucide-react";
import { type FormEvent, type ReactNode, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { Bar, BarChart, CartesianGrid, Legend, ResponsiveContainer, Tooltip as ChartTooltip, XAxis, YAxis } from "recharts";
import {
  Badge, Button, Card, chartColors, type Column, DataBadge, DataTable, EmptyState, ErrorBox, Field, Input, NeedsCrawl, Notice, PageHeader, Pagination, ProgressBar, Select, Spinner, Stat, Url, useFilter
} from "../components/ui";
import { api, ApiError, errorMessage } from "../lib/api";
import { AiJobProgress, AiOutputLimitNotice, aiResultLabel, AiStoppedPartial, useAiJob, useAiResumeKey } from "../components/AiJob";
import { type Job, useJob, useSite } from "../lib/context";
import { fmtDate, fmtInt, fmtMs, fmtNum, fmtPct, shortUrl } from "../lib/format";
import { COMPETITOR_ORDERS, type CompetitorOrder, sortCompetitors } from "../lib/competitorSort";

function Chip({ children, title }: { children: ReactNode; title?: string }) {
  return <span title={title} className="inline-flex items-center gap-1 rounded-md border border-slate-200 bg-slate-50 px-1.5 py-0.5 text-xs text-slate-700 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-300">{children}</span>;
}

const METRICS: { key: string; label: string; help?: string; get: (p: any) => ReactNode }[] = [
  { key: "score", label: "Technischer Score", help: "Audit-Score des Crawls (0–100)", get: (p) => (p.score === null || p.score === undefined ? "–" : Math.round(p.score)) },
  { key: "urls_crawled", label: "Gecrawlte URLs", help: "Begrenzt durch das URL-Limit des Crawls", get: (p) => <>{fmtInt(p.urls_crawled)}{p.limit_reached && <span className="ml-1 text-xs text-amber-600 dark:text-amber-400" title="Der Crawl hat am URL-Limit gestoppt">Limit</span>}</> },
  { key: "indexable_pages", label: "Indexierbare Seiten", get: (p) => fmtInt(p.indexable_pages) },
  { key: "sitemap_urls", label: "Sitemap-URLs", get: (p) => fmtInt(p.sitemap_urls) },
  { key: "avg_word_count", label: "Ø Wortzahl", get: (p) => fmtInt(p.avg_word_count) },
  { key: "avg_title_length", label: "Ø Title-Länge", get: (p) => fmtInt(p.avg_title_length) },
  { key: "avg_description_length", label: "Ø Description-Länge", get: (p) => fmtInt(p.avg_description_length) },
  { key: "pages_missing_description", label: "Seiten ohne Description", get: (p) => fmtInt(p.pages_missing_description) },
  { key: "avg_internal_links_out", label: "Ø interne ausgehende Links", get: (p) => fmtNum(p.avg_internal_links_out) },
  { key: "avg_h2_per_page", label: "Ø H2 pro Seite", get: (p) => fmtNum(p.avg_h2_per_page) },
  { key: "avg_response_ms", label: "Ø Antwortzeit", get: (p) => fmtMs(p.avg_response_ms) },
  { key: "critical", label: "Kritische Befunde", get: (p) => fmtInt(p.issues_by_severity?.critical ?? 0) },
  { key: "high", label: "Hohe Befunde", get: (p) => fmtInt(p.issues_by_severity?.high ?? 0) },
  { key: "crawled_at", label: "Gecrawlt", get: (p) => fmtDate(p.crawled_at) },
];

const CHART_METRICS: [string, string][] = [
  ["score", "Score"], ["avg_title_length", "Ø Title-Länge"], ["avg_description_length", "Ø Description-Länge"],
  ["avg_internal_links_out", "Ø interne Links"], ["avg_h2_per_page", "Ø H2 / Seite"],
];

function AiPanel({ siteId }: { siteId: number }) {
  const run = useAiJob((task: string) => ({ task, site_id: siteId }), useAiResumeKey(`competitors:${siteId}`));
  return (
    <Card title="KI-Analyse" description="Vom eingerichteten KI-Anbieter aus den Vergleichsdaten dieser Seite erstellt."
      actions={<>
        <Button size="sm" icon={<Sparkles className="h-3.5 w-3.5" />} loading={run.isPending && run.variables === "content_gaps"} disabled={run.isPending} onClick={() => run.mutate("content_gaps")}>Inhaltslücken-Analyse</Button>
        <Button size="sm" icon={<Sparkles className="h-3.5 w-3.5" />} loading={run.isPending && run.variables === "competitor_analysis"} disabled={run.isPending} onClick={() => run.mutate("competitor_analysis")}>Wettbewerber-Zusammenfassung</Button>
      </>}>
      {run.isPending ? <AiJobProgress progress={run.progress} /> : run.error ? (
        <div className="space-y-2">
          <ErrorBox error={run.error} />
          <AiStoppedPartial progress={run.progress} />
          {run.error instanceof ApiError && run.error.status === 400 && (
            <p className="text-xs text-slate-500 dark:text-slate-400">KI-Funktionen sind optional und brauchen einen Anbieter. <Link to="/settings" className="font-medium text-brand-700 hover:underline dark:text-brand-300">In den Einstellungen einrichten</Link>.</p>
          )}
        </div>
      ) : run.data ? (
        <div className="space-y-3">
          {run.data.truncated && <AiOutputLimitNotice />}
          {run.data.portfolio_coverage && <Notice>
            Die Antwort berücksichtigt {run.data.portfolio_coverage.included} von {run.data.portfolio_coverage.measured} gecrawlten Wettbewerbern
            ({run.data.portfolio_coverage.total} im Portfolio).
          </Notice>}
          <div className="prose-ai whitespace-pre-wrap text-sm text-slate-700 dark:text-slate-300">{run.data.output}</div>
          <p className="border-t border-slate-100 pt-2 text-xs text-slate-500 dark:border-slate-800 dark:text-slate-400">{aiResultLabel(run.data)}. {run.data.grounding}</p>
        </div>
      ) : <p className="text-sm text-slate-500 dark:text-slate-400">Schriftliche Zusammenfassung der Themenlücken oder des Wettbewerbervergleichs anfordern.</p>}
    </Card>
  );
}

function CompetitorRow({ siteId, comp, onChanged, selected, onSelect }: { siteId: number; comp: any; onChanged: () => void; selected: boolean; onSelect: (() => void) | null }) {
  const [maxUrls, setMaxUrls] = useState(150);
  const [jobId, setJobId] = useState<number | null>(null);
  const [failure, setFailure] = useState<string | null>(null);
  const job = useJob(jobId, (j: Job) => {
    setJobId(null);
    setFailure(j.status === "failed" ? j.error ?? "Der Crawl ist fehlgeschlagen." : j.status === "cancelled" ? "Der Crawl wurde abgebrochen." : null);
    onChanged();
  });
  const crawl = useMutation({
    mutationFn: () => api.post(`/sites/${siteId}/competitors/${comp.id}/crawl`, { max_urls: maxUrls }),
    onSuccess: (c) => { setFailure(null); setJobId(c.job_id ?? null); onChanged(); },
  });
  const remove = useMutation({ mutationFn: () => api.del(`/sites/${siteId}/competitors/${comp.id}`), onSuccess: onChanged });
  const running = comp.crawl_running || !!jobId;
  const validMax = Number.isInteger(maxUrls) && maxUrls >= 1 && maxUrls <= 5000;

  return (
    <li className={`space-y-2 px-4 py-3 ${selected ? "bg-brand-50 shadow-[inset_3px_0_0] shadow-brand-500 dark:bg-brand-900/40" : ""}`}>
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="min-w-0">
          <div className="flex flex-wrap items-center gap-2">
            {onSelect ? (
              <button type="button" aria-pressed={selected} onClick={onSelect} title="Auswertung dieses Wettbewerbers anzeigen"
                className="text-left text-sm font-medium text-brand-700 hover:underline dark:text-brand-300">{comp.name}</button>
            ) : <span className="text-sm font-medium text-slate-900 dark:text-slate-100">{comp.name}</span>}
            {running ? <Badge tone="blue">Crawl läuft</Badge> : comp.profile ? <Badge tone="green">gecrawlt {fmtDate(comp.profile.crawled_at)}</Badge> : <Badge>nicht gecrawlt</Badge>}
            {comp.profile && <>
              <Chip title="Technischer Score">Score {comp.profile.score === null || comp.profile.score === undefined ? "–" : Math.round(comp.profile.score)}</Chip>
              {comp.profile.keyword_overlap && <Chip title="Themenüberschneidung">Überschneidung {fmtPct(comp.profile.keyword_overlap.overlap_share)}</Chip>}
              {comp.profile.keyword_overlap && <Chip title="Begriffe bei ihnen, nicht bei dir">Lücken {fmtInt((comp.profile.keyword_overlap.gaps ?? []).length)}</Chip>}
            </>}
          </div>
          <Url href={comp.url} className="text-xs" />
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <label className="flex items-center gap-1.5 text-xs text-slate-500 dark:text-slate-400">
            Max URLs
            <Input type="number" min={1} max={5000} value={maxUrls} onChange={(e) => setMaxUrls(Number(e.target.value))} className="h-8 w-20" aria-label={`Max. URLs für ${comp.name}`} />
          </label>
          <Button size="sm" icon={<Play className="h-3.5 w-3.5" />} loading={crawl.isPending} disabled={running || !validMax} onClick={() => crawl.mutate()}>{comp.profile ? "Neu crawlen" : "Crawlen"}</Button>
          <Button size="sm" variant="ghost" aria-label={`${comp.name} löschen`} loading={remove.isPending}
            onClick={() => { if (window.confirm(`Wettbewerber „${comp.name}“ samt Crawldaten löschen?`)) remove.mutate(); }}>
            <Trash2 className="h-4 w-4 text-red-600 dark:text-red-400" />
          </Button>
        </div>
      </div>
      {running && <ProgressBar value={job?.progress ?? 0} label={job?.message ?? "Crawlt schonend (reduzierte Parallelität)…"} />}
      {(crawl.error || remove.error || failure) && <ErrorBox error={crawl.error ?? remove.error ?? failure} />}
    </li>
  );
}

function OverlapCard({ comp, siteUrl }: { comp: any; siteUrl: string }) {
  const ov = comp.profile?.keyword_overlap;
  const opps: any[] = comp.profile?.content_opportunities ?? [];
  const [allGaps, setAllGaps] = useState(false);
  const [allOwn, setAllOwn] = useState(false);
  const [oppPage, setOppPage] = useState(1);
  const [shownOpps, oppFilter, filteringOpps] = useFilter(opps, () => setOppPage(1));
  if (!ov) return null;
  const ownTerms: any[] = ov.your_unique_terms ?? [];
  const oppPerPage = 10;
  const gaps: any[] = ov.gaps ?? [];
  const oppColumns: Column<any>[] = [
    { key: "page", header: "Wettbewerberseite", render: (o) => (
      <div className="max-w-md"><div className="text-slate-900 dark:text-slate-100">{o.title}</div><Url href={o.url} label={shortUrl(o.url, comp.url)} className="text-xs" /></div>
    ) },
    { key: "topics", header: "Dir fehlende Themen", render: (o) => <span className="flex max-w-sm flex-wrap gap-1">{(o.topics_you_lack ?? []).map((t: string) => <Chip key={t}>{t}</Chip>)}</span> },
    { key: "pr", header: "Interner PageRank", align: "right", tooltip: "Gewicht der Seite im internen Linkgraphen des Wettbewerbers, aus unserem Crawl berechnet",
      render: (o) => (o.internal_pagerank === null || o.internal_pagerank === undefined ? "–" : fmtNum(o.internal_pagerank, 4)) },
  ];
  return (
    <Card padded={false} title={<span className="inline-flex flex-wrap items-center gap-2">Themenüberschneidung mit {comp.name} <DataBadge kind="measured" /></span>} description={<Url href={comp.url} />}>
      <div className="space-y-4 p-4">
        <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
          <Stat label="Gemeinsame Begriffe" value={fmtInt(ov.shared_terms)} />
          <Stat label="Überschneidung" value={fmtPct(ov.overlap_share)} tooltip="Gemeinsame Begriffe geteilt durch alle unterschiedlichen Begriffe beider Websites" />
          <Stat label="Lückenbegriffe" value={fmtInt(gaps.length)} hint="Bei ihnen, nicht bei dir" />
          <Stat label="Deine eigenen Begriffe" value={fmtInt((ov.your_unique_terms ?? []).length)} hint="Bei dir, nicht bei ihnen" />
        </div>
        <Notice>{ov.method}</Notice>
        <div>
          <div className="mb-1.5 text-xs font-medium uppercase tracking-wide text-slate-500 dark:text-slate-400">Lücken: Begriffe auf 2+ ihrer Seiten, die in deinen Titles und H1 fehlen</div>
          {gaps.length ? (
            <div className="flex flex-wrap gap-1">
              {(allGaps ? gaps : gaps.slice(0, 30)).map((g) => <Chip key={g.term} title={`${g.competitor_pages} Wettbewerberseiten`}>{g.term} <span className="font-semibold tabular-nums">{g.competitor_pages}</span></Chip>)}
              {gaps.length > 30 && <button className="text-xs font-medium text-brand-700 hover:underline dark:text-brand-300" onClick={() => setAllGaps((a) => !a)}>{allGaps ? "Weniger anzeigen" : `+${gaps.length - 30} weitere`}</button>}
            </div>
          ) : <span className="text-sm text-slate-500 dark:text-slate-400">Keine Lückenbegriffe gefunden.</span>}
        </div>
        <div className="grid gap-4 md:grid-cols-2">
          <div>
            <div className="mb-1.5 text-xs font-medium uppercase tracking-wide text-slate-500 dark:text-slate-400">Deine eigenen Begriffe</div>
            {ownTerms.length ? <div className="flex flex-wrap gap-1">
              {(allOwn ? ownTerms : ownTerms.slice(0, 30)).map((g: any) => <Chip key={g.term} title={`${g.your_pages} deiner Seiten`}>{g.term} <span className="font-semibold tabular-nums">{g.your_pages}</span></Chip>)}
              {ownTerms.length > 30 && <button className="text-xs font-medium text-brand-700 hover:underline dark:text-brand-300" onClick={() => setAllOwn((a) => !a)}>{allOwn ? "Weniger anzeigen" : `+${ownTerms.length - 30} weitere`}</button>}
            </div>
              : <span className="text-sm text-slate-500 dark:text-slate-400">Keine.</span>}
          </div>
          <div>
            <div className="mb-1.5 text-xs font-medium uppercase tracking-wide text-slate-500 dark:text-slate-400">Häufigste gemeinsame Begriffe</div>
            {(ov.top_shared ?? []).length ? <div className="flex flex-wrap gap-1">{ov.top_shared.map((t: string) => <Chip key={t}>{t}</Chip>)}</div>
              : <span className="text-sm text-slate-500 dark:text-slate-400">Keine.</span>}
          </div>
        </div>
      </div>
      <div className="border-t border-slate-100 dark:border-slate-800">
        <div className="px-4 py-3">
          <h3 className="text-sm font-semibold text-slate-900 dark:text-slate-100">Inhaltschancen</h3>
          <p className="text-xs text-slate-500 dark:text-slate-400">Die intern am stärksten verlinkten Seiten des Wettbewerbers zu Themen, die in deinen Titles und H1 fehlen ({shortUrl(siteUrl)}).</p>
        </div>
        {oppFilter}
        <DataTable dense columns={oppColumns} rows={shownOpps.slice((oppPage - 1) * oppPerPage, oppPage * oppPerPage)} rowKey={(o) => o.url}
          empty={filteringOpps ? undefined : <EmptyState title="Keine Inhaltschancen" description="Keine Wettbewerberseite behandelt ein Zwei-Wort-Thema, das bei dir fehlt." />} />
        {shownOpps.length > oppPerPage && <Pagination page={oppPage} perPage={oppPerPage} total={shownOpps.length} onPage={setOppPage} />}
      </div>
    </Card>
  );
}

export default function Competitors() {
  const { site } = useSite();
  const qc = useQueryClient();
  const siteId = site?.id;
  const [name, setName] = useState("");
  const [url, setUrl] = useState("");
  const [pdfBusy, setPdfBusy] = useState(false);
  const [pdfError, setPdfError] = useState<string | null>(null);
  const [portfolioQuery, setPortfolioQuery] = useState("");
  const [portfolioOrder, setPortfolioOrder] = useState<CompetitorOrder>("added");
  const [onlyCrawled, setOnlyCrawled] = useState(false);
  const [detail, setDetail] = useState<{ siteId: number; id: number } | null>(null);
  const detailRef = useRef<HTMLDivElement>(null);
  const [portfolioPage, setPortfolioPage] = useState(1);
  const [comparisonSelection, setComparisonSelection] = useState<{ siteId: number; ids: number[] } | null>(null);

  const q = useQuery({
    queryKey: ["competitors", siteId],
    queryFn: () => api.get(`/sites/${siteId}/competitors`),
    enabled: !!siteId,
    refetchInterval: (query) => ((query.state.data?.competitors ?? []).some((c: any) => c.crawl_running) ? 4000 : false),
  });
  const refresh = () => void qc.invalidateQueries({ queryKey: ["competitors", siteId] });
  const add = useMutation({
    mutationFn: () => api.post(`/sites/${siteId}/competitors`, { name: name.trim() || null, url: url.trim() }),
    onSuccess: () => { setName(""); setUrl(""); refresh(); },
  });

  if (!site) return <NeedsCrawl hasSite={false} />;

  const data = q.data;
  const own = data?.site?.profile ?? null;
  const competitors: any[] = data?.competitors ?? [];
  const competitorLimit: number | undefined = data?.competitor_limit;
  const portfolioTerm = portfolioQuery.trim().toLocaleLowerCase("de");
  const portfolio = sortCompetitors(competitors.filter((c) => (!onlyCrawled || c.profile)
    && `${c.name} ${c.domain} ${c.url}`.toLocaleLowerCase("de").includes(portfolioTerm)), portfolioOrder);
  const portfolioPageSize = 10;
  const activePortfolioPage = Math.min(portfolioPage, Math.max(1, Math.ceil(portfolio.length / portfolioPageSize)));
  const visibleCompetitors = portfolio.slice((activePortfolioPage - 1) * portfolioPageSize, activePortfolioPage * portfolioPageSize);
  const profiled = competitors.filter((c) => c.profile);
  const profiledSorted = sortCompetitors(profiled, portfolioOrder);
  const detailComp = (detail?.siteId === site.id ? profiled.find((c) => c.id === detail.id) : undefined) ?? profiledSorted[0];
  const showDetail = (id: number, scroll: boolean) => {
    setDetail({ siteId: site.id, id });
    if (scroll) requestAnimationFrame(() => detailRef.current?.scrollIntoView({ behavior: "smooth", block: "start" }));
  };
  const comparisonLimit = 4;
  const profiledIds = new Set<number>(profiled.map((c) => c.id));
  const selectedIds: number[] = comparisonSelection?.siteId === site.id
    ? comparisonSelection.ids.filter((id) => profiledIds.has(id))
    : profiled.slice(0, comparisonLimit).map((c) => c.id);
  const toggleCompared = (id: number) => {
    const ids = selectedIds.includes(id) ? selectedIds.filter((current) => current !== id) : [...selectedIds, id].slice(0, comparisonLimit);
    setComparisonSelection({ siteId: site.id, ids });
  };
  const columnsData: { name: string; profile: any; own?: boolean }[] = [
    ...(own ? [{ name: data.site.name, profile: own, own: true }] : []),
    ...profiled.filter((c) => selectedIds.includes(c.id)).map((c) => ({ name: c.name, profile: c.profile })),
  ];
  const chartData = CHART_METRICS.map(([key, label]) => {
    const row: Record<string, any> = { metric: label };
    columnsData.forEach((c, i) => { row[`s${i}`] = c.profile[key] ?? 0; });
    return row;
  });
  const submit = (e: FormEvent) => { e.preventDefault(); if (url.trim()) add.mutate(); };
  const downloadPdf = async () => {
    setPdfBusy(true);
    setPdfError(null);
    try {
      await api.download(`/sites/${site.id}/competitors/report.pdf`, undefined, "competitors.pdf");
    } catch (e) {
      setPdfError(errorMessage(e));
    } finally {
      setPdfBusy(false);
    }
  };

  return (
    <div>
      <PageHeader title="Wettbewerber"
        description="Wettbewerber mit demselben Crawler wie die eigene Website crawlen und Messbares vergleichen: Struktur, Inhaltstiefe, Metadaten und Themenabdeckung."
        actions={<Button icon={<FileDown className="h-4 w-4" />} loading={pdfBusy} disabled={!own || !profiled.length} onClick={downloadPdf}>Portfolio als PDF</Button>} />

      <div className="space-y-4">
        {pdfError && <ErrorBox error={pdfError} />}
        {q.isLoading ? <Card><Spinner /></Card> : q.error ? <ErrorBox error={q.error} onRetry={() => q.refetch()} /> : data && (
          <>
            {(data.notes ?? []).length > 0 && (
              <Notice><ul className="list-disc space-y-0.5 pl-5">{data.notes.map((n: string) => <li key={n}>{n}</li>)}</ul></Notice>
            )}

            {!own && (
              <Card>
                <EmptyState title="Zuerst die eigene Website crawlen"
                  description={`Vergleiche, Themenüberschneidung und Inhaltschancen brauchen einen abgeschlossenen Crawl von ${site.name}. Wettbewerber kannst du unten schon anlegen und crawlen.`}
                  action={<Link to="/crawler" className="text-sm font-medium text-brand-700 hover:underline dark:text-brand-300">Zum Crawler</Link>} />
              </Card>
            )}

            <Card padded={false} title={`Wettbewerber (${competitors.length}${competitorLimit ? ` / ${competitorLimit}` : ""})`} description="Wettbewerber-Crawls überspringen externe Links und Bildprüfungen und laufen mit reduzierter Parallelität.">
              <form onSubmit={submit} className="flex flex-col gap-2 border-b border-slate-100 p-4 sm:flex-row sm:items-end dark:border-slate-800">
                <Field label="Name (optional)" className="sm:w-56">
                  <Input maxLength={255} value={name} onChange={(e) => setName(e.target.value)} placeholder="Standard: die Domain" />
                </Field>
                <Field label="Wettbewerber-URL" className="flex-1">
                  <Input required minLength={3} maxLength={2048} value={url} onChange={(e) => setUrl(e.target.value)} placeholder="https://wettbewerber.de" />
                </Field>
                <Button type="submit" variant="primary" icon={<Plus className="h-4 w-4" />} loading={add.isPending} disabled={!url.trim() || (competitorLimit !== undefined && competitors.length >= competitorLimit)}>Wettbewerber hinzufügen</Button>
              </form>
              {add.error && <div className="p-4 pb-0"><ErrorBox error={add.error} /></div>}
              {competitors.length ? (
                <>
                  <div className="grid gap-2 p-4 sm:grid-cols-[1fr_1fr_auto] sm:items-end">
                    <Field label="Wettbewerber suchen">
                      <Input value={portfolioQuery} onChange={(e) => { setPortfolioQuery(e.target.value); setPortfolioPage(1); }} />
                    </Field>
                    <Field label="Sortierung">
                      <Select value={portfolioOrder} onChange={(e) => { setPortfolioOrder(e.target.value as CompetitorOrder); setPortfolioPage(1); }}>
                        {COMPETITOR_ORDERS.map((o) => <option key={o.id} value={o.id}>{o.label}</option>)}
                      </Select>
                    </Field>
                    <label className="flex h-9 items-center gap-2 text-sm text-slate-600 dark:text-slate-300">
                      <input type="checkbox" checked={onlyCrawled} onChange={(e) => { setOnlyCrawled(e.target.checked); setPortfolioPage(1); }} />
                      Nur gecrawlte
                    </label>
                  </div>
                  {own && profiled.length > 0 && <p className="px-4 pb-2 text-xs text-slate-500 dark:text-slate-400">Auf einen Namen klicken, um die Themenauswertung dieses Wettbewerbers unten anzuzeigen.</p>}
                  {visibleCompetitors.length ? (
                    <ul className="divide-y divide-slate-100 dark:divide-slate-800">
                      {visibleCompetitors.map((c) => <CompetitorRow key={c.id} siteId={site.id} comp={c} onChanged={refresh}
                        selected={!!own && detailComp?.id === c.id} onSelect={own && c.profile ? () => showDetail(c.id, true) : null} />)}
                    </ul>
                  ) : <EmptyState title="Keine passenden Wettbewerber" description="Ändere den Suchbegriff, um weitere Einträge zu sehen." />}
                  <Pagination page={activePortfolioPage} perPage={portfolioPageSize} total={portfolio.length} onPage={setPortfolioPage} />
                </>
              ) : <EmptyState icon={<Users className="h-6 w-6" />} title="Noch keine Wettbewerber" description="URL eines Wettbewerbers hinzufügen und crawlen, um sein Profil aufzubauen." />}
            </Card>

            {!!profiled.length && <Card title="Wettbewerber für den Vergleich"
              description={`${selectedIds.length} von ${profiled.length} gecrawlten Wettbewerbern ausgewählt. Bis zu ${comparisonLimit} passen nebeneinander.`}>
              <details>
                <summary className="cursor-pointer rounded-lg px-2 py-1 text-sm font-medium text-brand-700 dark:text-brand-300">Vergleichsauswahl bearbeiten</summary>
                <div className="mt-2 grid max-h-56 gap-2 overflow-auto p-2 sm:grid-cols-2 lg:grid-cols-3">
                  {profiled.map((competitor) => <label key={competitor.id} className="flex items-start gap-2 text-sm">
                    <input type="checkbox" className="mt-0.5" checked={selectedIds.includes(competitor.id)}
                      disabled={selectedIds.length >= comparisonLimit && !selectedIds.includes(competitor.id)}
                      onChange={() => toggleCompared(competitor.id)} />
                    <span className="min-w-0 break-words">{competitor.name}</span>
                  </label>)}
                </div>
              </details>
            </Card>}

            {columnsData.length > 0 && (
              <Card padded={false} title={<span className="inline-flex items-center gap-2">Vergleich <DataBadge kind="measured" /></span>}
                description="Jeder Wert wird vom Crawler dieses Tools auf den erreichten indexierbaren Seiten gemessen.">
                {new Set(columnsData.map((c) => c.profile.score_version ?? 1)).size > 1 && <p className="px-3 py-2 text-xs text-slate-500">Die technischen Scores stammen aus unterschiedlichen Bewertungsmodellen und sind nicht direkt vergleichbar.</p>}
                <div className="overflow-x-auto">
                  <table className="w-full min-w-max border-collapse text-left text-sm">
                    <thead>
                      <tr className="border-b border-slate-200 bg-slate-50 text-xs uppercase tracking-wide text-slate-500 dark:border-slate-800 dark:bg-slate-900/60 dark:text-slate-400">
                        <th className="px-3 py-2 font-medium">Kennzahl</th>
                        {columnsData.map((c, i) => (
                          <th key={i} className="px-3 py-2 text-right font-medium">
                            <span className="inline-flex items-center gap-1.5">
                              <span className="h-2 w-2 rounded-full" style={{ background: chartColors[i % chartColors.length] }} />
                              {c.name}{c.own && <Badge tone="blue">du</Badge>}
                            </span>
                          </th>
                        ))}
                      </tr>
                    </thead>
                    <tbody>
                      {METRICS.map((m) => (
                        <tr key={m.key} className="border-b border-slate-100 last:border-0 dark:border-slate-800/70">
                          <td className="px-3 py-2 text-slate-600 dark:text-slate-300" title={m.help}>{m.label}</td>
                          {columnsData.map((c, i) => (
                            <td key={i} className={`px-3 py-2 text-right tabular-nums ${c.own ? "font-semibold text-slate-900 dark:text-slate-100" : "text-slate-700 dark:text-slate-300"}`}>{m.get(c.profile)}</td>
                          ))}
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </Card>
            )}

            {columnsData.length > 1 && (
              <Card title="Im direkten Vergleich" description="Score, Metadatenlängen (Zeichen) und Durchschnittswerte je Seite">
                <ResponsiveContainer width="100%" height={300}>
                  <BarChart data={chartData} margin={{ top: 8, right: 8, left: -12, bottom: 0 }}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#94a3b833" vertical={false} />
                    <XAxis dataKey="metric" tick={{ fontSize: 11, fill: "#94a3b8" }} interval={0} tickLine={false} />
                    <YAxis tick={{ fontSize: 11, fill: "#94a3b8" }} tickLine={false} axisLine={false} />
                    <ChartTooltip cursor={{ fill: "#94a3b81a" }} contentStyle={{ background: "#0f172a", border: "none", borderRadius: 8, color: "#f8fafc", fontSize: 12 }} />
                    <Legend wrapperStyle={{ fontSize: 12 }} />
                    {columnsData.map((c, i) => <Bar key={i} dataKey={`s${i}`} name={c.name} fill={chartColors[i % chartColors.length]} radius={[3, 3, 0, 0]} maxBarSize={28} />)}
                  </BarChart>
                </ResponsiveContainer>
              </Card>
            )}

            {own && detailComp && (
              <div ref={detailRef} className="scroll-mt-4 space-y-2">
                {profiled.length > 1 && (
                  <div className="flex flex-wrap items-center gap-2 text-sm text-slate-600 dark:text-slate-300">
                    <label htmlFor="competitor-detail">Auswertung für</label>
                    <Select id="competitor-detail" className="h-9 w-auto min-w-[14rem]" value={detailComp.id} onChange={(e) => showDetail(Number(e.target.value), false)}>
                      {profiledSorted.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
                    </Select>
                    <span className="text-xs text-slate-500 dark:text-slate-400">{profiled.length} gecrawlte Wettbewerber</span>
                  </div>
                )}
                <OverlapCard key={detailComp.id} comp={detailComp} siteUrl={site.url} />
              </div>
            )}
            {own && competitors.length > 0 && !profiled.length && (
              <Card><EmptyState title="Noch kein Wettbewerber gecrawlt" description="Neben einem Wettbewerber auf Crawlen klicken. Überschneidung und Inhaltschancen erscheinen nach Abschluss." /></Card>
            )}

            {(own || profiled.length > 0) && <AiPanel siteId={site.id} />}
          </>
        )}
      </div>
    </div>
  );
}
