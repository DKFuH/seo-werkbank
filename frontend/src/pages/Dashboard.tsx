import { useQuery } from "@tanstack/react-query";
import { AlertCircle, AlertTriangle, ArrowRight, Bell, CalendarDays, FileText, Globe, Layers, LineChart as TrendIcon, List, Loader2, RefreshCw } from "lucide-react";
import { Link } from "react-router-dom";
import {
  Area, AreaChart, Bar, BarChart, CartesianGrid, Cell, Legend, Pie, PieChart, ResponsiveContainer, Tooltip as ChartTooltip, XAxis, YAxis,
} from "recharts";
import AreaCards from "../components/AreaCards";
import StartSteps from "../components/StartSteps";
import { Badge, Card, EmptyState, ErrorBox, PageHeader, ProgressBar, ScoreRing, SeverityBadge, Spinner, Url } from "../components/ui";
import { api } from "../lib/api";
import { type Site, useSite } from "../lib/context";
import { fmtDate, fmtDateTime, fmtInt, fmtPct, SEVERITIES, SEVERITY_COLOR, timeAgo, titleCase } from "../lib/format";

const tooltipStyle = { background: "#0f172a", border: "none", borderRadius: 8, color: "#f1f5f9", fontSize: 12 };
const axisTick = { fontSize: 11, fill: "#94a3b8" };
const STATUS_CLASS_COLOR: Record<string, string> = { "2xx": "#16a34a", "3xx": "#167dd5", "4xx": "#ea580c", "5xx": "#dc2626", error: "#991b1b", blocked: "#64748b" };
const STATUS_LABELS: Record<string, string> = { "2xx": "2xx (OK)", "3xx": "3xx (Weiterleitung)", "4xx": "4xx (Clientfehler)", "5xx": "5xx (Serverfehler)", error: "Fehler", blocked: "Blockiert" };
const JOB_TONE: Record<string, string> = { completed: "green", running: "blue", queued: "gray", failed: "red", cancelled: "amber" };
const linkClass = "text-sm font-medium text-brand-700 hover:underline dark:text-brand-300";

function SectionTitle({ title, description }: { title: string; description?: string }) {
  return (
    <div className="mb-3">
      <h2 className="text-sm font-semibold text-slate-900 dark:text-slate-100">{title}</h2>
      {description && <p className="text-xs text-slate-500 dark:text-slate-400">{description}</p>}
    </div>
  );
}

function ChartHeading({ icon: Icon, title, description }: { icon: typeof TrendIcon; title: string; description: string }) {
  return (
    <header className="mb-3 flex items-start gap-3">
      <Icon className="mt-0.5 h-5 w-5 shrink-0 text-brand-700 dark:text-brand-300" aria-hidden="true" />
      <div>
        <h2 className="text-lg font-bold tracking-tight">{title}</h2>
        <p className="text-sm text-slate-600 dark:text-slate-300">{description}</p>
      </div>
    </header>
  );
}

function SiteCard({ s, selected, onSelect }: { s: Site; selected: boolean; onSelect: () => void }) {
  const sev = s.last_crawl?.issues_by_severity;
  return (
    <div className={`rounded-xl border bg-white p-4 shadow-sm transition dark:bg-slate-900 ${selected ? "border-brand-500 ring-1 ring-brand-500/30 dark:border-brand-400" : "border-slate-200 dark:border-slate-800"}`}>
      <div className="flex items-start gap-4">
        <ScoreRing score={s.last_crawl?.score} size={76} />
        <div className="min-w-0 flex-1">
          <div className="flex items-center gap-2">
            <h3 className="truncate text-sm font-semibold text-slate-900 dark:text-slate-100">{s.name}</h3>
            {selected && <Badge tone="blue">ausgewählt</Badge>}
          </div>
          <div className="truncate text-xs text-slate-500 dark:text-slate-400">{s.domain}</div>
          <div className="mt-2 flex flex-wrap gap-1">
            {sev ? SEVERITIES.map((k) => (
              <span key={k} title={`Befunde: ${titleCase(k)}`} className="inline-flex items-center gap-1 rounded-md bg-slate-100 px-1.5 py-0.5 text-xs tabular-nums text-slate-700 dark:bg-slate-800 dark:text-slate-300">
                <span className="h-1.5 w-1.5 rounded-full" style={{ background: SEVERITY_COLOR[k] }} />{fmtInt(sev[k] ?? 0)}
              </span>
            )) : <span className="text-xs text-slate-500 dark:text-slate-400">Noch kein abgeschlossener Crawl</span>}
          </div>
        </div>
      </div>
      <div className="mt-3 flex items-center justify-between gap-2 border-t border-slate-100 pt-3 text-xs text-slate-500 dark:border-slate-800 dark:text-slate-400">
        {s.active_crawl ? (
          <Link to="/crawler" onClick={onSelect} className="inline-flex items-center gap-1.5 font-medium text-brand-700 hover:underline dark:text-brand-300">
            <Loader2 className="h-3.5 w-3.5 animate-spin" /> crawlt…
          </Link>
        ) : <span>Letzter Crawl: {s.last_crawl ? timeAgo(s.last_crawl.finished_at) : "nie"}</span>}
        {selected ? <Link to={s.last_crawl ? "/audit" : "/crawler"} className="font-medium text-brand-700 hover:underline dark:text-brand-300">{s.last_crawl ? "Audit öffnen" : "Crawl starten"}</Link>
          : <button onClick={onSelect} className="font-medium text-brand-700 hover:underline dark:text-brand-300">Auswählen</button>}
      </div>
    </div>
  );
}

function Overview({ site }: { site: Site }) {
  const q = useQuery({ queryKey: ["overview", site.id], queryFn: () => api.get(`/sites/${site.id}/overview`), refetchInterval: site.active_crawl ? 5000 : false });
  const crawlId: number | undefined = q.data?.latest?.id;
  const issues = useQuery<{ groups: { id: string; severity: string; title: string; count: number }[] }>({
    queryKey: ["issues", crawlId], queryFn: () => api.get(`/crawls/${crawlId}/issues`), enabled: crawlId !== undefined,
  });
  if (q.isLoading) return <Card><Spinner /></Card>;
  if (q.error) return <ErrorBox error={q.error} onRetry={() => q.refetch()} />;
  const latest = q.data.latest;
  const stats: Record<string, any> = latest?.stats ?? {};
  const sev = stats.issues_by_severity ?? {};
  const history: any[] = (q.data.history ?? []).map((h: any) => ({ ...h, label: h.date ? fmtDate(h.date) : `Crawl ${h.number ?? h.id}` }));
  const scoreVersion = stats.score_version ?? 1;
  const scoreHistory = history.filter((h) => (h.score_version ?? 1) === scoreVersion);
  const statusData = Object.entries(stats.status_classes ?? {}).map(([name, value]) => ({ name, value: Number(value) })).sort((a, b) => a.name.localeCompare(b.name));
  const score: number | null = latest?.score ?? null;
  const totalStatuses = statusData.reduce((sum, status) => sum + status.value, 0);
  const priorityIssues = (issues.data?.groups ?? [])
    .filter((issue) => issue.severity === "critical" || issue.severity === "high")
    .sort((a, b) => a.severity === b.severity ? b.count - a.count : a.severity === "critical" ? -1 : 1)
    .slice(0, 4);

  if (!latest) {
    return (
      <Card title={site.name}>
        <EmptyState title={site.active_crawl ? "Erster Crawl läuft" : "Noch kein abgeschlossener Crawl"}
          description={site.active_crawl ? "Score, Befunde und Diagramme erscheinen, sobald der Crawl fertig ist." : "Starte einen Crawl, um Score, Befunde und Trends dieser Website zu sehen."}
          action={<Link to="/crawler" className={linkClass}>{site.active_crawl ? "Fortschritt ansehen" : "Zum Crawler"}</Link>} />
      </Card>
    );
  }
  return (
    <div className="dashboard-overview space-y-6">
      <div className="grid items-center gap-5 py-2 xl:grid-cols-[minmax(0,1fr)_minmax(16rem,32%)]">
        <div className="flex items-center gap-4 sm:gap-6">
          <div className="dashboard-score hidden shrink-0 sm:block"><ScoreRing label="von 100" score={score} size={164} /></div>
          <div className="shrink-0 sm:hidden"><ScoreRing label="von 100" score={score} size={82} /></div>
          <div className="min-w-0 sm:border-l sm:border-slate-200 sm:py-2 sm:pl-6 dark:sm:border-slate-700">
            <h2 className="text-xl font-bold tracking-tight sm:text-2xl">{site.name}</h2>
            <Url href={site.url} label={site.domain} />
            <p className="mt-3 flex items-start gap-2 text-sm text-slate-600 dark:text-slate-300" title={fmtDateTime(latest.finished_at)}>
              <RefreshCw className="mt-0.5 h-4 w-4 shrink-0" />Letzter Crawl · {timeAgo(latest.finished_at)}
            </p>
            {site.active_crawl && <Link to="/crawler" className={linkClass}>Laufenden Crawl ansehen</Link>}
          </div>
        </div>
        <div className="grid gap-2 sm:grid-cols-2 xl:grid-cols-1">
          {(sev.critical ?? 0) > 0 && <Link className="dashboard-action bg-brand-600 text-white hover:bg-brand-700" to="/audit?severity=critical">
            <AlertTriangle className="h-5 w-5 shrink-0" />{fmtInt(sev.critical)} kritische {sev.critical === 1 ? "Befund" : "Befunde"} anzeigen<ArrowRight className="ml-auto h-4 w-4 shrink-0" />
          </Link>}
          <Link className="dashboard-action bg-slate-100 hover:bg-slate-200 dark:bg-slate-800 dark:hover:bg-slate-700" to="/audit">
            <List className="h-5 w-5 shrink-0" />Alle Befunde anzeigen<ArrowRight className="ml-auto h-4 w-4 shrink-0" />
          </Link>
        </div>
      </div>
      <div className="grid grid-cols-2 gap-y-4 rounded-2xl bg-brand-50/75 p-4 sm:grid-cols-4 dark:bg-brand-900/25">
        {[
          { icon: AlertTriangle, label: "Kritische Befunde", value: sev.critical ?? 0, tone: "text-red-700 dark:text-red-400" },
          { icon: AlertCircle, label: "Hohe Priorität", value: sev.high ?? 0, tone: "text-amber-700 dark:text-amber-400" },
          { icon: FileText, label: "Indexierbare Seiten", value: stats.indexable_pages, tone: "" },
          { icon: Globe, label: "Gecrawlte URLs", value: stats.total_urls ?? latest.pages_crawled, tone: "text-brand-700 dark:text-brand-300" },
        ].map(({ icon: Icon, label, value, tone }, index) => (
          <div key={label} className={`min-w-0 px-2 sm:px-4 ${index ? "sm:border-l sm:border-brand-200 dark:sm:border-slate-700" : ""}`}>
            <div className={`flex items-center gap-2 text-2xl font-bold tabular-nums ${tone}`}><Icon className="h-5 w-5 shrink-0" />{fmtInt(value)}</div>
            <div className="mt-0.5 text-sm font-medium">{label}</div>
          </div>
        ))}
      </div>

      <div className="grid gap-6 xl:grid-cols-2 xl:divide-x xl:divide-slate-200 dark:xl:divide-slate-700">
        <section className="min-w-0">
          <ChartHeading icon={TrendIcon} title="Score-Entwicklung" description="Website-Score je abgeschlossenem Crawl" />
          {scoreHistory.length !== history.length && <p className="text-xs text-slate-500">Ältere Crawls mit anderem Bewertungsmodell sind im Trend ausgeblendet.</p>}
          {scoreHistory.length < 2 ? <EmptyState title="Zu wenig vergleichbarer Verlauf" description="Der Trend erscheint nach dem zweiten Crawl mit demselben Bewertungsmodell." /> : (
            <ResponsiveContainer width="100%" height={175}>
              <AreaChart data={scoreHistory} margin={{ top: 8, right: 12, bottom: 4, left: -16 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#94a3b833" vertical={false} />
                <XAxis dataKey="label" tick={axisTick} minTickGap={24} />
                <YAxis domain={[0, 100]} tick={axisTick} />
                <ChartTooltip contentStyle={tooltipStyle} />
                <Area type="monotone" dataKey="score" name="Score" stroke="#167dd5" fill="#167dd5" fillOpacity={0.10} strokeWidth={2} dot={{ r: 3 }} connectNulls />
              </AreaChart>
            </ResponsiveContainer>
          )}
        </section>
        <section className="min-w-0 xl:pl-6">
          <ChartHeading icon={Layers} title="HTTP-Status der gecrawlten URLs" description="Statuscodes im letzten Crawl" />
          {!totalStatuses ? <EmptyState title="Keine Daten" /> : (
            <div className="flex flex-wrap items-center justify-center gap-3 sm:flex-nowrap sm:justify-start">
              <div className="relative w-[152px] shrink-0">
              <ResponsiveContainer width="100%" height={152}>
              <PieChart>
                <Pie data={statusData} dataKey="value" nameKey="name" innerRadius={47} outerRadius={69} paddingAngle={2} stroke="none">
                  {statusData.map((d) => <Cell key={d.name} fill={STATUS_CLASS_COLOR[d.name] ?? "#64748b"} />)}
                </Pie>
                <ChartTooltip contentStyle={tooltipStyle} itemStyle={{ color: "#f1f5f9" }} />
              </PieChart>
              </ResponsiveContainer>
              <div className="pointer-events-none absolute inset-0 grid place-content-center text-center"><strong className="text-xl tabular-nums">{fmtInt(totalStatuses)}</strong><span className="text-xs text-slate-500 dark:text-slate-400">URLs</span></div>
              </div>
              <ul className="min-w-0 flex-1 space-y-1.5 text-sm">
                {statusData.map(({ name, value }) => <li key={name} className="flex items-center gap-2">
                  <span className="h-2 w-2 shrink-0 rounded-full" style={{ backgroundColor: STATUS_CLASS_COLOR[name] ?? "#64748b" }} />
                  <span>{STATUS_LABELS[name] ?? name}</span><span className="ml-auto shrink-0 tabular-nums text-slate-600 dark:text-slate-300">{fmtInt(value)} ({fmtPct(value / totalStatuses)})</span>
                </li>)}
              </ul>
            </div>
          )}
        </section>
      </div>

      <section>
        <ChartHeading icon={AlertTriangle} title="Wichtigste Befunde" description="Kritische Befunde und Befunde mit hoher Priorität aus dem letzten Crawl" />
        {issues.isPending ? <Spinner /> : issues.error ? <ErrorBox error={issues.error} onRetry={() => issues.refetch()} /> : priorityIssues.length ? (
          <ul className="divide-y divide-slate-200 dark:divide-slate-800">
            {priorityIssues.map((issue) => <li key={issue.id}>
              <Link to={`/audit/issues/${issue.id}`} className="flex flex-wrap items-center gap-x-3 gap-y-1 rounded-lg px-2 py-2.5 text-sm hover:bg-brand-50 dark:hover:bg-brand-900/25">
                <SeverityBadge severity={issue.severity} />
                <span className="min-w-0 flex-1 basis-40 font-medium">{issue.title}</span>
                <span className="text-xs text-slate-600 dark:text-slate-300">{fmtInt(issue.count)} betroffen</span><ArrowRight className="h-4 w-4 shrink-0" />
              </Link>
            </li>)}
          </ul>
        ) : <p className="px-2 py-3 text-sm text-slate-600 dark:text-slate-300">Keine kritischen Befunde oder Befunde mit hoher Priorität.</p>}
        <Link to="/audit" className={`mt-3 inline-flex items-center gap-2 ${linkClass}`}>Zum Website-Audit <ArrowRight className="h-4 w-4" /></Link>
      </section>

      <Card title="Befunde nach Schweregrad im Verlauf" description="Anzahl der Befunde je abgeschlossenem Crawl">
        {!history.length ? <EmptyState title="Keine Daten" /> : (
          <ResponsiveContainer width="100%" height={240}>
            <BarChart data={history} margin={{ top: 8, right: 12, bottom: 4, left: -8 }}>
              <CartesianGrid strokeDasharray="3 3" stroke="#94a3b833" vertical={false} />
              <XAxis dataKey="label" tick={axisTick} minTickGap={24} />
              <YAxis allowDecimals={false} tick={axisTick} />
              <ChartTooltip contentStyle={tooltipStyle} cursor={{ fill: "#94a3b81a" }} />
              <Legend iconType="circle" iconSize={8} wrapperStyle={{ fontSize: 12 }} />
              {SEVERITIES.map((s) => <Bar key={s} dataKey={s} name={titleCase(s)} stackId="sev" fill={SEVERITY_COLOR[s]} maxBarSize={48} />)}
            </BarChart>
          </ResponsiveContainer>
        )}
      </Card>
    </div>
  );
}

type RankingCandidate = { id: string; title: string; description: string; target_url: string; ranking: { position: number; impressions: number } };
function RankingOpportunities({ site }: { site: Site }) {
  const q = useQuery<{ ranking_opportunities: RankingCandidate[]; prerequisites: { key: string }[] }>({
    queryKey: ["priorities", site.id], queryFn: () => api.get(`/sites/${site.id}/priorities`, { include_hidden: true }),
  });
  return <Card title="Ranking-Chancen & nächste Schritte" description="Messwerte aus der Search Console und konkrete Prüfhinweise. Ein Rankinggewinn ist nicht garantiert."
    actions={<Link to="/priorities" className={linkClass}>Alle Prioritäten</Link>}>
    {q.isLoading ? <Spinner /> : q.error ? <ErrorBox error={q.error} onRetry={() => q.refetch()} /> : q.data?.ranking_opportunities.length ?
      <ul className="space-y-4">{q.data.ranking_opportunities.slice(0, 3).map((item) => <li key={item.id} className="border-b border-slate-100 pb-3 last:border-0 dark:border-slate-800">
        <Link to={`/priorities#ranking-${item.id}`} className={linkClass}>{item.title}</Link>
        <p className="break-all text-xs text-slate-500">{item.target_url}</p>
        <p className="text-sm">Position {item.ranking.position} · {fmtInt(item.ranking.impressions)} Impressionen</p>
        <p className="text-sm text-slate-600 dark:text-slate-300">{item.description}</p>
      </li>)}</ul> : <p className="text-sm text-slate-600 dark:text-slate-300">{q.data?.prerequisites.some((item) => item.key === "setup:gsc") ? <><Link className={linkClass} to="/search-console">Search Console verbinden oder Query-URL-Daten importieren</Link>, um Ranking-Chancen zu erkennen.</> : "Zurzeit keine offenen Ranking-Chancen in den verfügbaren Daten."}</p>}
  </Card>;
}

export default function Dashboard() {
  const { site, setSiteId } = useSite();
  const q = useQuery({
    queryKey: ["dashboard"],
    queryFn: () => api.get("/dashboard"),
    refetchInterval: (query) => {
      const d = query.state.data;
      return d && (d.sites.some((s: Site) => s.active_crawl) || d.jobs.some((j: any) => j.status === "running" || j.status === "queued")) ? 4000 : false;
    },
  });

  if (q.isLoading) return <Spinner />;
  if (q.error) return <><PageHeader title="Start" /><ErrorBox error={q.error} onRetry={() => q.refetch()} /></>;
  const sites: Site[] = q.data.sites;
  const alerts: any[] = q.data.alerts;
  const jobs: any[] = q.data.jobs;

  if (!sites.length) {
    return (
      <>
        <PageHeader title="Start" description="Hier beginnt es: fünf Schritte, der erste dauert eine Minute." />
        <StartSteps />
      </>
    );
  }

  return (
    <>
      <header className="mb-6 flex flex-wrap items-start justify-between gap-3">
        <div>
          <h1 className="text-3xl font-bold tracking-tight">Start</h1>
          <p className="mt-1 text-sm text-slate-600 sm:text-base dark:text-slate-300">Website-Zustand, wichtigste Befunde und Entwicklung auf einen Blick.</p>
        </div>
        {site?.last_crawl?.finished_at && <span className="flex items-center gap-2 text-sm text-slate-600 dark:text-slate-300"><CalendarDays className="h-4 w-4" />Stand: {fmtDate(site.last_crawl.finished_at)}</span>}
      </header>
      <div className="space-y-8">
        {site && <StartSteps key={site.id} site={site} />}
        {site && <Overview site={site} />}
        {site && <RankingOpportunities site={site} />}
        {site && <AreaCards site={site} />}

        {sites.length > 1 && (
          <section>
            <SectionTitle title="Alle Websites" description="Zum Wechseln eine Website auswählen" />
            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-3">
              {sites.map((s) => <SiteCard key={s.id} s={s} selected={site?.id === s.id} onSelect={() => setSiteId(s.id)} />)}
            </div>
          </section>
        )}

        <Link to="/sites" className={`inline-flex items-center gap-2 ${linkClass}`}><Globe className="h-4 w-4" />Websites verwalten</Link>

        <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
          <Card title="Neueste Meldungen" padded={false} actions={<Link to="/monitoring" className={linkClass}>Alle Meldungen</Link>}>
            {!alerts.length ? <EmptyState icon={<Bell className="h-6 w-6" />} title="Keine Meldungen" description="Meldungen der Monitore erscheinen hier, wenn sich auf deinen Websites etwas ändert." /> : (
              <ul className="divide-y divide-slate-100 dark:divide-slate-800">
                {alerts.map((a) => (
                  <li key={a.id} className="flex items-start gap-3 px-4 py-2.5">
                    <SeverityBadge severity={a.severity} />
                    <div className="min-w-0 flex-1">
                      <div className={`break-words text-sm ${a.read ? "text-slate-600 dark:text-slate-400" : "font-medium text-slate-900 dark:text-slate-100"}`}>{a.title}</div>
                      <div className="text-xs text-slate-500 dark:text-slate-400">{a.site ?? "Unbekannte Website"} · {timeAgo(a.created_at)}</div>
                    </div>
                    {!a.read && <span className="mt-1.5 h-2 w-2 shrink-0 rounded-full bg-brand-500" title="Ungelesen" />}
                  </li>
                ))}
              </ul>
            )}
          </Card>
          <Card title="Letzte Aufgaben" description="Hintergrundarbeit wie Crawls und Importe" padded={false}>
            {!jobs.length ? <EmptyState title="Noch keine Aufgaben" description="Crawls und andere Hintergrundaufgaben werden hier aufgeführt." /> : (
              <ul className="divide-y divide-slate-100 dark:divide-slate-800">
                {jobs.map((j) => (
                  <li key={j.id} className="px-4 py-2.5">
                    <div className="flex items-center gap-2">
                      <span className="text-sm font-medium text-slate-900 dark:text-slate-100">{titleCase(j.kind)}</span>
                      <Badge tone={JOB_TONE[j.status] ?? "gray"}>{titleCase(j.status)}</Badge>
                      <span className="ml-auto whitespace-nowrap text-xs text-slate-500 dark:text-slate-400">{timeAgo(j.finished_at ?? j.created_at)}</span>
                    </div>
                    {j.status === "running" ? <div className="mt-1.5"><ProgressBar value={j.progress ?? 0} label={j.message ?? "Läuft…"} /></div>
                      : (j.error || j.message) && <div className={`mt-0.5 break-words text-xs ${j.error ? "text-red-600 dark:text-red-400" : "text-slate-500 dark:text-slate-400"}`}>{j.error ?? j.message}</div>}
                  </li>
                ))}
              </ul>
            )}
          </Card>
        </div>
      </div>
    </>
  );
}
