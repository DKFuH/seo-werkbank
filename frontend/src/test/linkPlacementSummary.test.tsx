import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { expect, it, vi } from "vitest";
import { api } from "../lib/api";
import InternalLinks from "../pages/InternalLinks";

vi.mock("../lib/context", () => ({ useSite: () => ({ site: { id: 1, url: "https://example.test/" }, crawlId: 7 }) }));
vi.mock("../lib/api", () => ({ api: { get: vi.fn() } }));

it("zeigt Linkbereiche und eine begrenzte Stichprobe für schwache Seiten", async () => {
  vi.mocked(api.get).mockResolvedValue({ placement_sample: { link_rows: 10000, truncated: true }, weak_pages: [{
    id: 1, url: "https://example.test/target", status_code: 200, indexable: true, inlinks: 2,
    inlink_placements: { body: 1, references: 0, nav: 1, header: 0, footer: 0, aside: 0, comment: 0, unknown: 0, not_recorded: 1 },
  }] });
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(<QueryClientProvider client={client}><MemoryRouter><InternalLinks /></MemoryRouter></QueryClientProvider>);
  fireEvent.click(await screen.findByRole("tab", { name: /Schwache Seiten/ }));
  expect(screen.getByText(/Linkeinträge \(begrenzt\)/)).toBeInTheDocument();
  expect(screen.getByText(/Inhalt 1.*Navigation 1.*nicht erfasst 1/)).toBeInTheDocument();
  client.clear();
});
