import { useMutation } from "@tanstack/react-query";
import { useState } from "react";
import { api } from "../lib/api";
import { useJobQuery } from "../lib/context";
import { Button, ErrorBox, Notice, Spinner } from "./ui";

export const AI_PROFILE_LABELS: Record<string, string> = {
  default: "Standard",
  summary: "Zusammenfassung",
  technical: "Technische Analyse",
  content: "Content-Briefing",
};

export function aiResultLabel(result: { provider?: string; model?: string; profile?: string; billing_note?: string }) {
  return [result.provider, result.model, result.profile && AI_PROFILE_LABELS[result.profile],
    result.billing_note && "über externe API abgerechnet"].filter(Boolean).join(" · ");
}

export function AiOutputLimitNotice() {
  return <Notice tone="warn">Der Anbieter hat die Antwort am Tokenlimit beendet. Die Ausgabe kann unvollständig sein.</Notice>;
}

export function useAiJob<T = void>(payload: (input: T) => Record<string, unknown>, resumeKey?: string) {
  const [resumedId] = useState(() => {
    if (!resumeKey) return undefined;
    try { return Number(sessionStorage.getItem(resumeKey)) || undefined; } catch { return undefined; }
  });
  const start = useMutation({
    mutationFn: (input: T) => api.post<{ job_id: number }>("/ai/jobs", payload(input)),
    onSuccess: ({ job_id }) => {
      if (!resumeKey) return;
      try { sessionStorage.setItem(resumeKey, String(job_id)); } catch { /* storage disabled */ }
    },
  });
  const jobId = start.data?.job_id ?? resumedId;
  const query = useJobQuery(jobId);
  const job = query.data;
  const cancel = useMutation({
    mutationFn: () => api.post(`/jobs/${jobId}/cancel`, {}),
    onSuccess: () => { void query.refetch(); },
  });
  const isPending = start.isPending || (!!jobId && !query.error && (!job || job.status === "queued" || job.status === "running"));
  const jobError = job?.status === "failed" ? new Error(job.error ?? "KI-Auftrag fehlgeschlagen.")
    : job?.status === "cancelled" ? new Error("KI-Auftrag abgebrochen.") : null;
  return {
    mutate: start.mutate,
    variables: start.variables,
    isPending,
    completedJobId: job?.status === "completed" ? jobId : undefined,
    data: job?.status === "completed" ? job.result : undefined,
    error: start.error ?? query.error ?? jobError,
    progress: {
      label: !jobId ? "KI-Auftrag wird gestartet…" : job?.status === "running" ? `${job.message || "KI-Anbieter wird gefragt"}…` : "KI-Auftrag wartet…",
      cancel: jobId ? () => cancel.mutate() : undefined,
      cancelling: cancel.isPending,
      cancelError: cancel.error,
      partialOutput: job?.status === "running" && typeof job.result.partial_output === "string" ? job.result.partial_output : undefined,
    },
  };
}

export function AiJobProgress({ progress }: { progress: ReturnType<typeof useAiJob>["progress"] }) {
  return (
    <div className="space-y-2">
      <Spinner label={progress.label} />
      {progress.partialOutput && <div>
        <p className="mb-1 text-sm font-medium">Teilantwort · unvollständig</p>
        <div className="whitespace-pre-wrap break-words text-sm text-slate-700 dark:text-slate-300">{progress.partialOutput}</div>
      </div>}
      {progress.cancel && <Button size="sm" loading={progress.cancelling} onClick={progress.cancel}>Abbrechen</Button>}
      {progress.cancelError && <ErrorBox error={progress.cancelError} />}
    </div>
  );
}
