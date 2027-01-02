import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { expect, it, vi } from "vitest";
import { api } from "../lib/api";
import Content from "../pages/Content";

vi.mock("../lib/context", () => ({ useSite: () => ({ site: null }) }));
vi.mock("../lib/api", () => ({ api: { post: vi.fn() } }));

it("analysiert ausgewähltes Deutsch ohne englische Klassenstufe", async () => {
  vi.mocked(api.post).mockResolvedValue({ score: 60, score_model: "content-v2-de", format: "text", checks: [],
    intent: { intent: "informational", confidence: 0.5 }, notes: [], readability: { language: "de", label: "Schätzung",
      flesch_reading_ease: 64, flesch_kincaid_grade: null, sentences: 2, avg_sentence_length: 4, long_sentence_share: 0 } });
  const client = new QueryClient({ defaultOptions: { mutations: { retry: false } } });
  render(<QueryClientProvider client={client}><MemoryRouter><Content /></MemoryRouter></QueryClientProvider>);
  expect(screen.getByLabelText(/Sprache des Textes/)).toHaveValue("unknown");
  fireEvent.change(screen.getByLabelText(/Ziel-Keyword/), { target: { value: "Küche" } });
  fireEvent.change(screen.getByLabelText(/Inhalt \(Markdown/), { target: { value: "Eine Küche. Noch ein Satz." } });
  fireEvent.change(screen.getByLabelText(/Sprache des Textes/), { target: { value: "de" } });
  fireEvent.click(screen.getByRole("button", { name: /Inhalt analysieren/ }));
  await waitFor(() => expect(api.post).toHaveBeenCalledWith("/content/analyze", expect.objectContaining({ language: "de" })));
  expect(await screen.findByText(/Deutsche Amstad-Formel/)).toBeInTheDocument();
  expect(screen.getByText("Nicht berechnet")).toBeInTheDocument();
  client.clear();
});
