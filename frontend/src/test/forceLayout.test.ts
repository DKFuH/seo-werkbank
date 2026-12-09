import { describe, expect, it } from "vitest";
import { createSimulation, prPosition, prTemperature, settle, TEMPERATURE_STOPS, temperatureAt } from "../lib/forceLayout";
import { sortCompetitors } from "../lib/competitorSort";

const rgb = (hex: string) => {
  const v = parseInt(hex.slice(1), 16);
  return `rgb(${(v >> 16) & 255}, ${(v >> 8) & 255}, ${v & 255})`;
};

describe("PageRank temperature", () => {
  it("maps min to blue and max to red", () => {
    expect(prTemperature(0.2, 0.2, 9)).toBe(rgb(TEMPERATURE_STOPS[0]));
    expect(prTemperature(9, 0.2, 9)).toBe(rgb(TEMPERATURE_STOPS[TEMPERATURE_STOPS.length - 1]));
  });
  it("is monotonic on a log scale and safe for missing values", () => {
    const xs = [0.2, 0.5, 1, 3, 9].map((p) => prPosition(p, 0.2, 9));
    xs.slice(1).forEach((x, i) => expect(x).toBeGreaterThan(xs[i]));
    expect(prPosition(null, 0.2, 9)).toBe(0);
    expect(prPosition(0, 0.2, 9)).toBe(0);
    expect(prPosition(1, 1, 1)).toBe(0.5);
    expect(temperatureAt(Number.NaN)).toBe(rgb(TEMPERATURE_STOPS[0]));
  });
});

describe("force layout", () => {
  // two dense clusters joined by one bridge
  const ids = Array.from({ length: 20 }, (_, i) => i + 1);
  const edges: { source: number; target: number }[] = [];
  for (let a = 1; a <= 10; a++) for (let b = a + 1; b <= 10; b++) edges.push({ source: a, target: b });
  for (let a = 11; a <= 20; a++) for (let b = a + 1; b <= 20; b++) edges.push({ source: a, target: b });
  edges.push({ source: 1, target: 11 });
  const dist = (sim: ReturnType<typeof createSimulation>, a: number, b: number) => {
    const p = sim.byId.get(a)!, q = sim.byId.get(b)!;
    return Math.hypot(p.x - q.x, p.y - q.y);
  };

  it("settles without NaN and keeps clusters together", () => {
    const sim = createSimulation(ids, edges);
    settle(sim);
    sim.nodes.forEach((n) => { expect(Number.isFinite(n.x)).toBe(true); expect(Number.isFinite(n.y)).toBe(true); });
    let within = 0, across = 0, w = 0, c = 0;
    for (const a of ids) for (const b of ids) {
      if (a >= b) continue;
      if ((a <= 10) === (b <= 10)) { within += dist(sim, a, b); w++; } else { across += dist(sim, a, b); c++; }
    }
    expect(within / w).toBeLessThan(across / c);
  });

  it("does not move pinned nodes", () => {
    const sim = createSimulation(ids, edges);
    const pin = sim.byId.get(5)!;
    pin.x = 123; pin.y = -45; pin.fixed = true;
    settle(sim, 100);
    expect(pin.x).toBe(123);
    expect(pin.y).toBe(-45);
  });
});

describe("competitor sorting", () => {
  const list = [
    { id: 1, name: "Beta", profile: { score: 70, keyword_overlap: { overlap_share: 0.1, gaps: [1, 2, 3] }, crawled_at: "2026-01-01T00:00:00Z" } },
    { id: 2, name: "alpha", profile: null },
    { id: 3, name: "Gamma", profile: { score: 90, keyword_overlap: { overlap_share: 0.4, gaps: [1] }, crawled_at: "2026-03-01T00:00:00Z" } },
  ];
  const ids = (xs: typeof list) => xs.map((c) => c.id);
  it("sorts by metrics with uncrawled last", () => {
    expect(ids(sortCompetitors(list, "score"))).toEqual([3, 1, 2]);
    expect(ids(sortCompetitors(list, "overlap"))).toEqual([3, 1, 2]);
    expect(ids(sortCompetitors(list, "gaps"))).toEqual([1, 3, 2]);
    expect(ids(sortCompetitors(list, "crawled"))).toEqual([3, 1, 2]);
  });
  it("keeps insertion order and sorts names", () => {
    expect(ids(sortCompetitors(list, "added"))).toEqual([1, 2, 3]);
    expect(ids(sortCompetitors(list, "name"))).toEqual([2, 1, 3]);
    expect(ids(list)).toEqual([1, 2, 3]);
  });
});
