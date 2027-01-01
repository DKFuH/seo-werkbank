import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import LandingpageSignals from "../components/LandingpageSignals";
import { api } from "../lib/api";

vi.mock("../lib/api", () => ({ api: { get: vi.fn() }, errorMessage: (e: Error) => e.message }));

describe("Landingpage-Signale", () => {
  it("shows crawl signals and manually recorded CRO observations for the selected site", async () => {
    vi.mocked(api.get).mockResolvedValue({ items: [{ url: "https://example.org/", title: "Startseite",
      h1_present: true, meta_description_present: false, text_contains_possible_cta: true,
      manual_reviews: [{ criterion: "Formular", result: "Manuell geprüft" }] }], method: "Crawler-Daten" });
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(<QueryClientProvider client={client}><LandingpageSignals siteId={3} /></QueryClientProvider>);
    expect(await screen.findByText("Startseite")).toBeInTheDocument();
    expect(screen.getByText("Formular: Manuell geprüft")).toBeInTheDocument();
    expect(api.get).toHaveBeenCalledWith("/sites/3/research/cro-audit");
    expect(screen.getByText(/keine visuelle UX-Prüfung/)).toBeInTheDocument();
  });
});
