import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";

import { CitedText } from "../pages/ProjectAssistant";

vi.mock("../lib/context", () => ({ useAuth: () => ({ user: { id: 1 } }), useSite: () => ({}), useJobQuery: () => ({}) }));
vi.mock("../lib/api", () => ({ api: { get: vi.fn(), post: vi.fn() } }));

describe("CitedText", () => {
  it("links known source ids and marks unknown ones", () => {
    render(<MemoryRouter><CitedText text="Score laut [S1], Besucher laut [S9]." sources={[
      { id: "S1", label: "Website-Audit", href: "/audit", period: "2026-12-01" },
    ]} /></MemoryRouter>);
    const link = screen.getByRole("link", { name: "S1" });
    expect(link).toHaveAttribute("href", "/audit");
    expect(link).toHaveAttribute("title", "Website-Audit · 2026-12-01");
    expect(screen.getByText("S9?")).toHaveAttribute("title", "Diese Quelle wurde nicht bereitgestellt");
  });
});
