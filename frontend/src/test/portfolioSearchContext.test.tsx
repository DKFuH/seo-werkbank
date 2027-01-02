import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { expect, it, vi } from "vitest";
import { api } from "../lib/api";
import UrlPortfolio from "../pages/UrlPortfolio";

vi.mock("../lib/context", () => ({ useSite: () => ({ site: { id: 1, url: "https://example.test/" }, crawlId: 3 }) }));
vi.mock("../lib/api", () => ({ api: { get: vi.fn(), post: vi.fn(), download: vi.fn() } }));

it("lädt Suchkontext erst auf Klick und zeigt Intent mit Herkunft", async () => {
  const run = { id: 7, crawl_id: 3, status: "completed", created_at: "2027-01-01", summary: { urls: 1, indexable: 1, gsc: { available: true } } };
  vi.mocked(api.get).mockImplementation(async (path: string) => {
    if (path.endsWith("/search-context")) return { has_data: true, start_date: "2026-12-01", end_date: "2026-12-28", note: "GSC-Daten",
      items: [{ query: "küche kaufen", impressions: 40, clicks: 4, search_intent: { intent: "transactional", provider: "manual" },
        intent_page_review: { reason: "Bitte prüfen", page_type_label: "Artikel", page_type_source: "manual" }, other_url_count: 4,
        other_urls: [{ best_url: "https://example.test/produkt", impressions: 20, clicks: 2,
          intent_page_review: { reason: "Details prüfen", page_type_label: "Produktseite" } }] }] };
    if (path.endsWith("/rows")) return { total: 1, items: [{ id: 5, url: "https://example.test/a", status_code: 200,
      page_id: null, work_item_id: null, directory: "/", page_type: "article", data_complete: true,
      word_count: 100, inlinks: 1, gsc_clicks: 4, gsc_impressions: 40, score: { total: null, content: 0 },
      todo: "Prüfen", todo_rule: 1, todo_code: "review" }] };
    if (path.endsWith("/runs/7")) return run;
    if (path.endsWith("/runs")) return [run];
    return {};
  });
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(<QueryClientProvider client={client}><MemoryRouter><UrlPortfolio /></MemoryRouter></QueryClientProvider>);
  const button = await screen.findByRole("button", { name: "Suchanfragen prüfen" });
  expect(vi.mocked(api.get).mock.calls.some(([path]) => path.endsWith("/search-context"))).toBe(false);
  await userEvent.click(button);
  expect(await screen.findByText("küche kaufen")).toBeInTheDocument();
  expect(screen.getByText(/Seitentyp: Artikel \(manuell\)/)).toBeInTheDocument();
  expect(screen.getByText(/Weitere beobachtete URLs: 4 \(erste drei\)/)).toBeInTheDocument();
  expect(screen.getByText(/20 Impressionen · 2 Klicks/)).toHaveTextContent("Produktseite");
  client.clear();
});
