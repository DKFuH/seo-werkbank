import { useMutation } from "@tanstack/react-query";
import { useMemo } from "react";
import { api } from "../lib/api";
import { useAuth, useJobQuery } from "../lib/context";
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

const STOP_REASONS: Record<string, string> = {
  cancelled: "abgebrochen",
  timeout: "Zeitlimit erreicht",
  provider_error: "Fehler beim KI-Anbieter",
  stream_ended: "Antwortstrom ohne Abschluss beendet",
  interrupted: "durch Serverneustart unterbrochen",
};

export function stopReasonLabel(reason?: string) {
  return (reason && STOP_REASONS[reason]) || "vorzeitig beendet";
}

export function AiOutputLimitNotice() {
  return <Notice tone="warn">Der Anbieter hat die Antwort am Tokenlimit beendet. Die Ausgabe kann unvollständig sein.</Notice>;
}

/** sessionStorage key so a running or finished AI job survives a reload of the same tab and account. */
export function useAiResumeKey(scope: string) {
  const { user } = useAuth();
  return user ? `seo-werkbank:ai-${scope}:${user.id}` : undefined;
}

export function useAiJob<T = void>(payload: (input: T) => Record<string, unknown>, resumeKey?: string) {
  const resumedId = useMemo(() => {
    if (!resumeKey) return undefined;
    try { return Number(sessionStorage.getItem(resumeKey)) || undefined; } catch { return undefined; }
  }, [resumeKey]);
  const start = useMutation({
    mutationFn: (input: T) => api.post<{ job_id: number }>("/ai/jobs", payload(input)),
    onSuccess: ({ job_id }) => {
      if (!resumeKey) return;
      try { sessionStorage.setItem(resumeKey, String(job_id)); } catch { /* storage disabled */ }
    },
  });
  // Once a new run was requested, the stored id of an earlier run must not stand in for it.
  const jobId = start.data?.job_id ?? (start.isIdle ? resumedId : undefined);
  const query = useJobQuery(jobId);
  const job = query.data;
  const cancel = useMutation({
    mutationFn: () => api.post(`/jobs/${jobId}/cancel`, {}),
    onSuccess: () => { void query.refetch(); },
  });
  const isPending = start.isPending || (!!jobId && !query.error && (!job || job.status === "queued" || job.status === "running"));
  const jobError = job?.status === "failed" ? new Error(job.error ?? "KI-Auftrag fehlgeschlagen.")
    : job?.status === "cancelled" ? new Error("KI-Auftrag abgebrochen.") : null;
  const stopped = (job?.status === "failed" || job?.status === "cancelled") && job.result?.incomplete === true
    && typeof job.result.partial_output === "string"
    ? { text: job.result.partial_output as string, reason: stopReasonLabel(job.result.stop_reason as string | undefined) }
    : undefined;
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
      stopped,
    },
  };
}

/** Text the provider had streamed before a job stopped. Shown as incomplete, never as a finished answer. */
export function AiStoppedPartial({ progress }: { progress?: ReturnType<typeof useAiJob>["progress"] }) {
  const stopped = progress?.stopped;
  if (!stopped) return null;
  return (
    <div className="mt-2 space-y-1 rounded-lg border border-amber-200 bg-amber-50 p-3 dark:border-amber-900/60 dark:bg-amber-950/30">
      <p className="text-sm font-medium text-amber-900 dark:text-amber-200">Unvollständige Teilantwort · {stopped.reason}</p>
      <div className="whitespace-pre-wrap break-words text-sm text-slate-700 dark:text-slate-300">{stopped.text}</div>
    </div>
  );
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
