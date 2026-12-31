import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Link } from "react-router-dom";
import { CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { type Column, Badge, Button, Card, DataTable, EmptyState, ErrorBox, ExportMenu, Field, Input, Notice, PageHeader, Pagination, SearchInput, Select, Spinner, Stat, Tabs } from "../components/ui";
import { api } from "../lib/api";
import { useSite } from "../lib/context";
import { fmtDate, fmtDateTime, fmtInt, fmtNum, fmtPct } from "../lib/format";

type Provider = "google" | "bing";
type Point = { date: string; clicks: number | null; impressions: number | null; ctr: number | null; position: number | null };
type Evidence = {
  series: Point[];
  source: string;
  period?: string;
  available_from?: string | null;
  available_to?: string | null;
  snapshot_at?: string | null;
  conflicting_dates?: number;
};
type Performance = Record<Provider, Evidence> & { comparison_note: string };
type Entity = Omit<Point, "date"> & { key: string; from: string; to: string };
type DimensionEvidence = { items: Entity[]; truncated: boolean; snapshot_at?: string | null; conflicts?: number };
type EntityRow = { key: string; google?: Entity; bing?: Entity };
const COLORS = { google: "#167dd5", bing: "#0f8b80" };
const NAMES = { google: "Google", bing: "Bing" };
const COLUMNS: Column<Point>[] = [
  { key: "date", header: "Datum", render: (point) => point.date },
  { key: "clicks", header: "Klicks", align: "right", render: (point) => fmtInt(point.clicks) },
  { key: "impressions", header: "Impressionen", align: "right", render: (point) => fmtInt(point.impressions) },
  { key: "ctr", header: "CTR", align: "right", render: (point) => fmtPct(point.ctr) },
  { key: "position", header: "Ø Position", align: "right", render: (point) => fmtNum(point.position) },
];

function ProviderPanel({ provider, evidence }: { provider: Provider; evidence: Evidence }) {
  const [page, setPage] = useState(1);
  const perPage = 10;
  const rows = [...evidence.series].reverse().slice((page - 1) * perPage, page * perPage);
  const columns = provider === "google" ? COLUMNS : COLUMNS.filter((column) => column.key !== "position");
  return <Card title={NAMES[provider]} description={evidence.source} actions={
    <Link className="text-sm font-medium text-brand-700 hover:underline dark:text-brand-300"
      to={provider === "google" ? "/search-console" : "/bing"}>Anbieter öffnen</Link>
  }>
    <div className="mb-4 space-y-0.5 text-sm text-slate-600 dark:text-slate-300">
      {evidence.period && <p>{evidence.period}</p>}
      {evidence.available_from && evidence.available_to && <p>Verfügbare Datumsmarken · {fmtDate(evidence.available_from)} bis {fmtDate(evidence.available_to)}</p>}
      {evidence.snapshot_at && <p>Snapshot gespeichert · {fmtDateTime(evidence.snapshot_at)}</p>}
      {!!evidence.conflicting_dates && <p>{fmtInt(evidence.conflicting_dates)} Datumsmarken mit widersprüchlichen Werten ausgeblendet</p>}
    </div>
    {!evidence.series.length ? <EmptyState title="Keine gespeicherten Messpunkte im Zeitraum" /> : <>
      <DataTable columns={columns} rows={rows} rowKey={(row) => row.date} dense />
      <Pagination page={page} perPage={perPage} total={evidence.series.length} onPage={setPage} />
    </>}
  </Card>;
}

function PerformanceChart({ data, providers }: { data: Performance; providers: Provider[] }) {
  const points = new Map<number, { date: number; google?: number | null; bing?: number | null }>();
  for (const provider of providers) {
    for (const row of data[provider].series) {
      const date = Date.parse(row.date);
      points.set(date, { date, ...points.get(date), [provider]: row.clicks });
    }
  }
  const series = [...points.values()].sort((a, b) => a.date - b.date);
  if (!series.some((row) => row.google != null || row.bing != null)) return null;
  const fmtAxis = (ms: number) => fmtDate(new Date(ms).toISOString().slice(0, 10));
  return <Card title="Klicks je gemeldeter Datumsmarke">
    <ResponsiveContainer width="100%" height={240}>
      <LineChart data={series} margin={{ top: 8, right: 24, bottom: 4, left: 0 }}>
        <CartesianGrid strokeDasharray="3 3" stroke="#94a3b844" vertical={false} />
        <XAxis dataKey="date" type="number" scale="time" domain={["dataMin", "dataMax"]} minTickGap={44} tickFormatter={fmtAxis} />
        <YAxis allowDecimals={false} />
        <Tooltip labelFormatter={fmtAxis} />
        {providers.map((provider) => <Line key={provider} dataKey={provider} name={NAMES[provider]}
          stroke={COLORS[provider]} strokeOpacity={provider === "bing" ? 0 : 1}
          dot={{ r: 3, stroke: COLORS[provider], strokeOpacity: 1 }} isAnimationActive={false} />)}
      </LineChart>
    </ResponsiveContainer>
    <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">Bing-Punkte bleiben auf dem vom Anbieter gemeldeten Datum.</p>
  </Card>;
}

function DimensionTable({ siteId, start, end, providers }: { siteId: number; start: string; end: string; providers: Provider[] }) {
  const [dimension, setDimension] = useState<"query" | "page">("query");
  const [term, setTerm] = useState("");
  const [page, setPage] = useState(1);
  const [sort, setSort] = useState<Provider | "key">("key");
  const path = `/sites/${siteId}/search-performance/dimensions`;
  const params = { start: start || null, end: end || null, dimension, q: term, limit: 100 };
  const q = useQuery({
    queryKey: ["search-performance-dimensions", siteId, start, end, dimension, term],
    queryFn: () => api.get<Record<Provider, DimensionEvidence>>(path, params),
  });
  const merged = new Map<string, EntityRow>();
  for (const provider of providers) {
    for (const item of q.data?.[provider].items ?? []) {
      merged.set(item.key, { key: item.key, ...merged.get(item.key), [provider]: item });
    }
  }
  const rows = [...merged.values()].sort((a, b) => {
    const metric = sort === "key" ? 0 : (b[sort]?.clicks ?? -1) - (a[sort]?.clicks ?? -1);
    return metric || a.key.localeCompare(b.key, "de");
  });
  const columns: Column<EntityRow>[] = [
    { key: "key", header: dimension === "query" ? "Suchanfrage" : "URL", render: (row) => <span className="block max-w-xs whitespace-normal break-all">{row.key}</span> },
    ...providers.map((provider): Column<EntityRow> => ({
      key: provider, header: NAMES[provider], render: (row) => {
        const item = row[provider];
        if (!item) return <span className="text-xs text-slate-500">Ohne Eintrag in dieser Auswahl</span>;
        return <div className="whitespace-nowrap">
          <div>{fmtInt(item.clicks)} Klicks · {fmtInt(item.impressions)} Impressionen</div>
          <div className="text-xs text-slate-600 dark:text-slate-300">CTR {fmtPct(item.ctr)} · Position {fmtNum(item.position)}</div>
          <div className="text-xs text-slate-600 dark:text-slate-300">{item.from} bis {item.to}</div>
        </div>;
      },
    })),
  ];
  const formats = providers.filter((provider) => q.data?.[provider].items.length).map((provider) => ({
    label: `${NAMES[provider]} · CSV`, path, query: { ...params, export_provider: provider },
  }));
  return <Card title="Suchanfragen und URLs" description="Je Anbieter bis zu 100 gespeicherte Einträge nach Klicks. Fehlende Zeilen können außerhalb dieser Auswahl liegen."
    actions={formats.length ? <ExportMenu formats={formats} label={formats.length === 1 ? formats[0].label : "CSV exportieren"} /> : undefined}>
    <div className="mb-3 flex flex-wrap items-end gap-3">
      <Field label="Dimension">
        <Select value={dimension} onChange={(event) => {
          setDimension(event.target.value === "page" ? "page" : "query");
          setPage(1);
        }}><option value="query">Suchanfragen</option><option value="page">URLs</option></Select>
      </Field>
      <Field label="Sortierung">
        <Select value={sort === "key" || providers.includes(sort) ? sort : "key"} onChange={(event) => {
          const value = event.target.value;
          setSort(value === "google" || value === "bing" ? value : "key");
          setPage(1);
        }}>
          <option value="key">Name</option>
          {providers.map((provider) => <option key={provider} value={provider}>Klicks bei {NAMES[provider]}</option>)}
        </Select>
      </Field>
      <SearchInput value={term} onChange={(next) => { setTerm(next.slice(0, 200)); setPage(1); }} placeholder="Suchanfrage oder URL filtern" />
    </div>
    {providers.includes("bing") && <p className="mb-2 text-xs text-slate-600 dark:text-slate-300">
      {q.data?.bing.snapshot_at ? `Bing-Snapshot · ${fmtDateTime(q.data.bing.snapshot_at)}` : "Unter Bing & IndexNow lässt sich ein Snapshot für Suchanfragen oder Seiten speichern."}
      {!!q.data?.bing.conflicts && ` · ${q.data.bing.conflicts} widersprüchliche Datumsmarken ausgeblendet`}
    </p>}
    {q.isLoading ? <Spinner /> : q.error ? <ErrorBox error={q.error} onRetry={() => q.refetch()} /> : <>
      <DataTable columns={columns} rows={rows.slice((page - 1) * 10, page * 10)} rowKey={(row) => row.key} dense
        empty={<EmptyState title="Keine gespeicherten Werte für diese Auswahl" />} />
      <Pagination page={page} perPage={10} total={rows.length} onPage={setPage} />
    </>}
  </Card>;
}

type Totals = { clicks: number; impressions: number };
export type Combined = {
  reason: string | null; note: string; position: null; from: string | null; to: string | null; days: number;
  missing_days?: number; google_days: number; bing_days: number;
  google: Totals | null; bing: Totals | null; total: (Totals & { ctr: number | null }) | null;
};

/** Sum of both providers over the days both cover. Never shows a position. */
export function CombinedPanel({ data }: { data: Combined }) {
  return <Card title="Gesamt (Google + Bing)" description={data.note}>
    {!data.total ? <Notice tone="warn">
      Keine gemeinsame Summe: {data.reason} Google hat {fmtInt(data.google_days)}, Bing {fmtInt(data.bing_days)} vollständige Tage im Zeitraum.
    </Notice> : <div className="space-y-3">
      <div className="grid gap-3 sm:grid-cols-3">
        <Stat label="Klicks" value={fmtInt(data.total.clicks)} hint={`Google ${fmtInt(data.google?.clicks)} · Bing ${fmtInt(data.bing?.clicks)}`} />
        <Stat label="Impressionen" value={fmtInt(data.total.impressions)} hint={`Google ${fmtInt(data.google?.impressions)} · Bing ${fmtInt(data.bing?.impressions)}`} />
        <Stat label="CTR" value={fmtPct(data.total.ctr)} hint="Aus den Summen berechnet" />
      </div>
      <p className="text-sm text-slate-600 dark:text-slate-300">
        Gemeinsam abgedeckt: {fmtInt(data.days)} Tage, {data.from && fmtDate(data.from)} bis {data.to && fmtDate(data.to)}
        {!!data.missing_days && ` · ${fmtInt(data.missing_days)} Tage dazwischen fehlen bei mindestens einem Anbieter und zählen nicht mit`}.
        Eine gemeinsame Position gibt es nicht, weil die Positionen der Anbieter nicht vergleichbar sind.
      </p>
    </div>}
  </Card>;
}

type CoverageItem = { dimension: string; granularity: string; from: string | null; to: string | null; rows: number; last_import_at?: string | null };
type Coverage = {
  google: { items: CoverageItem[]; last_run: string | null; last_status: string | null; scheduled: boolean };
  bing: { items: CoverageItem[]; pending_snapshots: number; last_attempt_at: string | null; last_success_at: string | null; last_error: string | null; scheduled: boolean };
};
const DIMENSIONS: Record<string, string> = { total: "Gesamt", query: "Suchanfragen", page: "URLs", query_page: "Suchanfragen/URLs", country: "Länder", device: "Geräte", appearance: "Darstellung" };

function CoverageCard({ siteId }: { siteId: number }) {
  const client = useQueryClient();
  const q = useQuery({ queryKey: ["search-coverage", siteId], queryFn: () => api.get<Coverage>(`/sites/${siteId}/search-performance/coverage`) });
  const refresh = () => client.invalidateQueries({ predicate: (query) => String(query.queryKey[0]).startsWith("search-") });
  const rebuild = useMutation({ mutationFn: () => api.post(`/sites/${siteId}/bing/history/rebuild`), onSuccess: refresh });
  const sync = useMutation({ mutationFn: () => api.post<{ job_id: number }>(`/sites/${siteId}/bing/history/sync`) });
  if (q.isLoading) return <Spinner />;
  if (q.error || !q.data) return <ErrorBox error={q.error} onRetry={() => q.refetch()} />;
  const { google, bing } = q.data;
  const list = (items: CoverageItem[]) => items.length ? <ul className="space-y-0.5">{items.map((item) =>
    <li key={`${item.dimension}:${item.granularity}`}>
      {DIMENSIONS[item.dimension] ?? item.dimension} · {item.granularity === "week" ? "Wochenwerte" : "Tageswerte"} · {item.from ? fmtDate(item.from) : "–"} bis {item.to ? fmtDate(item.to) : "–"} · {fmtInt(item.rows)} Zeilen
    </li>)}</ul> : <p>Keine gespeicherten Daten.</p>;
  return <Card title="Datenabdeckung" description="Gespeicherte Historie je Anbieter. Bing-Suchanfragen und -URLs bleiben Wochenwerte und werden nicht auf Tage verteilt."
    actions={<div className="flex gap-2">
      <Button size="sm" loading={rebuild.isPending} onClick={() => rebuild.mutate()}>Aus Snapshots neu aufbauen</Button>
      <Button size="sm" variant="primary" loading={sync.isPending} onClick={() => sync.mutate()}>Bing jetzt abrufen</Button>
    </div>}>
    <div className="grid gap-4 text-sm text-slate-600 dark:text-slate-300 md:grid-cols-2">
      <div>
        <p className="mb-1 font-medium text-slate-800 dark:text-slate-100">Google</p>
        {list(google.items)}
        <p className="mt-1 text-xs">{google.scheduled ? "Geplanter Sync aktiv" : "Kein geplanter Sync"}{google.last_run && ` · letzter Lauf ${fmtDateTime(google.last_run)} (${google.last_status ?? "–"})`}</p>
      </div>
      <div>
        <p className="mb-1 font-medium text-slate-800 dark:text-slate-100">Bing</p>
        {list(bing.items)}
        <p className="mt-1 text-xs">{bing.scheduled ? "Geplanter Sync aktiv" : "Kein geplanter Sync (Monitor „Bing-Webmaster-Historie“)"}
          {bing.last_success_at && ` · zuletzt erfolgreich ${fmtDateTime(bing.last_success_at)}`}</p>
        {bing.last_error && <p className="mt-1 text-xs text-red-700 dark:text-red-300">Letzter Fehler: {bing.last_error}</p>}
        {!!bing.pending_snapshots && <p className="mt-1 text-xs">{fmtInt(bing.pending_snapshots)} Snapshot(s) noch nicht in der Historie. „Aus Snapshots neu aufbauen“ übernimmt sie ohne API-Abruf.</p>}
      </div>
    </div>
    {rebuild.data && <Notice>Neu aufgebaut: {fmtInt(rebuild.data.snapshots)} Snapshots, {fmtInt(rebuild.data.inserted)} neue und {fmtInt(rebuild.data.updated)} geänderte Zeilen{rebuild.data.conflicts ? `, ${fmtInt(rebuild.data.conflicts)} Konflikte übersprungen` : ""}.</Notice>}
    {sync.data && <Notice>Bing-Abruf läuft als Hintergrundaufgabe #{sync.data.job_id}.</Notice>}
    {(rebuild.error || sync.error) && <ErrorBox error={rebuild.error ?? sync.error} />}
  </Card>;
}

type Capability = { key: string; label: string } & Record<Provider, { status: string; reason: string }>;
const STATUS: Record<string, { label: string; tone: string }> = {
  implemented: { label: "Umgesetzt", tone: "green" },
  unverified_live: { label: "Ungeprüft live", tone: "amber" },
  missing: { label: "Fehlt", tone: "gray" },
  unsupported: { label: "Nicht angeboten", tone: "purple" },
};

function CapabilityCard() {
  const q = useQuery({ queryKey: ["search-capabilities"], queryFn: () => api.get<{ items: Capability[] }>("/search-capabilities"), staleTime: Infinity });
  const columns: Column<Capability>[] = [
    { key: "label", header: "Funktion", render: (row) => row.label },
    ...(["google", "bing"] as Provider[]).map((provider): Column<Capability> => ({
      key: provider, header: NAMES[provider], render: (row) => <div className="max-w-xs whitespace-normal">
        <Badge tone={STATUS[row[provider].status]?.tone}>{STATUS[row[provider].status]?.label ?? row[provider].status}</Badge>
        <div className="mt-0.5 text-xs text-slate-600 dark:text-slate-300">{row[provider].reason}</div>
      </div>,
    })),
  ];
  return <Card title="Funktionen je Anbieter" description="Was mit Google- und Bing-Daten möglich ist. „Ungeprüft live“: umgesetzt, aber noch nicht mit echten Anbieterdaten bestätigt.">
    {q.isLoading ? <Spinner /> : q.error ? <ErrorBox error={q.error} /> :
      <DataTable columns={columns} rows={q.data?.items ?? []} rowKey={(row) => row.key} dense />}
  </Card>;
}

function CombinedView({ siteId, start, end }: { siteId: number; start: string; end: string }) {
  const q = useQuery({
    queryKey: ["search-combined", siteId, start, end],
    queryFn: () => api.get<Combined>(`/sites/${siteId}/search-performance/combined`, { start: start || null, end: end || null }),
  });
  if (q.isLoading) return <Spinner />;
  if (q.error || !q.data) return <ErrorBox error={q.error} onRetry={() => q.refetch()} />;
  return <CombinedPanel data={q.data} />;
}

export default function SearchPerformance() {
  const { site } = useSite();
  const [view, setView] = useState<Provider | "compare" | "total" | "coverage">("compare");
  const [start, setStart] = useState("");
  const [end, setEnd] = useState("");
  const invalid = !!start && !!end && (end < start || Date.parse(end) - Date.parse(start) > 365 * 86_400_000);
  const q = useQuery({
    queryKey: ["search-performance", site?.id, start, end],
    queryFn: () => api.get<Performance>(`/sites/${site?.id}/search-performance`, { start: start || null, end: end || null }),
    enabled: !!site && !invalid,
  });
  const providers: Provider[] = view === "google" || view === "bing" ? [view] : ["google", "bing"];
  return <>
    <PageHeader title="Suchmaschinen-Performance" description={site ? site.name : undefined} />
    {!site ? <EmptyState title="Wähle eine Website" /> : <div className="space-y-4">
      <div className="flex flex-wrap gap-3">
        <Field label="Von"><Input type="date" value={start} onChange={(event) => setStart(event.target.value)} /></Field>
        <Field label="Bis"><Input type="date" value={end} onChange={(event) => setEnd(event.target.value)} /></Field>
      </div>
      <Tabs value={view} onChange={setView} tabs={[
        { id: "compare", label: "Vergleich" }, { id: "total", label: "Gesamt" }, { id: "google", label: "Google" },
        { id: "bing", label: "Bing" }, { id: "coverage", label: "Abdeckung & Funktionen" },
      ]} />
      {invalid ? <Notice tone="warn">Wähle einen gültigen Zeitraum von höchstens 366 Tagen.</Notice> :
        view === "total" ? <CombinedView key={`${site.id}:${start}:${end}`} siteId={site.id} start={start} end={end} /> :
        view === "coverage" ? <><CoverageCard siteId={site.id} /><CapabilityCard /></> :
        q.isLoading ? <Spinner /> : q.error ? <ErrorBox error={q.error} onRetry={() => q.refetch()} /> : q.data && <>
          <Notice>{q.data.comparison_note}</Notice>
          <PerformanceChart data={q.data} providers={providers} />
          <div className={`grid gap-4 ${view === "compare" ? "xl:grid-cols-2" : ""}`}>
            {providers.map((provider) => <ProviderPanel key={`${site.id}:${provider}:${start}:${end}`} provider={provider} evidence={q.data[provider]} />)}
          </div>
          <DimensionTable key={`${site.id}:${start}:${end}:${view}`} siteId={site.id} start={start} end={end} providers={providers} />
        </>}
    </div>}
  </>;
}
