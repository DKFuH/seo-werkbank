import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { expect, it, vi } from "vitest";
import { api } from "../lib/api";
import InternalLinks from "../pages/InternalLinks";

vi.mock("../lib/context", () => ({ useSite: () => ({ site: { id: 1, url: "https://example.test/" }, crawlId: 7 }) }));
vi.mock("../lib/api", () => ({ api: { get: vi.fn() } }));

it("zeigt Themenkandidaten mit beobachteten und fehlenden Crawl-Links", async () => {
  vi.mocked(api.get).mockImplementation(async (path: string) => path.endsWith("link-topic-groups") ? {
    method: "Kein Nachweis einer Linklücke.", analyzed_pages: 1000, eligible_rows: 1200, truncated: true, total_groups: 1,
    groups: [{ term: "kitchen storage", observed_pages: 3, candidate_url: "https://example.test/b", examples: [
      { url: "https://example.test/a", link_to_candidate: true }, { url: "https://example.test/b", link_to_candidate: null },
      { url: "https://example.test/c", link_to_candidate: false },
    ] }],
  } : {});
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(<QueryClientProvider client={client}><MemoryRouter><InternalLinks /></MemoryRouter></QueryClientProvider>);
  fireEvent.click(await screen.findByRole("tab", { name: "Themenkandidaten" }));
  expect(await screen.findByText(/1\.000 von 1\.200 Seiten \(begrenzt\)/)).toBeInTheDocument();
  expect(screen.getByText(/kitchen storage/)).toBeInTheDocument();
  expect(screen.getByText(/Kein Link erfasst/)).toBeInTheDocument();
  expect(screen.getByText(/· Link erfasst/)).toBeInTheDocument();
  client.clear();
});
