export type CompetitorOrder = "added" | "name" | "score" | "overlap" | "gaps" | "crawled";

export const COMPETITOR_ORDERS: { id: CompetitorOrder; label: string }[] = [
  { id: "added", label: "Reihenfolge der Anlage" },
  { id: "name", label: "Name A–Z" },
  { id: "score", label: "Technischer Score (hoch zuerst)" },
  { id: "overlap", label: "Themenüberschneidung (hoch zuerst)" },
  { id: "gaps", label: "Lückenbegriffe (viele zuerst)" },
  { id: "crawled", label: "Zuletzt gecrawlt" },
];

export function competitorMetric(c: any, order: CompetitorOrder): number | null {
  const p = c?.profile;
  if (!p) return null;
  switch (order) {
    case "score": return typeof p.score === "number" ? p.score : null;
    case "overlap": return typeof p.keyword_overlap?.overlap_share === "number" ? p.keyword_overlap.overlap_share : null;
    case "gaps": return Array.isArray(p.keyword_overlap?.gaps) ? p.keyword_overlap.gaps.length : null;
    case "crawled": { const t = p.crawled_at ? Date.parse(p.crawled_at) : NaN; return Number.isNaN(t) ? null : t; }
    default: return null;
  }
}

/** Returns a new array; for metric orders, competitors without a value go last (in their original order). */
export function sortCompetitors<T>(list: T[], order: CompetitorOrder): T[] {
  const out = [...list];
  if (order === "added") return out;
  if (order === "name") return out.sort((a: any, b: any) => String(a.name ?? "").localeCompare(String(b.name ?? ""), "de"));
  return out
    .map((c, i) => ({ c, i, v: competitorMetric(c, order) }))
    .sort((a, b) => (a.v === null ? (b.v === null ? a.i - b.i : 1) : b.v === null ? -1 : b.v - a.v || a.i - b.i))
    .map((x) => x.c);
}
