import { QueryClient, QueryClientProvider, useQuery } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { AiJobProgress, AiStoppedPartial, useAiJob, useAiResumeKey } from "../components/AiJob";
import { api } from "../lib/api";

vi.mock("../lib/api", () => ({ api: { get: vi.fn(), post: vi.fn() } }));
vi.mock("../lib/context", () => ({
  useAuth: () => ({ user: { id: 7 } }),
  useJobQuery: (id: number | undefined) => useQuery({
    queryKey: ["job", id], enabled: !!id, queryFn: () => api.get(`/jobs/${id}`),
  }),
}));

function Probe() {
  const run = useAiJob(() => ({ task: "explain_issue" }), useAiResumeKey("issue:1"));
  return <div>
    {run.isPending && <AiJobProgress progress={run.progress} />}
    {run.error && <p>{(run.error as Error).message}</p>}
    <AiStoppedPartial progress={run.progress} />
    {run.data && <p>Fertig: {String(run.data.output)}</p>}
  </div>;
}

function renderProbe() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(<QueryClientProvider client={client}><Probe /></QueryClientProvider>);
}

describe("useAiJob", () => {
  afterEach(() => { sessionStorage.clear(); vi.mocked(api.get).mockReset(); });

  it("resumes a stored job after a reload and shows its result", async () => {
    sessionStorage.setItem("seo-werkbank:ai-issue:1:7", "42");
    vi.mocked(api.get).mockResolvedValue({ id: 42, status: "completed", message: null, result: { output: "Erklärung" } });
    renderProbe();
    expect(await screen.findByText("Fertig: Erklärung")).toBeInTheDocument();
    expect(api.get).toHaveBeenCalledWith("/jobs/42");
  });

  it("keeps a stopped partial answer visible and marked as incomplete", async () => {
    sessionStorage.setItem("seo-werkbank:ai-issue:1:7", "43");
    vi.mocked(api.get).mockResolvedValue({
      id: 43, status: "cancelled", message: null,
      result: { partial_output: "Erster Teil", incomplete: true, stop_reason: "cancelled" },
    });
    renderProbe();
    expect(await screen.findByText("Unvollständige Teilantwort · abgebrochen")).toBeInTheDocument();
    expect(screen.getByText("Erster Teil")).toBeInTheDocument();
    expect(screen.getByText("KI-Auftrag abgebrochen.")).toBeInTheDocument();
    expect(screen.queryByText(/Fertig:/)).not.toBeInTheDocument();
  });

  it("shows the waiting message of a queued AI slot", async () => {
    sessionStorage.setItem("seo-werkbank:ai-issue:1:7", "44");
    vi.mocked(api.get).mockResolvedValue({ id: 44, status: "running", message: "Wartet auf einen freien KI-Platz", result: {} });
    renderProbe();
    expect(await screen.findByText("Wartet auf einen freien KI-Platz…")).toBeInTheDocument();
  });
});
