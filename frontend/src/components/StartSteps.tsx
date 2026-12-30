import { useQuery } from "@tanstack/react-query";
import { ArrowRight, Check, Minus } from "lucide-react";
import { Link } from "react-router-dom";
import { api } from "../lib/api";
import type { Site } from "../lib/context";
import { type Priorities, type Step, startSteps } from "../lib/startSteps";
import { Card, ErrorBox, Spinner } from "./ui";

const stateLabel: Record<Step["state"], string> = { done: "erledigt", skipped: "übersprungen", open: "offen" };

function NextStep({ title, why, href, action }: { title: string; why: string; href: string; action: string }) {
  return (
    <div className="flex flex-wrap items-center gap-3 rounded-xl bg-brand-50 p-4 dark:bg-brand-900/25">
      <div className="min-w-0 flex-1 basis-60">
        <p className="text-xs font-semibold uppercase tracking-wide text-brand-700 dark:text-brand-300">Dein nächster Schritt</p>
        <p className="font-semibold">{title}</p>
        <p className="text-sm text-slate-600 dark:text-slate-300">{why}</p>
      </div>
      <Link to={href} className="dashboard-action bg-brand-600 text-white hover:bg-brand-700">{action}<ArrowRight className="h-4 w-4 shrink-0" /></Link>
    </div>
  );
}

export default function StartSteps({ site }: { site?: Site | null }) {
  // Same key and request as the Prioritäten-Center, so both show the same state.
  const q = useQuery<Priorities>({
    queryKey: ["priorities", site?.id], queryFn: () => api.get(`/sites/${site!.id}/priorities`, { include_hidden: true }),
    enabled: !!site, refetchInterval: site?.active_crawl ? 5000 : false,
  });
  if (site && q.isLoading) return <Card><Spinner /></Card>;
  if (q.error) return <ErrorBox error={q.error} onRetry={() => q.refetch()} />;

  const steps = startSteps(!!site, q.data);
  const current = steps.find((step) => step.state === "open");
  const skipped = steps.filter((step) => step.state === "skipped").length;
  const recommended = q.data?.recommended;

  const list = (
    <ol className="divide-y divide-slate-100 dark:divide-slate-800">
      {steps.map((step, index) => (
        <li key={step.title} aria-current={step === current ? "step" : undefined} className="flex items-center gap-3 py-2.5">
          <span aria-hidden="true" className={`flex h-7 w-7 shrink-0 items-center justify-center rounded-full text-sm font-semibold ${step.state === "done" ? "bg-emerald-600 text-white" : step === current ? "bg-brand-600 text-white" : "bg-slate-100 text-slate-600 dark:bg-slate-800 dark:text-slate-300"}`}>
            {step.state === "done" ? <Check className="h-4 w-4" /> : step.state === "skipped" ? <Minus className="h-4 w-4" /> : index + 1}
          </span>
          <div className="min-w-0 flex-1">
            <p className="text-sm font-medium">{step.title} <span className="sr-only">({stateLabel[step.state]})</span>
              {step.state === "skipped" && <span aria-hidden="true" className="text-xs font-normal text-slate-500"> übersprungen</span>}</p>
            <p className="text-xs text-slate-500 dark:text-slate-400">{step.why}</p>
          </div>
          {step.state !== "done" && <Link to={step.href} aria-label={`${step.title} öffnen`} className="shrink-0 text-sm font-medium text-brand-700 hover:underline dark:text-brand-300">Öffnen</Link>}
        </li>
      ))}
    </ol>
  );

  if (current) {
    return (
      <Card title={`In ${steps.length} Schritten zum Ergebnis`}>
        {list}
        <div className="mt-3"><NextStep title={current.title} why={current.why} href={current.href} action={current.action} /></div>
      </Card>
    );
  }
  return (
    <div className="space-y-3">
      <details className="rounded-xl border border-slate-200 px-4 py-2 dark:border-slate-800">
        <summary className="cursor-pointer text-sm font-medium">Grundeinrichtung abgeschlossen{skipped ? ` (${skipped} übersprungen)` : ""}</summary>
        {list}
      </details>
      {recommended && <NextStep title={recommended.title} why={recommended.description} href={recommended.source.href} action="Jetzt erledigen" />}
    </div>
  );
}
