import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { api } from "../lib/api";
import { Badge, Button, Card, EmptyState, ErrorBox, Field, Notice, SearchInput, Select, Spinner, Stat } from "./ui";

const LABELS: Record<string, string> = {
  informational: "Informational", commercial: "Commercial", transactional: "Transactional",
  navigational: "Navigational", unknown: "Unklar",
};
type Classification = {
  intent: string; secondary: string[]; provider: string; method: string; confidence: number | null;
  confidence_kind?: string | null; local: boolean | null; own_brand: boolean | null; updated_at?: string | null;
};
type Item = { keyword: string; sources: string[]; classification: Classification; observations: Record<string, Classification> };
type Inventory = { rows: Item[]; total: number; pages: number; summary: Record<string, number>; dataforseo_connected: boolean };
type Run = { requested: number; classified: number; cached: number; missing: string[]; cost_usd: number | null };

export default function SearchIntentPanel({ siteId }: { siteId: number }) {
  const qc = useQueryClient();
  const root = `/sites/${siteId}/rank-gsc/intents`;
  const [provider, setProvider] = useState("builtin");
  const [source, setSource] = useState("all");
  const [intent, setIntent] = useState("all");
  const [search, setSearch] = useState("");
  const [page, setPage] = useState(1);
  const [costConsent, setCostConsent] = useState(false);
  const [force, setForce] = useState(false);
  const [editing, setEditing] = useState<{ row: Item; value: string; reason: string } | null>(null);
  const params = { provider, source, intent, q: search.trim(), page };
  const query = useQuery<Inventory>({
    queryKey: ["search-intents", siteId, params],
    queryFn: () => api.get<Inventory>(root, params),
  });
  const refresh = () => {
    void qc.invalidateQueries({ queryKey: ["search-intents", siteId] });
    void qc.invalidateQueries({ queryKey: ["rank-queries", siteId] });
    void qc.invalidateQueries({ queryKey: ["rank-portfolio", siteId] });
  };
  const run = useMutation({
    mutationFn: (keywords: string[]) => api.post<Run>(root + "/classify", { keywords, provider, acknowledge_cost: costConsent, force }),
    onSuccess: refresh,
    onSettled: () => { setCostConsent(false); setForce(false); },
  });
  const manual = useMutation({
    mutationFn: (data: { row: Item; value: string; reason: string }) => api.put(root + "/manual", {
      keyword: data.row.keyword, intent: data.value, reason: data.reason, local: data.row.classification.local,
      own_brand: data.row.classification.own_brand,
    }),
    onSuccess: () => { setEditing(null); refresh(); },
  });
  const reset = useMutation({
    mutationFn: (keyword: string) => api.del(root + "/manual?keyword=" + encodeURIComponent(keyword)),
    onSuccess: refresh,
  });
  const d = query.data;
  const busy = run.isPending || manual.isPending || reset.isPending;
  return <div className="space-y-4">
    <Card title="Search Intent Intelligence" description="Suchanfragen aus Google, Bing und gespeicherten Keywords. Intentionen sind Schätzungen, keine gemessenen Conversions.">
      <div className="flex flex-wrap items-end gap-3">
        <Field label="Klassifizierungsanbieter"><Select value={provider} disabled={busy} onChange={(e) => {
          setProvider(e.target.value); setPage(1); setCostConsent(false); run.reset();
        }}><option value="builtin">Built-in (DE/EN, kostenlos)</option><option value="dataforseo">DataForSEO (kostenpflichtig)</option></Select></Field>
        <Field label="Datenquelle"><Select value={source} disabled={busy} onChange={(e) => { setSource(e.target.value); setPage(1); }}>
          <option value="all">Alle Quellen</option><option value="google">Google Search Console</option>
          <option value="bing">Bing Webmaster Tools</option><option value="keyword">Gespeicherte Keywords</option>
        </Select></Field>
        <Field label="Suchintention"><Select value={intent} disabled={busy} onChange={(e) => { setIntent(e.target.value); setPage(1); }}>
          <option value="all">Alle Intentionen</option>{Object.entries(LABELS).map(([v, l]) => <option key={v} value={v}>{l}</option>)}
        </Select></Field>
        <Field label="Suche"><SearchInput value={search} onChange={(v) => { setSearch(v); setPage(1); }} placeholder="Keyword filtern" /></Field>
      </div>
      {provider === "dataforseo" && <div className="mt-4 space-y-2">
        <Notice tone="warn">Nur die angezeigte Seite (max. 100 Suchanfragen) wird übermittelt. Neue oder ältere Ergebnisse können API-Kosten verursachen; zwischengespeicherte Ergebnisse sind 90 Tage gültig. Kein automatischer Fallback.</Notice>
        {d && !d.dataforseo_connected && <Notice tone="warn">DataForSEO zuerst in den bestehenden Website-Integrationen konfigurieren.</Notice>}
        <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={costConsent} disabled={busy} onChange={(e) => setCostConsent(e.target.checked)} /> Ich bestätige mögliche DataForSEO-Kosten für diesen Lauf.</label>
      </div>}
      <div className="mt-4 flex flex-wrap items-center gap-3">
        <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={force} disabled={busy} onChange={(e) => setForce(e.target.checked)} /> Cache für diesen Lauf ignorieren</label>
        <Button loading={run.isPending} disabled={busy || !d?.rows.length || (provider === "dataforseo" && (!costConsent || !d.dataforseo_connected))}
          onClick={() => run.mutate(d!.rows.map((r) => r.keyword))}>Angezeigte Keywords klassifizieren</Button>
      </div>
      {run.error && <ErrorBox error={run.error} />}
      {run.data && <p className="mt-3 text-sm">Neu: {run.data.classified}, aus Cache: {run.data.cached}, ohne Ergebnis: {run.data.missing.length}.
        {run.data.cost_usd !== null && <> Gemeldete Kosten (USD): {run.data.cost_usd}</>}</p>}
    </Card>
    {query.isLoading && <Spinner />}
    {query.error && <ErrorBox error={query.error} onRetry={() => query.refetch()} />}
    {d && <>
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-5">
        {Object.entries(LABELS).map(([v, label]) => <Stat key={v} label={label} value={String(d.summary[v] ?? 0)} hint="Suchanfragen · Quell-/Textfilter" />)}
      </div>
      <Card title={`${d.total} Suchanfragen`} padded={false}>
        {manual.error && <ErrorBox error={manual.error} />}
        {reset.error && <ErrorBox error={reset.error} />}
        {!d.rows.length ? <EmptyState title="Keine Suchanfragen" /> : <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead className="text-left text-xs text-slate-500"><tr>{["Suchanfrage", "Intention", "Weitere Signale", "Anbieter / Konfidenz", "Aktion"].map((label) => <th key={label} className="px-3 py-2">{label}</th>)}</tr></thead>
            <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
              {d.rows.map((r) => {
                const c = r.classification;
                return <tr key={r.keyword}>
                  <td className="max-w-xs break-words px-3 py-2"><div className="font-medium">{r.keyword}</div><span className="text-xs text-slate-500">{r.sources.join(" · ")}</span></td>
                  <td className="px-3 py-2"><Badge tone={c.intent === "transactional" ? "green" : c.intent === "commercial" ? "blue" : "gray"}>{LABELS[c.intent] ?? c.intent}</Badge>
                    {!!c.secondary.length && <div className="mt-1 text-xs text-slate-500">{c.secondary.map((v) => LABELS[v] ?? v).join(", ")}</div>}</td>
                  <td className="px-3 py-2">{c.local && <Badge tone="blue">Lokal</Badge>} {c.own_brand && <Badge tone="gray">Eigene Marke</Badge>}</td>
                  <td className="px-3 py-2"><span>{c.provider}</span><div className="text-xs text-slate-500">{c.confidence === null ? (c.method === "not_requested" ? "Nicht abgefragt" : "Keine Wahrscheinlichkeit") : `${(c.confidence * 100).toFixed(1)} % Anbieterwert`}</div>
                    {Object.entries(r.observations).filter(([p]) => p !== c.provider).map(([p, other]) => <div key={p} className="text-xs text-slate-500">{p}: {LABELS[other.intent]}</div>)}</td>
                  <td className="px-3 py-2"><div className="flex flex-wrap gap-2">
                    <Button size="sm" disabled={busy} onClick={() => setEditing({ row: r, value: c.intent, reason: "" })}>Korrigieren</Button>
                    {c.provider === "manual" && <Button size="sm" disabled={busy} onClick={() => reset.mutate(r.keyword)}>Zurücksetzen</Button>}
                  </div></td>
                </tr>;
              })}
            </tbody>
          </table>
        </div>}
        {d.pages > 1 && <div className="flex items-center gap-2 p-4 text-sm">
          <Button size="sm" disabled={busy || page <= 1} onClick={() => setPage(page - 1)}>‹ Zurück</Button>
          <span>Seite {page} von {d.pages}</span>
          <Button size="sm" disabled={busy || page >= d.pages} onClick={() => setPage(page + 1)}>Weiter ›</Button>
        </div>}
      </Card>
      {editing && <Card title={`Manuelle Klassifizierung: ${editing.row.keyword}`}>
        <div className="space-y-2">
          <Field label="Intention"><Select value={editing.value} onChange={(e) => setEditing({ ...editing, value: e.target.value })}>
            {Object.entries(LABELS).map(([v, l]) => <option key={v} value={v}>{l}</option>)}
          </Select></Field>
          <Field label="Begründung (optional)"><input className="w-full rounded border p-2" maxLength={500} value={editing.reason}
            onChange={(e) => setEditing({ ...editing, reason: e.target.value })} /></Field>
          <div className="flex gap-2"><Button loading={manual.isPending} onClick={() => manual.mutate(editing)}>Speichern</Button>
            <Button disabled={manual.isPending} onClick={() => setEditing(null)}>Abbrechen</Button></div>
        </div>
      </Card>}
    </>}
  </div>;
}
