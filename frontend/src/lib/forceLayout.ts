/** Small dependency-free force-directed layout and a PageRank "temperature" colour scale. */

export interface SimNode { id: number; x: number; y: number; vx: number; vy: number; r: number; fixed: boolean }
export interface SimEdge { source: number; target: number }

export interface Simulation {
  nodes: SimNode[];
  byId: Map<number, SimNode>;
  /** Advance one step; alpha (0..1) scales all forces and decays towards 0. */
  tick(alpha: number): void;
}

export interface SimOptions { radius?: (id: number) => number; extent?: number; linkDistance?: number; charge?: number }

/**
 * Deterministic start: nodes are placed on a golden-angle spiral in the order given
 * (callers pass them sorted by PageRank so strong pages start near the centre).
 */
export function createSimulation(ids: number[], edges: SimEdge[], opts: SimOptions = {}): Simulation {
  const extent = opts.extent ?? 380;
  const linkDistance = opts.linkDistance ?? 46;
  const charge = opts.charge ?? 900;
  const golden = Math.PI * (3 - Math.sqrt(5));
  const step = extent / Math.sqrt(Math.max(ids.length, 1));
  const nodes: SimNode[] = ids.map((id, i) => {
    const d = step * Math.sqrt(i + 0.5) * 0.7;
    return { id, x: d * Math.cos(i * golden), y: d * Math.sin(i * golden), vx: 0, vy: 0, r: opts.radius?.(id) ?? 5, fixed: false };
  });
  const byId = new Map(nodes.map((n) => [n.id, n]));
  const links = edges
    .map((e) => [byId.get(e.source), byId.get(e.target)] as const)
    .filter((l): l is readonly [SimNode, SimNode] => !!l[0] && !!l[1] && l[0] !== l[1]);
  const degree = new Map<number, number>();
  for (const [a, b] of links) {
    degree.set(a.id, (degree.get(a.id) ?? 0) + 1);
    degree.set(b.id, (degree.get(b.id) ?? 0) + 1);
  }

  function tick(alpha: number) {
    const n = nodes.length;
    // repulsion + collision (O(n²); fine for the ≤400 nodes the API returns)
    for (let i = 0; i < n; i++) {
      const a = nodes[i];
      for (let j = i + 1; j < n; j++) {
        const b = nodes[j];
        let dx = b.x - a.x, dy = b.y - a.y;
        let d2 = dx * dx + dy * dy;
        if (d2 < 1e-6) { dx = (i - j) * 0.01 + 0.01; dy = 0.01; d2 = dx * dx + dy * dy; }
        const d = Math.sqrt(d2);
        let f = (charge * alpha) / Math.max(d2, 25);
        const minD = a.r + b.r + 2;
        if (d < minD) f += ((minD - d) / d) * 0.5;
        const fx = (dx / d) * f, fy = (dy / d) * f;
        a.vx -= fx; a.vy -= fy;
        b.vx += fx; b.vy += fy;
      }
    }
    // springs along links (weaker for hubs so they do not collapse everything)
    for (const [a, b] of links) {
      const dx = b.x - a.x, dy = b.y - a.y;
      const d = Math.sqrt(dx * dx + dy * dy) || 0.01;
      const k = (0.08 * alpha) / Math.sqrt(Math.min(degree.get(a.id)!, degree.get(b.id)!));
      const f = (d - linkDistance) * k;
      const fx = (dx / d) * f, fy = (dy / d) * f;
      a.vx += fx; a.vy += fy;
      b.vx -= fx; b.vy -= fy;
    }
    for (const node of nodes) {
      // gentle pull to the centre keeps disconnected parts on screen
      node.vx -= node.x * 0.012 * alpha;
      node.vy -= node.y * 0.012 * alpha;
      if (node.fixed) { node.vx = 0; node.vy = 0; continue; }
      node.vx *= 0.6; node.vy *= 0.6;
      node.x += node.vx; node.y += node.vy;
      const lim = extent * 1.6;
      node.x = Math.max(-lim, Math.min(lim, node.x));
      node.y = Math.max(-lim, Math.min(lim, node.y));
    }
  }

  return { nodes, byId, tick };
}

/** Run the simulation synchronously (used by tests). */
export function settle(sim: Simulation, ticks = 300) {
  for (let t = 0; t < ticks; t++) sim.tick(Math.max(0.02, 1 - t / ticks));
}

/* ------------------------------------------------------------------ colour */
export const TEMPERATURE_STOPS = ["#2563eb", "#06b6d4", "#22c55e", "#eab308", "#dc2626"] as const;

function hexToRgb(hex: string): [number, number, number] {
  const v = parseInt(hex.slice(1), 16);
  return [(v >> 16) & 255, (v >> 8) & 255, v & 255];
}

/** Colour for t in [0,1] along the blue → red stops. */
export function temperatureAt(t: number): string {
  const c = Math.max(0, Math.min(1, Number.isFinite(t) ? t : 0)) * (TEMPERATURE_STOPS.length - 1);
  const i = Math.min(Math.floor(c), TEMPERATURE_STOPS.length - 2);
  const f = c - i;
  const a = hexToRgb(TEMPERATURE_STOPS[i]), b = hexToRgb(TEMPERATURE_STOPS[i + 1]);
  const mix = a.map((v, k) => Math.round(v + (b[k] - v) * f));
  return `rgb(${mix[0]}, ${mix[1]}, ${mix[2]})`;
}

/** Position of a PageRank value on a log scale between min and max (PageRank is heavily skewed). */
export function prPosition(pr: number | null | undefined, min: number, max: number): number {
  const lo = Math.log(Math.max(min, 1e-6));
  const hi = Math.log(Math.max(max, 1e-6));
  if (pr === null || pr === undefined || !(pr > 0)) return 0;
  if (hi - lo < 1e-9) return 0.5;
  return Math.max(0, Math.min(1, (Math.log(pr) - lo) / (hi - lo)));
}

export function prTemperature(pr: number | null | undefined, min: number, max: number): string {
  return temperatureAt(prPosition(pr, min, max));
}
