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
  it("lädt URL-Nachprüfung erst auf Klick und zeigt unbekannte Seiten", async () => {
    vi.mocked(api.get).mockImplementation(async (path: string) => path.includes("audit-recheck/5")
      ? { available: true, sampled: 2, truncated: false, same_config: false, config_status: "unknown", model_status: "different",
          counts: { reported: 0, not_reported: 1, unknown: 1 },
          evidence_field: "title", items: [{ url: "https://example.de/weg", status: "unknown", direct_observation: "unknown" }] }
      : { recommended: null, queue: [], ranking_opportunities: [], prerequisites: [], hidden: [], counts: {},
          method: { note: "Regelbasiert" }, active_work: [{ id: 5, title: "Audit prüfen", status: "planned", priority: 2, due_date: null,
            audit_recheck: { baseline_crawl_id: 1, crawl_id: 2, baseline_count: 2, count: 0, same_config: true } }] });
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(<QueryClientProvider client={client}><MemoryRouter><PriorityCenter /></MemoryRouter></QueryClientProvider>);
    await userEvent.click(await screen.findByRole("button", { name: "Ursprüngliche URLs nachprüfen" }));
    expect(await screen.findByText(/nicht auswertbar: 1/i)).toBeInTheDocument();
    expect(screen.getByText(/Nicht erneut gemeldet bedeutet nicht automatisch behoben/)).toBeInTheDocument();
    expect(screen.getByText(/Crawl-Einstellungen sind nicht sicher vergleichbar/)).toHaveTextContent("Bewertungsmodelle unterscheiden sich");
    expect(screen.getByText(/Direktbeleg nur aus erfolgreichem/)).toBeInTheDocument();
    expect(screen.getByText(/Title: nicht sicher auswertbar/)).toBeInTheDocument();
    expect(api.get).toHaveBeenCalledWith("/sites/1/priorities/audit-recheck/5");
    client.clear();
  });

  it("zeigt Audit-Nachprüfung samt Grenzen bei abweichenden Einstellungen", async () => {
    vi.mocked(api.get).mockResolvedValue({ recommended: null, queue: [], ranking_opportunities: [],
      prerequisites: [], hidden: [], counts: {}, method: { note: "Regelbasiert" }, active_work: [
        { id: 5, title: "Audit prüfen", status: "planned", priority: 2, due_date: null,
          audit_recheck: { baseline_crawl_id: 1, crawl_id: 2, baseline_count: 3, count: 0, same_config: false, config_status: "different", model_status: "unknown" } },
      ] });
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(<QueryClientProvider client={client}><MemoryRouter><PriorityCenter /></MemoryRouter></QueryClientProvider>);
    const review = await screen.findByText(/3 Befunde in Crawl #1, 0 in Crawl #2/);
    expect(review).toHaveTextContent("Crawl-Einstellungen unterscheiden sich");
    expect(review).toHaveTextContent("Bewertungsmodell unbekannt");
    expect(review).toHaveTextContent("kein Nachweis einer Behebung");
    client.clear();
  });

  it("zeigt den Regelvorschlag und ruft die KI nur auf Klick ab", async () => {
    const item = { id: "candidate123", key: "gsc-opportunity:test", fingerprint: "fingerprint123", kind: "content",
      title: "Suchchance prüfen: Küche", description: "Suchintention prüfen.", urgency: "week", impact: 1,
      business_weight: 1, confidence: "derived", effort: "medium", target_url: "https://example.de/kueche",
      source: { label: "Content-Refresh", href: "/content-refresh", observed_at: null }, evidence: [],
      search_intent: { intent: "transactional", provider: "manual" },
      intent_page_review: { reason: "Bitte Inhalt prüfen.", page_type_label: "Artikel", page_type_source: "manual" },
      ranking: { query: "Küche", position: 8, impressions: 100, clicks: 2, start_date: null, end_date: null,
        source: "csv", crawl_found: false, notes: [] }, suggested_work: { kind: "content", title: "Prüfen", notes: "Prüfen" } };
    vi.mocked(api.get).mockResolvedValue({ recommended: item, queue: [item], ranking_opportunities: [item],
      prerequisites: [], active_work: [], hidden: [], counts: {}, method: { note: "Regelbasiert" } });
    vi.mocked(api.post).mockResolvedValue({ output: "Inhalt prüfen" });
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(<QueryClientProvider client={client}><MemoryRouter><PriorityCenter /></MemoryRouter></QueryClientProvider>);
    expect(await screen.findByText("Suchchance prüfen: Küche")).toBeInTheDocument();
    expect(screen.getByText(/Seitentyp: Artikel \(manuell\)/)).toBeInTheDocument();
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
