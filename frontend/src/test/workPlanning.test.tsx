import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { api } from "../lib/api";
import SeoWork from "../pages/SeoWork";

vi.mock("../lib/context", () => ({ useSite: () => ({ site: { id: 1 } }) }));
vi.mock("../lib/api", () => ({ api: { get: vi.fn(), post: vi.fn(), patch: vi.fn(), del: vi.fn() } }));

describe("Maßnahmenplanung", () => {
  it("speichert manuelle Aufwandsschätzung und Abhängigkeiten", async () => {
    vi.mocked(api.get).mockImplementation(async (path: string) => path.endsWith("/snapshots") ? [] : {
      items: [{ id: 5, title: "Audit prüfen", kind: "technical", status: "planned", priority: 2,
        target_url: null, source_url: null, evidence_url: null, notes: "", updated_at: "2027-01-01",
        due_date: null, priority_reason: "", origin: "audit", estimated_minutes: null, dependency_notes: null }],
      states: { technical: ["planned", "completed"] }, note: "" });
    vi.mocked(api.patch).mockResolvedValue({});
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(<QueryClientProvider client={client}><SeoWork /></QueryClientProvider>);
    await userEvent.click(await screen.findByText("Aufwand und Abhängigkeiten"));
    await userEvent.type(screen.getByLabelText("Geschätzter Aufwand in Minuten für Audit prüfen"), "90");
    await userEvent.type(screen.getByLabelText("Abhängigkeiten für Audit prüfen"), "Freigabe abwarten");
    await userEvent.click(screen.getByRole("button", { name: "Planung speichern" }));
    expect(api.patch).toHaveBeenCalledWith("/sites/1/seo-work/5", { estimated_minutes: 90, dependency_notes: "Freigabe abwarten" });
    client.clear();
  });
});
