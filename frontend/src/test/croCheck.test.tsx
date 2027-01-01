import { QueryClient, QueryClientProvider, useQuery } from "@tanstack/react-query";
import { cleanup, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import CroCheck from "../components/CroCheck";
import { api } from "../lib/api";

vi.mock("../lib/api", () => ({ api: { get: vi.fn(), post: vi.fn(), blob: vi.fn() }, errorMessage: (e: Error) => e.message }));
vi.mock("../lib/context", () => ({
  useAuth: () => ({ user: { id: 7 } }),
  useJobQuery: (id: number | undefined) => useQuery({
    queryKey: ["job", id], enabled: !!id, queryFn: () => api.get(`/jobs/${id}`),
  }),
}));

const page = (n: number, visits: number | null = 100 - n) => ({ url: `https://example.org/${n}`, title: `Seite ${n}`, inlinks: 1, visits });
const candidates = (changes = {}) => ({
  source: "matomo", metric: "Einstiege", days: 90, warnings: [], browser_available: true, crawl_id: 1, total: 30,
  items: Array.from({ length: 30 }, (_, n) => page(n)), ...changes,
});
const finding = (code: string, status: string, title: string) => ({ code, status, title, detail: `Detail ${code}`, evidence: {}, basis: "heuristic" });
const run = { id: 5, crawl_id: 1, job_id: 9, status: "completed", error: null, created_at: "2026-12-31T10:00:00", finished_at: "2026-12-31T10:02:00",
  summary: { pages: 2, pages_with_errors: 1, source: "matomo", metric: "Einstiege", days: 90, warnings: [] } };
const detail = { ...run, items: [
  { id: 11, url: "https://example.org/0", title: "Seite 0", visits: 100, error: null, findings: {
    mobile: [finding("cta_missing", "issue", "Kein Handlungsaufruf erkannt"), finding("form_too_long", "unknown", "Pflichtfelder")],
    desktop: [finding("cta_missing", "issue", "Kein Handlungsaufruf erkannt"), finding("trust_not_detected", "ok", "Vertrauenshinweise erkannt")] } },
  { id: 12, url: "https://example.org/1", title: "Seite 1", visits: null, error: "Durch robots.txt gesperrt", findings: {} },
] };

let data: ReturnType<typeof candidates>;
let runs: object[];

function show() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(<QueryClientProvider client={client}><MemoryRouter><CroCheck siteId={3} /></MemoryRouter></QueryClientProvider>);
}

describe("CRO-Seitencheck", () => {
  beforeEach(() => {
    data = candidates();
    runs = [];
    vi.mocked(api.get).mockImplementation(async (path) => {
      if (path.endsWith("/candidates")) return data;
      if (path.endsWith("/runs")) return runs;
      if (/\/runs\/\d+$/.test(path)) return detail;
      return { id: 9, status: "completed", result: { output: "KI-Antwort" } };
    });
    vi.mocked(api.post).mockResolvedValue({ job_id: 9 });
    vi.mocked(api.blob).mockResolvedValue(new Blob(["x"], { type: "image/jpeg" }));
  });
  afterEach(() => { cleanup(); vi.clearAllMocks(); sessionStorage.clear(); });

  it("blocks the start and links the guide without a browser", async () => {
    data = candidates({ browser_available: false });
    show();
    expect(await screen.findByRole("link", { name: /Anleitung/ })).toHaveAttribute("href", expect.stringContaining("TECHNICAL_DIAGNOSTICS"));
    expect(screen.getByRole("button", { name: /Check starten/ })).toBeDisabled();
  });

  it("links to the crawler without a crawl", async () => {
    data = candidates({ crawl_id: null, items: [], total: 0 });
    show();
    expect(await screen.findByRole("link", { name: /Crawl/ })).toHaveAttribute("href", "/crawler");
  });

  it("shows source, metric, period and warnings", async () => {
    data = candidates({ source: "ga4", metric: "Sitzungen", warnings: ["Matomo: nicht erreichbar"] });
    show();
    await userEvent.setup().selectOptions(await screen.findByRole("combobox", { name: "Besucherdaten aus" }), "ga4");
    expect(await screen.findByText(/GA4 · Sitzungen · letzte 90 Tage/)).toBeInTheDocument();
    expect(api.get).toHaveBeenCalledWith("/sites/3/cro/candidates", { source: "ga4", q: "" });
    expect(screen.getByText(/Matomo: nicht erreichbar/)).toBeInTheDocument();
  });

  it("never shows missing visitor data as zero", async () => {
    data = candidates({ source: "none", metric: "", items: [page(0, null)], total: 1 });
    show();
    expect(await screen.findByText(/Keine Besucherdaten/)).toBeInTheDocument();
    const row = screen.getByRole("checkbox", { name: /Seite 0/ }).closest("label")!;
    expect(within(row).queryByText(/^0/)).not.toBeInTheDocument();
  });

  it("preselects 10 pages, stops at 25 and starts with the chosen pages", async () => {
    show();
    const user = userEvent.setup();
    const boxes = await screen.findAllByRole("checkbox");
    await waitFor(() => expect(boxes.filter((b) => (b as HTMLInputElement).checked)).toHaveLength(10));
    for (const box of boxes.slice(10, 25)) await user.click(box);
    expect(boxes[25]).toBeDisabled();
    expect(boxes[0]).toBeEnabled();
    await user.click(screen.getByRole("button", { name: /Check starten/ }));
    expect(api.post).toHaveBeenCalledWith("/sites/3/cro/runs", { source: "none", urls: data.items.slice(0, 25).map((i) => i.url), device_focus: "neutral", dynamic_wait_seconds: 0, page_intents: {} });
  });

  it("shows findings of both views, unknown checks and page errors", async () => {
    runs = [run];
    show();
    const issue = await screen.findByText("Kein Handlungsaufruf erkannt");
    expect(issue.closest("li")).toHaveTextContent("Handy, Desktop");
    expect(screen.getByText("Pflichtfelder").closest("li")).toHaveTextContent("nicht prüfbar");
    expect(screen.getByText("Durch robots.txt gesperrt")).toBeInTheDocument();
    expect(screen.getByText(/Faustregeln/)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /Prioritäten-Center/ })).toHaveAttribute("href", "/priorities");
    expect(api.blob).not.toHaveBeenCalled();
  });

  it("shows a newly started run even if an older one was selected", async () => {
    const older = { ...run, id: 4 };
    runs = [run, older];
    show();
    const user = userEvent.setup();
    await user.selectOptions(await screen.findByRole("combobox", { name: "Prüflauf" }), "4");
    vi.mocked(api.post).mockImplementation(async () => { runs = [{ ...run, id: 6, status: "running" }, run, older]; return {}; });
    await user.click(screen.getByRole("button", { name: /Check starten/ }));
    expect(await screen.findByRole("progressbar")).toBeInTheDocument();
  });

  it("loads screenshots on demand and asks the AI only after a click", async () => {
    runs = [run];
    show();
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: /Screenshots und KI-Bewertung/ }));
    expect(await screen.findByAltText("Erster Bildschirm auf dem Handy: Seite 0")).toHaveAttribute("src", "data:image/jpeg;base64,eA=="); // the app's CSP blocks blob: images
    expect(api.post).not.toHaveBeenCalled();
    await user.click(screen.getByRole("button", { name: /KI-Bewertung anfordern/ }));
    expect(api.post).toHaveBeenCalledWith("/ai/jobs", { task: "cro_assessment", site_id: 3, cro_result_id: 11 });
    expect(await screen.findByText("KI-Antwort")).toBeInTheDocument();
  });

  // Provider-free, manually configurable run options.
  it("passes device focus, dynamic probe and selected intent", async () => {
    data = candidates({ items: [page(0, null)], total: 1 });
    runs = [];
    vi.mocked(api.get).mockImplementation(async path => path.endsWith("/candidates") ? data : runs);
    vi.mocked(api.post).mockResolvedValue({});
    show();
    const user = userEvent.setup();
    await user.selectOptions(await screen.findByRole("combobox", { name: "Gerätefokus" }), "mobile");
    await user.selectOptions(screen.getByRole("combobox", { name: "Zeit- und Scrollprüfung" }), "45");
    await user.selectOptions(await screen.findByRole("combobox", { name: "Suchintention: Seite 0" }), "transactional");
    await user.click(screen.getByRole("button", { name: /Check starten/ }));
    expect(api.post).toHaveBeenCalledWith("/sites/3/cro/runs", { source: "none", urls: [page(0).url],
      device_focus: "mobile", dynamic_wait_seconds: 45, page_intents: { [page(0).url]: "transactional" } });
  });
});
