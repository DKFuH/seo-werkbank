import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";
import { api } from "../lib/api";
import PriorityCenter from "../pages/PriorityCenter";

vi.mock("../lib/context", () => ({ useSite: () => ({ site: { id: 1 } }) }));
vi.mock("../lib/api", () => ({ api: { get: vi.fn(), post: vi.fn() } }));

describe("Ranking-Chancen", () => {
  it("zeigt den Regelvorschlag und ruft die KI nur auf Klick ab", async () => {
    const item = { id: "candidate123", key: "gsc-opportunity:test", fingerprint: "fingerprint123", kind: "content",
      title: "Suchchance prüfen: Küche", description: "Suchintention prüfen.", urgency: "week", impact: 1,
      business_weight: 1, confidence: "derived", effort: "medium", target_url: "https://example.de/kueche",
      source: { label: "Content-Refresh", href: "/content-refresh", observed_at: null }, evidence: [],
      ranking: { query: "Küche", position: 8, impressions: 100, clicks: 2, start_date: null, end_date: null,
        source: "csv", crawl_found: false, notes: [] }, suggested_work: { kind: "content", title: "Prüfen", notes: "Prüfen" } };
    vi.mocked(api.get).mockResolvedValue({ recommended: item, queue: [item], ranking_opportunities: [item],
      prerequisites: [], active_work: [], hidden: [], counts: {}, method: { note: "Regelbasiert" } });
    vi.mocked(api.post).mockResolvedValue({ output: "Inhalt prüfen" });
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(<QueryClientProvider client={client}><MemoryRouter><PriorityCenter /></MemoryRouter></QueryClientProvider>);
    expect(await screen.findByText("Suchchance prüfen: Küche")).toBeInTheDocument();
    expect(api.post).not.toHaveBeenCalled();
    await userEvent.click(screen.getByRole("button", { name: "Mit KI erläutern" }));
    expect(await screen.findByText("Inhalt prüfen")).toBeInTheDocument();
    expect(api.post).toHaveBeenCalledWith("/sites/1/priorities/ranking-explanation", { candidate_id: item.id, fingerprint: item.fingerprint });
    client.clear();
  });

  it("fasst weitere Ranking-Chancen und Bewegungen eingeklappt zusammen", async () => {
    const base = { fingerprint: "fingerprint123", kind: "content", description: "Prüfen", urgency: "week", impact: 1,
      business_weight: 1, confidence: "derived", effort: "medium", target_url: "https://example.de/",
      source: { label: "Quelle", href: "/content-refresh", observed_at: null }, evidence: [] };
    const main = { ...base, id: "main", key: "audit:1", title: "Wichtiger Audit-Befund" };
    const movement = { ...base, id: "movement", key: "rank:1", title: "Rankingbewegung prüfen" };
    const opportunity = { ...base, id: "opportunity", key: "gsc-opportunity:test", title: "Weitere Suchchance",
      ranking: { query: "Küche", position: 8, impressions: 100, clicks: 2, start_date: null, end_date: null,
        source: "csv", crawl_found: false, notes: [] } };
    vi.mocked(api.get).mockResolvedValue({ recommended: main, queue: [main, movement, opportunity],
      ranking_opportunities: [opportunity], prerequisites: [], active_work: [], hidden: [], counts: {}, method: { note: "Regelbasiert" } });
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(<QueryClientProvider client={client}><MemoryRouter><PriorityCenter /></MemoryRouter></QueryClientProvider>);
    expect(await screen.findByText("Wichtiger Audit-Befund")).toBeVisible();
    const summary = screen.getByText(/Ranking-Chancen und -Bewegungen/);
    const details = summary.closest("details");
    expect(details).not.toHaveAttribute("open");
    expect(summary).toHaveTextContent("(2)");
    await userEvent.click(summary);
    expect(details).toHaveAttribute("open");
    expect(screen.getByText("Rankingbewegung prüfen")).toBeVisible();
    expect(screen.getByText("Weitere Suchchance")).toBeVisible();
    client.clear();
  });

});
