import { describe, expect, it } from "vitest";
import { NAV, sectionFor } from "../components/Layout";

describe("Prioritäten-Center navigation", () => {
  it("is part of the Maßnahmen area", () => {
    const actions = NAV.find((group) => group.section === "Maßnahmen");
    expect(actions?.items.some((item) => item.to === "/priorities" && item.label === "Prioritäten-Center")).toBe(true);
    expect(sectionFor("/priorities")).toBe("Maßnahmen");
  });
});
