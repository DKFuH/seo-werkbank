import { describe, expect, it } from "vitest";
import { NAV, sectionFor } from "../components/Layout";

describe("URL portfolio navigation", () => {
  it("is a Content workflow and owns its route", () => {
    const content = NAV.find((group) => group.section === "Content");
    expect(content?.items.some((item) => item.to === "/url-portfolio" && item.label === "URL-Portfolio")).toBe(true);
    expect(sectionFor("/url-portfolio")).toBe("Content");
  });
});
