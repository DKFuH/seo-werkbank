import { describe, expect, it } from "vitest";
import { NAV, sectionFor } from "../components/Layout";

describe("Prioritäten-Center navigation", () => {
  it("is a dedicated overview workflow", () => {
    const overview = NAV.find((group) => group.section === "Übersicht");
    expect(overview?.items.some((item) => item.to === "/priorities" && item.label === "Prioritäten-Center")).toBe(true);
    expect(sectionFor("/priorities")).toBe("Übersicht");
  });
});
