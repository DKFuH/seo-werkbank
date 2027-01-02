import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowRight, CalendarClock, CheckCircle2, ExternalLink, RotateCcw, Target } from "lucide-react";
import { useEffect, useState } from "react";
import { Link, useLocation } from "react-router-dom";
import { Badge, Button, Card, EmptyState, ErrorBox, Field, Input, Notice, PageHeader, Select, Spinner, Textarea, Url } from "../components/ui";
import { api } from "../lib/api";
import { useSite } from "../lib/context";
import { fmtDate, titleCase } from "../lib/format";

type Urgency = "now" | "high" | "week" | "watch" | "setup";
type Evidence = { label: string; value: string | number | boolean | null };
type Candidate = {
  id: string; key: string; fingerprint: string; kind: string; title: string; description: string;
  urgency: Urgency; impact: number; business_weight: number; confidence: string; effort: string;
  prerequisite?: boolean; optional?: boolean; target_url?: string | null;
  source: { label: string; href: string; observed_at: string | null }; evidence: Evidence[];
  action?: { label: string; href: string }; state?: string; snoozed_until?: string | null; reason?: string;
  suggested_work?: { kind: string; title: string; notes: string } | null;
  search_intent?: { intent: string; provider: string };
  intent_page_review?: { reason: string; page_type_label?: string | null; page_type_source?: string | null; crawl_date?: string | null };
  ranking?: { query: string; position: number; impressions: number; clicks: number; start_date: string | null; end_date: string | null; source: string; crawl_found: boolean; audit_rule?: string | null; notes: string[] };
};
type Comparability = { same_config?: boolean; config_status?: "same" | "different" | "unknown"; model_status?: "same" | "different" | "unknown" };
type Work = { id: number; title: string; kind: string; status: string; priority: number; due_date: string | null; priority_reason: string; estimated_minutes?: number | null; dependency_notes?: string | null;
  audit_recheck?: { baseline_crawl_id: number; crawl_id: number; baseline_count: number; count: number } & Comparability | null };
type Result = {
  generated_at: string; recommended: Candidate | null; queue: Candidate[]; prerequisites: Candidate[];
  ranking_opportunities: Candidate[]; active_work: Work[]; hidden: Candidate[]; counts: Record<string, number>; method: { note: string };
};

const urgencyLabel: Record<Urgency, string> = { now: "Sofort", high: "Hoch", week: "Diese Woche", watch: "Beobachten", setup: "Voraussetzung" };
const urgencyTone: Record<Urgency, string> = { now: "red", high: "orange", week: "amber", watch: "gray", setup: "blue" };
const confidenceLabel: Record<string, string> = { measured: "gemessen", derived: "abgeleitet", manual: "manuell", missing: "fehlt" };
const effortLabel: Record<string, string> = { small: "klein", medium: "mittel", large: "groß" };

type AuditRecheck = Comparability & { available: boolean; reason?: string; sampled?: number; truncated?: boolean;
  intermediate_crawl_id?: number | null; reported_again?: number;
  evidence_field?: "title" | "meta_description" | "h1" | null;
  counts?: { reported: number; not_reported: number; unknown: number };
  items?: { url: string; status: "reported" | "not_reported" | "unknown"; reported_again?: boolean; direct_observation?: "present" | "absent" | "unknown" | null }[] };

function comparisonNote(data: Comparability): string {
  const config = data.config_status === "different" ? "Crawl-Einstellungen unterscheiden sich. " :
    data.config_status === "unknown" || (!data.config_status && !data.same_config) ? "Crawl-Einstellungen sind nicht sicher vergleichbar. " : "";
  const model = data.model_status === "different" ? "Bewertungsmodelle unterscheiden sich. " :
    data.model_status === "unknown" ? "Bewertungsmodell unbekannt. " : "";
  return config + model;
}

function AuditRecheckDetails({ siteId, itemId }: { siteId: number; itemId: number }) {
  const q = useQuery<AuditRecheck>({ queryKey: ["audit-recheck", siteId, itemId], enabled: false,
    queryFn: () => api.get(`/sites/${siteId}/priorities/audit-recheck/${itemId}`) });
  const labels = { reported: "Erneut gemeldet", not_reported: "Nicht erneut gemeldet", unknown: "Nicht auswertbar" };
  const fields = { title: "Title", meta_description: "Meta-Description", h1: "H1" };
  const observations = { present: "nicht leer erfasst", absent: "kein Wert erfasst", unknown: "nicht sicher auswertbar" };
  return <div className="mt-2"><Button size="sm" loading={q.isFetching} onClick={() => void q.refetch()}>Ursprüngliche URLs nachprüfen</Button>
    {q.error && <ErrorBox error={q.error} />}
    {q.data && (q.data.available ? <div className="mt-2 text-xs text-slate-500">
      <p>Stichprobe: {q.data.sampled} URLs{q.data.truncated ? " (auf 500 begrenzt)" : ""}. Erneut gemeldet: {q.data.counts?.reported}; nicht erneut gemeldet: {q.data.counts?.not_reported}; nicht auswertbar: {q.data.counts?.unknown}.</p>
      {q.data.intermediate_crawl_id && <p>Nach zwischenzeitlich fehlender Meldung in Crawl #{q.data.intermediate_crawl_id} wieder gemeldet: {q.data.reported_again}. Unterschiedliche Regelversionen können das Ergebnis beeinflussen.</p>}
      <p>{comparisonNote(q.data)}Nicht erneut gemeldet bedeutet nicht automatisch behoben. Websiteweite Befunde sind hier nicht enthalten.</p>
      <ul>{q.data.items?.map((row) => <li key={row.url}>{row.reported_again ? "Nach Zwischenprüfung wieder gemeldet" : labels[row.status]}: <Url href={row.url} />
        {q.data?.evidence_field && row.direct_observation && <> · {fields[q.data.evidence_field]}: {observations[row.direct_observation]}</>}</li>)}</ul>
      {q.data.evidence_field && <p>Direktbeleg nur aus erfolgreichem, indexierbarem und ungekürztem HTML; er bestätigt keine Regelausführung oder Behebung.</p>}
      {(q.data.sampled ?? 0) > 20 && <p>Erste 20 URLs angezeigt.</p>}
    </div> : <p className="mt-2 text-xs text-slate-500">{q.data.reason}</p>)}
  </div>;
}

function CandidateCard({ item, primary, busy, onAccept, onDecision }: {
  item: Candidate; primary?: boolean; busy: boolean; onAccept: (item: Candidate) => void;
  onDecision: (item: Candidate, action: "snooze" | "dismiss", days?: 7 | 30) => void;
}) {
  const { site } = useSite();
  const explanation = useMutation({
    mutationFn: () => api.post<{ output: string }>(`/sites/${site?.id}/priorities/ranking-explanation`, { candidate_id: item.id, fingerprint: item.fingerprint }),
  });
  return <div id={`ranking-${item.id}`}><Card className={primary ? "border-brand-300 ring-1 ring-brand-200 dark:border-brand-700 dark:ring-brand-900" : undefined}>
    <div className="flex flex-wrap items-start gap-3">
      <div className="min-w-0 flex-1">
        <div className="mb-2 flex flex-wrap gap-1.5">
          <Badge tone={urgencyTone[item.urgency]}>{urgencyLabel[item.urgency]}</Badge>
          <Badge>{confidenceLabel[item.confidence] ?? item.confidence}</Badge>
          <Badge>Aufwand {effortLabel[item.effort] ?? item.effort}</Badge>
          {item.business_weight > 1 && <Badge tone="purple">Geschäft ×{item.business_weight}</Badge>}
        </div>
        <h3 className="font-semibold text-slate-900 dark:text-slate-100">{item.title}</h3>
        <p className="mt-1 text-sm text-slate-600 dark:text-slate-300">{item.description}</p>
        {item.ranking && <div className="mt-2 text-sm text-slate-600 dark:text-slate-300">
          <p className="break-all">URL: {item.target_url}</p>
          <p>{item.ranking.start_date && item.ranking.end_date ? `${fmtDate(item.ranking.start_date)} – ${fmtDate(item.ranking.end_date)}` : "Zeitraum unbekannt"} · {item.ranking.source === "api" ? "Search Console API" : "CSV-Import"}</p>
          {item.search_intent && item.intent_page_review && <p>Intent: {item.search_intent.intent} ({item.search_intent.provider}) · Seitentyp: {item.intent_page_review.page_type_label ?? "unbekannt"}{item.intent_page_review.page_type_source === "manual" ? " (manuell)" : ""}. {item.intent_page_review.reason}{item.intent_page_review.crawl_date ? ` · Crawl ${item.intent_page_review.crawl_date.slice(0, 10)}` : ""}</p>}
          {item.ranking.notes.map((note) => <p key={note}>{note}</p>)}
          {item.ranking.audit_rule && <Link to={`/audit/issues/${encodeURIComponent(item.ranking.audit_rule)}`} className="text-brand-700 underline dark:text-brand-300">Audit-Befund öffnen</Link>}
          {!item.ranking.crawl_found && <Link to="/crawler" className="text-brand-700 underline dark:text-brand-300">Crawl durchführen oder aktualisieren</Link>}
          <p>Die Werte zeigen eine Chance, keinen zugesicherten Rankinggewinn.</p>
          <p className="mt-2 text-xs">KI auf Anfrage: Projektdaten werden an den eingerichteten Anbieter übertragen; dabei können Kosten entstehen.</p>
          <Button size="sm" disabled={explanation.isPending} onClick={() => explanation.mutate()}>{explanation.isPending ? "KI erläutert …" : "Mit KI erläutern"}</Button>
          {explanation.error && <ErrorBox error={explanation.error} />}
          {explanation.data && <div className="mt-2 whitespace-pre-wrap rounded-lg bg-slate-50 p-3 dark:bg-slate-800"><strong>KI-Erklärung – bitte prüfen</strong><p>{explanation.data.output}</p></div>}
        </div>}
        {!!item.evidence.length && <dl className="mt-3 flex flex-wrap gap-x-5 gap-y-1 text-xs">
          {item.evidence.map((entry) => <div key={entry.label}><dt className="inline text-slate-500">{entry.label}: </dt>
            <dd className="inline font-medium">{String(entry.value ?? "–")}</dd></div>)}
        </dl>}
        <Link to={item.source.href} className="mt-3 inline-flex items-center gap-1 text-xs font-medium text-brand-700 hover:underline dark:text-brand-300">
          {item.source.label}{item.source.observed_at ? ` · ${fmtDate(item.source.observed_at)}` : ""}<ExternalLink className="h-3 w-3" />
        </Link>
      </div>
      <div className="flex shrink-0 flex-wrap gap-1.5">
        <Button size="sm" disabled={busy} onClick={() => onDecision(item, "snooze", 7)}>7 Tage</Button>
        <Button size="sm" disabled={busy} onClick={() => onDecision(item, "snooze", 30)}>30 Tage</Button>
        <Button size="sm" variant="ghost" disabled={busy} onClick={() => onDecision(item, "dismiss")}>Nicht relevant</Button>
        <Button size="sm" variant="primary" disabled={busy} onClick={() => onAccept(item)}>Als Maßnahme</Button>
      </div>
    </div>
  </Card></div>;
}

export default function PriorityCenter() {
  const { site } = useSite();
  const qc = useQueryClient();
  const [selected, setSelected] = useState<Candidate | null>(null);
  const [rankingOpen, setRankingOpen] = useState(false);
  const [title, setTitle] = useState("");
  const [priority, setPriority] = useState("3");
  const [dueDate, setDueDate] = useState("");
  const [notes, setNotes] = useState("");
  const path = `/sites/${site?.id}/priorities`;
  const query = useQuery<Result>({ queryKey: ["priorities", site?.id], queryFn: () => api.get(path, { include_hidden: true }), enabled: !!site });
  const location = useLocation();
  useEffect(() => {
    if (query.data && location.hash.startsWith("#ranking-")) setRankingOpen(true);
  }, [query.data, location.hash]);
  useEffect(() => {
    if (query.data && rankingOpen && location.hash.startsWith("#ranking-")) {
      document.getElementById(location.hash.slice(1))?.scrollIntoView();
    }
  }, [query.data, location.hash, rankingOpen]);
  const decision = useMutation({
    mutationFn: (body: Record<string, unknown>) => api.post(path + "/decisions", body),
    onSuccess: () => { setSelected(null); void qc.invalidateQueries({ queryKey: ["priorities", site?.id] }); void qc.invalidateQueries({ queryKey: ["seo-work", site?.id] }); },
  });
  const act = (item: Candidate, action: "snooze" | "dismiss", snoozeDays?: 7 | 30) => {
    const reason = action === "dismiss" ? window.prompt("Warum ist dieser Vorschlag nicht relevant?") : "";
    if (action === "dismiss" && !reason?.trim()) return;
    decision.mutate({ candidate_id: item.id, fingerprint: item.fingerprint, action, snooze_days: snoozeDays, reason });
  };
  const openConfirmation = (item: Candidate) => {
    const p = { now: 1, high: 2, week: 3, watch: 4, setup: 3 }[item.urgency];
    const days = { now: 0, high: 1, week: 7, watch: 30, setup: 30 }[item.urgency];
    const date = new Date(); date.setDate(date.getDate() + days);
    setSelected(item); setTitle(item.suggested_work?.title ?? item.title); setPriority(String(p));
    setDueDate(date.toISOString().slice(0, 10)); setNotes(item.suggested_work?.notes ?? "");
  };
  const restore = (item: Candidate) => decision.mutate({ candidate_id: item.id, fingerprint: item.fingerprint, action: "restore" });
  const isRanking = (item: Candidate) => !!item.ranking || item.key.startsWith("rank:");
  const recommendedId = query.data?.recommended?.id;
  const rankingItems = [
    ...(query.data?.ranking_opportunities ?? []),
    ...(query.data?.queue ?? []).filter((item) => item.key.startsWith("rank:")),
  ].filter((item, index, all) => item.id !== recommendedId && all.findIndex((other) => other.id === item.id) === index);

  return <div className="space-y-4">
    <PageHeader title="Prioritäten-Center" description="Führt dich anhand gespeicherter Projektdaten zur dringendsten nächsten Handlung. Die Reihenfolge ist regelbasiert; KI bestimmt keine Prioritäten." />
    {!site ? <Card><EmptyState title="Keine Website ausgewählt" /></Card> : query.isLoading ? <Card><Spinner /></Card>
      : query.error ? <ErrorBox error={query.error} onRetry={() => query.refetch()} /> : query.data && <>
        {selected && <Card title="Maßnahme bestätigen" description="Vor dem Anlegen kannst du Titel, Priorität, Fälligkeit und Notizen prüfen." className="border-brand-300" actions={<Button size="sm" variant="ghost" onClick={() => setSelected(null)}>Abbrechen</Button>}>
          <div role="dialog" aria-label="Maßnahme bestätigen" className="grid gap-3 md:grid-cols-2">
            <Field label="Titel"><Input value={title} maxLength={300} onChange={(e) => setTitle(e.target.value)} /></Field>
            <Field label="Priorität"><Select value={priority} onChange={(e) => setPriority(e.target.value)}>
              <option value="1">P1 · sofort</option><option value="2">P2 · hoch</option><option value="3">P3 · diese Woche</option><option value="4">P4 · beobachten</option>
            </Select></Field>
            <Field label="Fällig am"><Input type="date" value={dueDate} onChange={(e) => setDueDate(e.target.value)} /></Field>
            <Field label="Notizen"><Textarea rows={3} value={notes} maxLength={12000} onChange={(e) => setNotes(e.target.value)} /></Field>
            <div className="md:col-span-2"><Button variant="primary" loading={decision.isPending} disabled={!title.trim()} onClick={() => decision.mutate({
              candidate_id: selected.id, fingerprint: selected.fingerprint, action: "accept", title: title.trim(), priority: Number(priority), due_date: dueDate || null, notes,
            })}>Bestätigen und anlegen</Button></div>
          </div>
        </Card>}

        {query.data.recommended ? <section className="space-y-2"><div><h2 className="text-lg font-semibold">Jetzt erledigen</h2><p className="text-sm text-slate-500">Die aktuell dringendste unbehandelte Handlung.</p></div>
          <CandidateCard item={query.data.recommended} primary busy={decision.isPending} onAccept={openConfirmation} onDecision={act} /></section>
          : <Card><EmptyState icon={<CheckCircle2 className="h-6 w-6" />} title="Keine offene Empfehlung" description="Es gibt derzeit keine unbehandelte Priorität aus den verfügbaren Daten." /></Card>}

        {!!rankingItems.length && <details open={rankingOpen} onToggle={(event) => setRankingOpen(event.currentTarget.open)} className="rounded-xl border border-slate-200 bg-white p-4 dark:border-slate-700 dark:bg-slate-900">
          <summary className="cursor-pointer font-semibold">Ranking-Chancen und -Bewegungen <span className="text-sm font-normal text-slate-500">({rankingItems.length})</span></summary>
          <p className="mt-1 text-sm text-slate-500">Weitere Ranking-Hinweise bei Bedarf aufklappen.</p>
          <div className="mt-3 space-y-3">{rankingItems.map((item) => <CandidateCard key={item.id} item={item} busy={decision.isPending} onAccept={openConfirmation} onDecision={act} />)}</div>
        </details>}

        {query.data.queue.slice(1).some((item) => !isRanking(item)) && <section className="space-y-2"><h2 className="text-lg font-semibold">Danach</h2>
          {query.data.queue.slice(1).filter((item) => !isRanking(item)).map((item) => <CandidateCard key={item.id} item={item} busy={decision.isPending} onAccept={openConfirmation} onDecision={act} />)}
        </section>}

        <Card title="Voraussetzungen" description="Fehlende Daten oder Einrichtung – ausdrücklich kein SEO-Schaden.">
          {query.data.prerequisites.length ? <ul className="space-y-3">{query.data.prerequisites.map((item) => <li key={item.id} className="flex flex-wrap items-center gap-3 border-b border-slate-100 pb-3 last:border-0 last:pb-0 dark:border-slate-800">
            <Target className="h-5 w-5 text-brand-600" /><div className="min-w-0 flex-1"><div className="font-medium">{item.title}{item.optional && <Badge tone="gray">optional</Badge>}</div><p className="text-sm text-slate-500">{item.description}</p></div>
            <Link to={item.action?.href ?? item.source.href} className="inline-flex items-center gap-1 text-sm font-medium text-brand-700 hover:underline dark:text-brand-300">{item.action?.label ?? "Öffnen"}<ArrowRight className="h-4 w-4" /></Link>
            <Button size="sm" onClick={() => act(item, "snooze", 7)}>7 Tage</Button><Button size="sm" variant="ghost" onClick={() => act(item, "dismiss")}>Nicht relevant</Button>
          </li>)}</ul> : <p className="text-sm text-slate-500">Die wesentlichen Datenquellen sind eingerichtet.</p>}
        </Card>

        {!!query.data.active_work.length && <Card title="In Arbeit" description="Bereits bestätigte oder manuell angelegte offene Maßnahmen."><ul className="divide-y divide-slate-100 dark:divide-slate-800">
          {query.data.active_work.map((work) => <li key={work.id} className="flex flex-wrap items-center gap-3 py-2"><Badge tone={work.priority <= 2 ? "orange" : "gray"}>P{work.priority}</Badge>
            <div className="min-w-0 flex-1"><Link to="/seo-work" className="font-medium text-brand-700 hover:underline dark:text-brand-300">{work.title}</Link><p className="text-xs text-slate-500">{titleCase(work.status)}{work.due_date ? ` · fällig ${fmtDate(work.due_date)}` : ""}</p>
              {(work.estimated_minutes || work.dependency_notes) && <p className="text-xs text-slate-500">{work.estimated_minutes ? `Aufwand: ${work.estimated_minutes} Min.` : ""}{work.estimated_minutes && work.dependency_notes ? " · " : ""}{work.dependency_notes ? `Abhängigkeiten: ${work.dependency_notes}` : ""}</p>}
              {work.audit_recheck && <><p className="text-xs text-slate-500">Audit-Regel: {work.audit_recheck.baseline_count} Befunde in Crawl #{work.audit_recheck.baseline_crawl_id}, {work.audit_recheck.count} in Crawl #{work.audit_recheck.crawl_id}. {comparisonNote(work.audit_recheck)}Abdeckung und Regeln können abweichen; kein Nachweis einer Behebung.</p>
                <AuditRecheckDetails siteId={site!.id} itemId={work.id} /></>}</div>
          </li>)}
        </ul></Card>}

        {!!query.data.hidden.length && <Card title="Zurückgestellt" description="Erinnerte oder ausgeblendete Vorschläge können wieder eingeblendet werden."><ul className="space-y-2">
          {query.data.hidden.map((item) => <li key={item.id} className="flex flex-wrap items-center gap-3 rounded-lg bg-slate-50 p-3 dark:bg-slate-800/50"><CalendarClock className="h-4 w-4" />
            <div className="min-w-0 flex-1"><div className="font-medium">{item.title}</div><p className="text-xs text-slate-500">{item.state === "snoozed" ? `Erinnert bis ${fmtDate(item.snoozed_until)}` : `Nicht relevant: ${item.reason}`}</p></div>
            <Button size="sm" icon={<RotateCcw className="h-3.5 w-3.5" />} loading={decision.isPending} onClick={() => restore(item)}>Wieder einblenden</Button>
          </li>)}
        </ul></Card>}
        {decision.error && <ErrorBox error={decision.error} />}
        <Notice>{query.data.method.note}</Notice>
      </>}
  </div>;
}
