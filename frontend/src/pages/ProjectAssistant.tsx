import { Sparkles } from "lucide-react";
import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { AiJobProgress, AiOutputLimitNotice, aiResultLabel, AiStoppedPartial, useAiJob, useAiResumeKey } from "../components/AiJob";
import { Button, Card, EmptyState, ErrorBox, Field, Notice, PageHeader, Select, Spinner, Textarea } from "../components/ui";
import { type Site, useSite } from "../lib/context";

type Answer = {
  output: string;
  truncated?: boolean;
  provider?: string;
  model?: string;
  profile?: string;
  sources?: Source[];
  missing_sources?: string[];
  context_trimmed?: string[];
  evidence_check?: { unverified_numbers: string[]; cited?: string[]; unknown?: string[] };
};
type Source = { id?: string; label: string; href: string; period: string | null };

/** Renders [S1]-style citations as links to the cited source; unknown ids stay visibly marked. */
export function CitedText({ text, sources = [] }: { text: string; sources?: Source[] }) {
  const byId = new Map(sources.filter((s) => s.id).map((s) => [s.id as string, s]));
  return <>{text.split(/(\[S\d{1,3}\])/g).map((part, index) => {
    const id = /^\[(S\d{1,3})\]$/.exec(part)?.[1];
    if (!id) return part;
    const source = byId.get(id);
    return source
      ? <Link key={index} to={source.href} title={`${source.label}${source.period ? ` · ${source.period}` : ""}`}
        className="rounded bg-brand-50 px-1 text-xs font-medium text-brand-800 hover:underline dark:bg-brand-900/30 dark:text-brand-200">{id}</Link>
      : <span key={index} title="Diese Quelle wurde nicht bereitgestellt" className="rounded bg-red-50 px-1 text-xs font-medium text-red-700 dark:bg-red-950/40 dark:text-red-300">{id}?</span>;
  })}</>;
}

function EvidenceWarnings({ answer }: { answer: Answer }) {
  const check = answer.evidence_check;
  const numbers = check?.unverified_numbers ?? [];
  const unknown = check?.unknown ?? [];
  return <>
    {numbers.length > 0 && <Notice tone="warn">
      Diese Zahlen stehen nicht in den bereitgestellten Projektdaten: {numbers.join(", ")}. Vor dem Weiterverwenden prüfen.
    </Notice>}
    {unknown.length > 0 && <Notice tone="warn">Die Antwort verweist auf nicht bereitgestellte Quellen: {unknown.join(", ")}.</Notice>}
    {!!answer.context_trimmed?.length && <p className="text-xs text-slate-500 dark:text-slate-400">
      Für das Kontextfenster des Modells wurden Daten gekürzt ({answer.context_trimmed.join(", ")}).
    </p>}
  </>;
}

type Turn = { question: string; answer: Answer };
type Stored = { turns: Turn[]; submitted: string };

function readStored(key: string | undefined): Stored {
  if (!key) return { turns: [], submitted: "" };
  try {
    const value = JSON.parse(sessionStorage.getItem(key) ?? "null");
    if (value && Array.isArray(value.turns) && typeof value.submitted === "string") return value;
  } catch { /* storage disabled or invalid */ }
  return { turns: [], submitted: "" };
}

function Conversation({ site }: { site: Site }) {
  // The conversation and the running job survive a reload of this tab (sessionStorage, per account and project).
  const resumeKey = useAiResumeKey(`project-chat:${site.id}`);
  const storeKey = resumeKey && `${resumeKey}:conversation`;
  const [initial] = useState(() => readStored(storeKey));
  const [question, setQuestion] = useState("");
  const [submitted, setSubmitted] = useState(initial.submitted);
  const [turns, setTurns] = useState<Turn[]>(initial.turns);
  const run = useAiJob((text: string) => ({
    task: "project_chat", site_id: site.id, question: text,
    history: turns.slice(-4).map((turn) => ({ question: turn.question, answer: Array.from(turn.answer.output).slice(0, 1200).join("") })),
  }), resumeKey);
  const answer = run.data as Answer | undefined;
  useEffect(() => {
    // After a reload the mutation variables are gone; the stored question then belongs to the resumed job.
    if (!answer || !submitted || (run.variables !== undefined && run.variables !== submitted)) return;
    setTurns((previous) => [...previous, { question: submitted, answer }]);
    setSubmitted("");
    setQuestion("");
  }, [answer, run.variables, submitted]);
  useEffect(() => {
    if (!storeKey) return;
    try { sessionStorage.setItem(storeKey, JSON.stringify({ turns: turns.slice(-20), submitted })); } catch { /* storage disabled */ }
  }, [storeKey, turns, submitted]);

  return <div className="space-y-4">
    {turns.map((turn, index) => <Card key={index} title={turn.question} description={aiResultLabel(turn.answer)}>
      {turn.answer.truncated && <AiOutputLimitNotice />}
      <p className="whitespace-pre-wrap break-words text-sm"><CitedText text={turn.answer.output} sources={turn.answer.sources} /></p>
      <div className="mt-3 space-y-2"><EvidenceWarnings answer={turn.answer} /></div>
      {!!turn.answer.sources?.length && <ul aria-label="Bereitgestellte Quellen" className="mt-4 flex flex-wrap gap-2 text-sm">
        {turn.answer.sources.map((source) => <li key={source.href}>
          <Link className="block rounded-lg bg-brand-50 px-3 py-1.5 text-brand-800 hover:underline dark:bg-brand-900/30 dark:text-brand-200"
            to={source.href}>{source.id ? `[${source.id}] ` : ""}{source.label}{source.period ? ` · ${source.period}` : ""}</Link>
        </li>)}
      </ul>}
      {!!turn.answer.missing_sources?.length && <details className="mt-3 text-xs text-slate-600 dark:text-slate-300">
        <summary className="cursor-pointer">Fehlende Daten im Projektkontext</summary>
        <ul className="mt-1 list-disc space-y-0.5 pl-5">{turn.answer.missing_sources.map((gap) => <li key={gap}>{gap}</li>)}</ul>
      </details>}
    </Card>)}
    {run.isPending && <Card title={submitted}><AiJobProgress progress={run.progress} /></Card>}
    {run.error && <>
      <ErrorBox error={run.error} />
      <AiStoppedPartial progress={run.progress} />
    </>}
    <Card title={turns.length ? "Anschlussfrage" : "Frage zum Projekt"}>
      <form className="space-y-3" onSubmit={(event) => {
        event.preventDefault();
        const text = question.trim();
        if (!text || run.isPending) return;
        setSubmitted(text);
        run.mutate(text);
      }}>
        <Field label="Deine Frage" hint="Die letzten vier Antworten und Fragen dienen als Gesprächskontext.">
          <Textarea rows={3} value={question} maxLength={800} required disabled={run.isPending}
            onChange={(event) => setQuestion(event.target.value)} placeholder="Welche technischen Befunde sollte ich zuerst prüfen?" />
        </Field>
        <Button type="submit" variant="primary" icon={<Sparkles className="h-4 w-4" />}
          disabled={!question.trim() || run.isPending}>Frage stellen</Button>
      </form>
    </Card>
  </div>;
}

export default function ProjectAssistant() {
  const { site, sites, loading, setSiteId } = useSite();
  return <>
    <PageHeader title="SEO-Assistent" description="Stelle Fragen zu den gespeicherten Daten einer Website." />
    {loading ? <Spinner /> : site ? <>
      <div className="mb-4 max-w-sm">
        <Field label="Projekt auswählen">
          <Select aria-label="Projekt auswählen" value={site.id} onChange={(event) => setSiteId(Number(event.target.value))}>
            {sites.map((entry) => <option key={entry.id} value={entry.id}>{entry.name} · {entry.domain}</option>)}
          </Select>
        </Field>
      </div>
      <Conversation key={site.id} site={site} />
    </> : <Card><EmptyState title="Kein Projekt vorhanden" action={<Link className="text-brand-700 hover:underline dark:text-brand-300" to="/sites">Website anlegen</Link>} /></Card>}
  </>;
}
