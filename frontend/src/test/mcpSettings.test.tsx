import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, it, vi } from "vitest";

import { api } from "../lib/api";
import McpSettings from "../pages/McpSettings";

vi.mock("../lib/context", () => ({ useAuth: () => ({ user: { id: 1 } }) }));
vi.mock("../lib/api", () => ({ api: { get: vi.fn(), post: vi.fn(), del: vi.fn() } }));

it("creates a project token and displays its value only in the creation dialog", async () => {
  const secret = "seo_mcp_test_fixture"; // synthetic token for the UI test
  const metadata = { id: 1, name: "Desktop", site_id: 3, expires_at: "2099-12-01T12:00:00Z", status: "active" };
  let created = false;
  vi.mocked(api.get).mockImplementation(async (path) => {
    if (path === "/sites") return [{ id: 3, name: "Werkbank" }];
    return path === "/mcp/tokens" && created ? [metadata] : [];
  });
  vi.mocked(api.post).mockImplementation(async () => { created = true; return { ...metadata, token: secret }; });
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  const user = userEvent.setup();
  render(<QueryClientProvider client={client}><McpSettings /></QueryClientProvider>);
  await screen.findByRole("option", { name: "Werkbank" });
  await user.type(screen.getByLabelText("Name"), "Desktop");
  await user.selectOptions(screen.getByLabelText("Projekt"), "3");
  await user.selectOptions(screen.getByLabelText("Gültigkeit"), "7");
  await user.click(screen.getByRole("button", { name: "Token erstellen" }));
  const dialog = await screen.findByRole("dialog");
  expect(api.post).toHaveBeenCalledWith("/mcp/tokens", { name: "Desktop", site_id: 3, expires_in_days: 7 });
  expect(within(dialog).getByLabelText("MCP-Token")).toHaveValue(secret);
  await user.click(within(dialog).getByRole("button", { name: "Fertig" }));
  expect(screen.queryByDisplayValue(secret)).not.toBeInTheDocument();
  expect(await screen.findByRole("button", { name: "Widerrufen" })).toBeVisible();
});

it("shows the requested CRO pages and source before approval", async () => {
  vi.mocked(api.get).mockImplementation(async (path) => {
    if (path === "/mcp/action-requests") return [{ id: 33, action: "cro_check", site_name: "Werkbank", site_url: "https://example.org/",
      token_name: "Desktop", expires_at: "2099-12-01T12:00:00Z", cro_source: "gsc", cro_urls: ["https://example.org/landing"] }];
    return [];
  });
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(<QueryClientProvider client={client}><McpSettings /></QueryClientProvider>);
  expect(await screen.findByText(/CRO-Seitencheck starten/)).toBeInTheDocument();
  expect(screen.getByText("https://example.org/landing")).toBeInTheDocument();
  expect(screen.getByText(/Besuchsdatenquelle: gsc/)).toBeInTheDocument();
});
