import { useMutation } from "@tanstack/react-query";
import { api } from "../lib/api";
import { useJobQuery } from "../lib/context";
import { Button, ErrorBox, Notice, Spinner } from "./ui";

export function AiOutputLimitNotice() {
  return <Notice tone="warn">Der Anbieter hat die Antwort am Tokenlimit beendet. Die Ausgabe kann unvollständig sein.</Notice>;
}

export function useAiJob<T = void>(payload: (input: T) => Record<string, unknown>) {
  const start = useMutation({ mutationFn: (input: T) => api.post<{ job_id: number }>("/ai/jobs", payload(input)) });
  const jobId = start.data?.job_id;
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
    data: job?.status === "completed" ? job.result : undefined,
    error: start.error ?? query.error ?? jobError,
    progress: {
      label: !jobId ? "KI-Auftrag wird gestartet…" : job?.status === "running" ? "KI-Anbieter wird gefragt…" : "KI-Auftrag wartet…",
      cancel: jobId ? () => cancel.mutate() : undefined,
      cancelling: cancel.isPending,
      cancelError: cancel.error,
    },
  };
}

export function AiJobProgress({ progress }: { progress: ReturnType<typeof useAiJob>["progress"] }) {
  return (
    <div className="space-y-2">
      <Spinner label={progress.label} />
      {progress.cancel && <Button size="sm" loading={progress.cancelling} onClick={progress.cancel}>Abbrechen</Button>}
      {progress.cancelError && <ErrorBox error={progress.cancelError} />}
    </div>
  );
}
