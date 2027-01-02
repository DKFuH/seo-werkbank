import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { expect, it, vi } from "vitest";
import { api } from "../lib/api";
import ContentIntelligence from "../pages/ContentIntelligence";

vi.mock("../lib/context", () => ({ useSite: () => ({ site: { id: 1 } }) }));
vi.mock("../lib/api", () => ({ api: { get: vi.fn(), post: vi.fn(), patch: vi.fn(), del: vi.fn() } }));

it("zeigt den manuellen Katalog und kennzeichnet begrenzte Crawl-Treffer", async () => {
  vi.mocked(api.get).mockImplementation(async (path: string) => {
    if (path.endsWith("/topics")) return { has_data: false, groups: [] };
    if (path.endsWith("/topic-coverage")) return { crawl_id: 7, sampled_pages: 3000, pages_truncated: true, topics_truncated: false,
      items: [{ topic_id: 1, offer: "Küche", attribute: "Stauraum", source: "manual", heading_match_count: 5,
        heading_matches_truncated: true, heading_matches: [{ url: "https://example.test/a", title: "Küche", h1: "Stauraum" }] }] };
    if (path.endsWith("/question-tree")) return { topics: [{ topic: "Küche", questions: [{ id: 2, question: "Wie planen?", source: "manual" }] }] };
    return {};
  });
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(<QueryClientProvider client={client}><MemoryRouter initialEntries={["/?tab=topics"]}><ContentIntelligence /></MemoryRouter></QueryClientProvider>);
  expect(await screen.findByText(/mindestens 5 Worttreffer/)).toBeInTheDocument();
  expect(screen.getByText(/Erste 3.000 Seiten nach URL/)).toBeInTheDocument();
  expect(await screen.findByText(/Wie planen\?/)).toBeInTheDocument();
  expect(screen.getByText(/Fehlende Treffer beweisen keine Inhaltslücke/)).toBeInTheDocument();
  client.clear();
});
