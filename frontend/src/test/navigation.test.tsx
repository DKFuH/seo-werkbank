import { fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";
import { NAV, PageSearch, searchNav, sectionFor } from "../components/Layout";

describe("Navigation", () => {
  it("assigns every page to exactly one short area", () => {
    const paths = NAV.flatMap((group) => group.items.map((item) => item.to));
    expect(new Set(paths).size).toBe(paths.length);
    expect(Math.max(...NAV.map((group) => group.items.length))).toBeLessThanOrEqual(10);
    expect(sectionFor("/audit/issues/x")).toBe("Technik");
  });

  it("finds pages by everyday words", () => {
    expect(searchNav(NAV, "ladezeit").map((item) => item.to)).toEqual(["/pagespeed"]);
    expect(searchNav(NAV, "404").map((item) => item.to)).toEqual(["/logs"]);
    expect(searchNav(NAV, "cro").map((item) => item.to)).toEqual(["/conversion-trust"]);
  });

  it("opens the first hit with Enter", () => {
    const onClose = vi.fn();
    render(<MemoryRouter><Routes>
      <Route path="/" element={<PageSearch groups={NAV} onClose={onClose} />} />
      <Route path="/pagespeed" element={<p>Zielseite</p>} />
    </Routes></MemoryRouter>);
    const input = screen.getByRole("textbox", { name: "Seite suchen" });
    fireEvent.change(input, { target: { value: "ladezeit" } });
    fireEvent.submit(input.closest("form")!);
    expect(onClose).toHaveBeenCalled();
    expect(screen.getByText("Zielseite")).toBeTruthy();
  });
});
