import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../lib/api";
import { useJobQuery } from "../lib/context";
import { fmtDateTime, fmtInt } from "../lib/format";
import { AiResult } from "../pages/IssueDetail";
import { useAiJob, useAiResumeKey } from "./AiJob";
import { Badge, Button, Card, EmptyState, ErrorBox, Field, Notice, ProgressBar, SearchInput, Select, Spinner } from "./ui";

type Traffic = { source: string; metric: string; days: number; warnings: string[] };
type Candidates = Traffic & { browser_available: boolean; crawl_id: number | null; total: number;
  items: { url: string; title: string | null; inlinks: number; visits: number | null }[] };
type Run = { id: number; job_id: number | null; status: string; error: string | null; created_at: string;
  summary: Partial<Traffic> & { pages?: number; pages_with_errors?: number; device_focus?: DeviceFocus; dynamic_wait_seconds?: number } };
type Finding = { code: string; status: "issue" | "ok" | "unknown"; title: string; detail: string };
type PageResult = { id: number; url: string; title: string | null; visits: number | null; error: string | null;
  findings: Partial<Record<Viewport, Finding[]>>;
  comparison?: { comparable: number; resolved: number; new: number;
    changes: { viewport: Viewport; code: string; title: string; change: "resolved" | "new" }[] } | null };
type Viewport = "mobile" | "desktop";
type DeviceFocus = "neutral" | Viewport;
const INTENTS = { informational: "Information", commercial: "Vergleich / Kaufvorbereitung",
  transactional: "Transaktion / Anfrage", navigational: "Navigation", unknown: "Unbekannt" };
const FOCUS_LABELS: Record<DeviceFocus, string> = { neutral: "Gleichwertig", mobile: "Handy bevorzugen", desktop: "Desktop bevorzugen" };

const MAX_PAGES = 25;
const PRESELECTED = 10;
const SOURCES: Record<string, string> = { matomo: "Matomo", ga4: "GA4", gsc: "Search Console" };
const VIEWS: Record<Viewport, string> = { mobile: "Handy", desktop: "Desktop" };
const STATUS: Record<string, string> = { queued: "wartet", running: "läuft", completed: "abgeschlossen", failed: "fehlgeschlagen", cancelled: "abgebrochen" };
const GUIDE = "https://github.com/DKFuH/seo-werkbank/blob/main/docs/TECHNICAL_DIAGNOSTICS.md";
const isActive = (run?: Run) => run?.status === "queued" || run?.status === "running";

function trafficLabel(t: Partial<Traffic>) {
  return !t.source || t.source === "none" || !t.metric ? "Keine Besucherdaten"
    : `${SOURCES[t.source] ?? t.source} · ${t.metric} · letzte ${t.days} Tage`;
}

function Warnings({ items }: { items?: string[] }) {
  return items?.length ? <Notice tone="warn">{items.join(" · ")}</Notice> : null;
}

/** The app's Content-Security-Policy allows data: images but no blob: ones. */
function dataUrl(blob: Blob): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(reader.result as string);
    reader.onerror = () => reject(reader.error);
    reader.readAsDataURL(blob);
  });
}

function Screenshot({ siteId, page, view }: { siteId: number; page: PageResult; view: Viewport }) {
  const image = useQuery({
    queryKey: ["cro-screenshot", page.id, view], staleTime: Infinity,
    queryFn: async () => dataUrl(await api.blob(`/sites/${siteId}/cro/results/${page.id}/screenshot/${view}`)),
  });
  if (image.error) return <ErrorBox error={image.error} />;
  return <figure className={view === "mobile" ? "w-40 shrink-0" : "min-w-0 flex-1"}>
    {image.data ? <img src={image.data} alt={`Erster Bildschirm ${view === "mobile" ? "auf dem Handy" : "am Desktop"}: ${page.title || page.url}`}
      className="w-full rounded border border-slate-200 dark:border-slate-700" /> : <Spinner />}
    <figcaption className="mt-1 text-xs text-slate-500">{VIEWS[view]}</figcaption>
  </figure>;
}

function PageDetails({ siteId, page }: { siteId: number; page: PageResult }) {
  const ai = useAiJob(() => ({ task: "cro_assessment", site_id: siteId, cro_result_id: page.id }), useAiResumeKey(`cro:${page.id}`));
  const views = (Object.keys(VIEWS) as Viewport[]).filter((view) => page.findings[view]);
  return <div className="mt-3 space-y-3">
    <div className="flex flex-wrap items-start gap-4">
      {views.map((view) => <Screenshot key={view} siteId={siteId} page={page} view={view} />)}
    </div>
    <div>
      <Button size="sm" disabled={ai.isPending} onClick={() => ai.mutate()}>KI-Bewertung anfordern</Button>
      <p className="mt-1 text-xs text-slate-500">Sendet den gespeicherten Seitentext und die Befunde an den eingerichteten KI-Anbieter, keine Screenshots.</p>
    </div>
    <AiResult run={ai} title="KI-Bewertung der Texte" />
  </div>;
}

/** One line per finding, with the views it applies to. */
function mergeFindings(page: PageResult) {
  const merged = new Map<string, Finding & { views: string[] }>();
  for (const view of Object.keys(VIEWS) as Viewport[]) {
    for (const finding of page.findings[view] ?? []) {
      // Same rule may have different measured evidence per viewport.
      const key = `${finding.code}:${finding.status}:${finding.detail}`;
      const entry = merged.get(key) ?? { ...finding, views: [] };
      entry.views.push(VIEWS[view]);
      merged.set(key, entry);
    }
  }
  return [...merged.values()];
}

function ResultPage({ siteId, page, metric }: { siteId: number; page: PageResult; metric?: string }) {
  const [open, setOpen] = useState(false);
  const findings = mergeFindings(page);
  const shown = findings.filter((f) => f.status !== "ok");
  const passed = findings.length - shown.length;
  return <div className="border-t border-slate-100 py-4 first:border-t-0 dark:border-slate-800">
    <h3 className="break-words text-sm font-semibold">{page.title || page.url}</h3>
    <p className="break-all text-xs text-slate-500">{page.url} · {page.visits === null ? "keine Besucherdaten" : `${fmtInt(page.visits)} ${metric ?? ""}`}</p>
    {page.error && <p className="mt-2 text-sm text-red-700 dark:text-red-300">{page.error}</p>}
    <ul className="mt-2 space-y-2">
      {shown.map((f) => <li key={f.code + f.status + f.detail} className="text-sm">
        <Badge tone={f.status === "issue" ? "amber" : "gray"}>{f.status === "issue" ? "Befund" : "nicht prüfbar"}</Badge>{" "}
        <strong>{f.title}</strong> <span className="text-xs text-slate-500">({f.views.join(", ")})</span>
        <span className="block text-xs text-slate-500">{f.detail}</span>
      </li>)}
    </ul>
    {page.comparison && page.comparison.comparable > 0 && <div className="mt-2 rounded border border-slate-200 p-2 text-sm dark:border-slate-800">
      <strong>Vergleich mit vorherigem Prüflauf</strong>
      <p className="text-xs">{page.comparison.comparable} vergleichbare Prüfungen · {page.comparison.resolved} behoben · {page.comparison.new} neu</p>
      {page.comparison.changes.map((c) => <p key={c.viewport + c.code} className="text-xs">
        {c.change === "resolved" ? "Behoben" : "Neu"} · {VIEWS[c.viewport]} · {c.title}
      </p>)}
    </div>}
    {passed > 0 && <p className="mt-2 text-xs text-slate-500">{passed} {passed === 1 ? "Prüfung" : "Prüfungen"} ohne Befund</p>}
    {findings.length > 0 && <Button size="sm" className="mt-2" aria-expanded={open} onClick={() => setOpen(!open)}>Screenshots und KI-Bewertung</Button>}
    {open && <PageDetails siteId={siteId} page={page} />}
  </div>;
}

function Results({ siteId, runs }: { siteId: number; runs: Run[] }) {
  const [chosen, setChosen] = useState<number>();
  useEffect(() => setChosen(undefined), [runs[0].id]); // a new run takes over the view
  const run = runs.find((r) => r.id === chosen) ?? runs[0];
  const job = useJobQuery(isActive(run) ? run.job_id : undefined);
  const cancel = useMutation({ mutationFn: () => api.post(`/jobs/${run.job_id}/cancel`) });
  const detail = useQuery<Run & { items: PageResult[]; comparison_run_id?: number | null }>({
    queryKey: ["cro-run", run.id, run.status], enabled: !isActive(run),
    queryFn: () => api.get(`/sites/${siteId}/cro/runs/${run.id}`),
  });
  const hasIssues = detail.data?.items.some((p) => Object.values(p.findings).some((list) => list?.some((f) => f.status === "issue")));
  return <Card title="Ergebnis des Seitenchecks" actions={runs.length > 1 &&
    <Select aria-label="Prüflauf" className="w-auto" value={run.id} onChange={(e) => setChosen(Number(e.target.value))}>
      {runs.map((r) => <option key={r.id} value={r.id}>{fmtDateTime(r.created_at)} · {STATUS[r.status] ?? r.status}</option>)}
    </Select>}>
    {isActive(run) && <div className="space-y-2">
      <ProgressBar value={job.data?.progress ?? 0} label={job.data?.message || "Wartet"} />
      <Button size="sm" loading={cancel.isPending} onClick={() => cancel.mutate()}>Abbrechen</Button>
      {cancel.error && <ErrorBox error={cancel.error} />}
    </div>}
    {run.status === "failed" && <ErrorBox error={run.error || "Der Seitencheck ist fehlgeschlagen."} />}
    {run.status === "cancelled" && <Notice tone="warn">Der Seitencheck wurde abgebrochen. Bereits geprüfte Seiten stehen unten.</Notice>}
    {run.status === "completed" && <div className="space-y-2">
      <p className="text-sm">{fmtDateTime(run.created_at)} · {trafficLabel(run.summary)}</p>
      <Warnings items={run.summary.warnings} />
      <p className="text-xs text-slate-500">Gerätefokus: {FOCUS_LABELS[run.summary.device_focus ?? "neutral"]} · {run.summary.dynamic_wait_seconds ? `Zusatzmessung nach ${run.summary.dynamic_wait_seconds} s und Scrollen` : "Erster Bildschirm"}</p>
      {detail.data?.comparison_run_id != null && <p className="text-xs text-slate-500">Vorher-Nachher-Vergleich mit Prüflauf #{detail.data.comparison_run_id}; nur vergleichbare Regeln, keine Conversion-Messung.</p>}
      <p className="text-xs text-slate-500">Die Befunde sind Faustregeln aus Browsermessungen. Sie sagen keine Conversion-Rate voraus.</p>
      {hasIssues && run.id === runs.find((r) => r.status === "completed")?.id &&
        <Link className="inline-block text-sm font-medium underline" to="/priorities">Vorschläge im Prioritäten-Center ansehen</Link>}
    </div>}
    {detail.isLoading && <Spinner />}
    {detail.error && <ErrorBox error={detail.error} onRetry={() => detail.refetch()} />}
    {detail.data?.items.map((p) => <ResultPage key={p.id} siteId={siteId} page={p} metric={run.summary.metric} />)}
  </Card>;
}

export default function CroCheck({ siteId }: { siteId: number }) {
  const client = useQueryClient();
  const [source, setSource] = useState("none");
  const [search, setSearch] = useState("");
  const [deviceFocus, setDeviceFocus] = useState<DeviceFocus>("neutral");
  const [wait, setWait] = useState(0);
  const [intents, setIntents] = useState<Record<string, string>>({});
  const [picked, setPicked] = useState<string[] | null>(null); // null: not chosen yet
  const root = `/sites/${siteId}/cro`;
  const list = useQuery<Candidates>({ queryKey: ["cro-candidates", siteId, source, search],
    queryFn: () => api.get(`${root}/candidates`, { source, q: search }) });
  const runs = useQuery<Run[]>({ queryKey: ["cro-runs", siteId], queryFn: () => api.get(`${root}/runs`),
    refetchInterval: (query) => (isActive(query.state.data?.[0]) ? 2000 : false) });
  useEffect(() => {
    if (picked === null && list.data?.items.length) setPicked(list.data.items.slice(0, PRESELECTED).map((i) => i.url));
  }, [picked, list.data]);
  const start = useMutation({
    mutationFn: () => api.post(`${root}/runs`, { source, urls: picked, device_focus: deviceFocus,
      dynamic_wait_seconds: wait, page_intents: Object.fromEntries((picked ?? []).filter(u => intents[u]).map(u => [u, intents[u]])) }),
    onSuccess: () => client.invalidateQueries({ queryKey: ["cro-runs", siteId] }),
  });
  const latest = runs.data?.[0];
  const latestStatus = latest?.status;
  useEffect(() => {
    if (latestStatus === "completed") void client.invalidateQueries({ queryKey: ["priorities", siteId] });
  }, [client, latestStatus, latest?.id, siteId]);
  const data = list.data;
  const selected = picked ?? [];
  const toggle = (url: string) => setPicked(selected.includes(url) ? selected.filter((u) => u !== url) : [...selected, url]);

  return <>
    <Card title="CRO-Seitencheck" description="Misst ausgewählte Seiten im Browser auf Handy und Desktop: Handlungsaufrufe, mobile Touchflächen, Formulare, Telefonnummer und Vertrauenshinweise. Es wird nichts angeklickt oder abgesendet.">
      <div className="mb-3 flex flex-wrap items-end gap-3">
        <Field label="Besucherdaten aus" className="w-56">
          <Select value={source} onChange={(e) => { setSource(e.target.value); setSearch(""); setPicked(null); }}>
            <option value="none">Ohne Besucherdaten (interne Links)</option>
            <option value="auto">Automatisch</option>
            {Object.entries(SOURCES).map(([id, label]) => <option key={id} value={id}>{label}</option>)}
          </Select>
        </Field>
        <Field label="Gerätefokus" className="w-48">
          <Select value={deviceFocus} onChange={(e) => setDeviceFocus(e.target.value as DeviceFocus)}>
            {Object.entries(FOCUS_LABELS).map(([v, label]) => <option key={v} value={v}>{label}</option>)}
          </Select>
        </Field>
        <Field label="Zeit- und Scrollprüfung" className="w-56">
          <Select value={String(wait)} onChange={(e) => setWait(Number(e.target.value))}>
            <option value="0">Nur erster Bildschirm</option>
            <option value="10">10 Sekunden + Scrollen</option>
            <option value="45">45 Sekunden + Scrollen (langsam)</option>
          </Select>
        </Field>
        <SearchInput value={search} onChange={setSearch} placeholder="Seite suchen…" />
      </div>
      {list.isLoading && <Spinner />}
      {list.error && <ErrorBox error={list.error} onRetry={() => list.refetch()} />}
      {data && <div className="space-y-3">
        {!data.browser_available && <Notice tone="warn">Für den Check fehlen Playwright und Chromium auf dem Server.{" "}
          <a className="underline" href={GUIDE} target="_blank" rel="noreferrer">Anleitung zur Installation</a></Notice>}
        {data.crawl_id === null ? <EmptyState title="Noch keine Seiten zur Auswahl"
          action={<Link className="underline" to="/crawler">Zuerst einen Crawl durchführen</Link>} /> : <>
          <p className="text-sm">{trafficLabel(data)}{data.source === "none" && ". Sortiert nach internen Links."}</p>
          <Warnings items={data.warnings} />
          {!data.items.length && <EmptyState title="Keine passende Seite gefunden" />}
          <div className="max-h-80 divide-y divide-slate-100 overflow-y-auto dark:divide-slate-800">
            {data.items.map((item) => <div key={item.url} className="flex flex-wrap items-center gap-2 py-2 text-sm">
              <label className="flex min-w-0 flex-1 items-start gap-2">
              <input type="checkbox" className="mt-0.5 h-4 w-4 shrink-0" checked={selected.includes(item.url)}
                disabled={!selected.includes(item.url) && selected.length >= MAX_PAGES} onChange={() => toggle(item.url)} />
              <span className="min-w-0 flex-1">{item.title || item.url}<span className="block break-all text-xs text-slate-500">{item.url}</span></span>
              {item.visits !== null && <span className="shrink-0 text-xs text-slate-500">{fmtInt(item.visits)} {data.metric}</span>}
              </label>
              {selected.includes(item.url) && <Select className="w-44 text-xs" aria-label={`Suchintention: ${item.title || item.url}`}
                value={intents[item.url] ?? ""} onChange={(event) => setIntents(prev => ({ ...prev, [item.url]: event.target.value }))}>
                <option value="">Aus Keyword-Zuordnung</option>
                {Object.entries(INTENTS).map(([v, label]) => <option key={v} value={v}>{label}</option>)}
              </Select>}
            </div>)}
          </div>
          {data.total > data.items.length && <p className="text-xs text-slate-500">{data.items.length} von {fmtInt(data.total)} Seiten. Weitere über die Suche.</p>}
        </>}
        <div className="flex flex-wrap items-center gap-3">
          <Button variant="primary" loading={start.isPending} disabled={!data.browser_available || !selected.length || isActive(latest)}
            onClick={() => start.mutate()}>Check starten</Button>
          <span className="text-xs text-slate-500">{selected.length} von höchstens {MAX_PAGES} Seiten gewählt</span>
          {wait > 0 && <span className="text-xs text-slate-500">Zusätzlich ca. {Math.ceil(selected.length * 2 * wait / 60)} Min. Wartezeit; keine Klicks, nur Scrollen.</span>}
          {selected.length > 0 && <Button size="sm" variant="ghost" onClick={() => setPicked([])}>Auswahl leeren</Button>}
        </div>
        {start.error && <ErrorBox error={start.error} />}
      </div>}
    </Card>
    {runs.error && <ErrorBox error={runs.error} onRetry={() => runs.refetch()} />}
    {!!runs.data?.length && <Results siteId={siteId} runs={runs.data} />}
  </>;
}
