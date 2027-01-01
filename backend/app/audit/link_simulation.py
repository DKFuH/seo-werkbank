"""Read-only single-link simulation on one completed crawl graph."""
from __future__ import annotations

from .link_rank import pagerank

MAX_SIMULATION_PAGES = 2_000
MAX_SIMULATION_LINKS = 30_000


def simulate_link(pages: list[dict], links: list[tuple], source_url: str, target_url: str) -> dict:
    """Compare the same observed graph before and after a hypothetical follow edge.

    Matches the existing crawl PageRank graph semantics: observed nodes, unique
    followed internal edges, and observed redirect targets. No data are mutated.
    """
    if len(pages) > MAX_SIMULATION_PAGES or len(links) > MAX_SIMULATION_LINKS:
        raise ValueError("Crawl überschreitet das Limit der Linksimulation.")
    by_url = {p["url"]: i for i, p in enumerate(pages)}
    by_id = {p["id"]: i for i, p in enumerate(pages)}
    source, target = by_url.get(source_url), by_url.get(target_url)
    if source is None or target is None or source == target:
        raise ValueError("Zwei unterschiedliche gecrawlte Seiten auswählen.")
    for i in (source, target):
        p = pages[i]
        if not p["indexable"] or not p["is_html"] or p["status_code"] != 200 or p["redirect_to"]:
            raise ValueError("Beide Seiten müssen indexierbare HTML-Seiten mit Status 200 sein.")
    edges: list[set[int]] = [set() for _ in pages]
    for sid, url, nofollow in links:
        i, j = by_id.get(sid), by_url.get(url)
        if i is None or j is None or i == j:
            continue
        if i == source and j == target:
            raise ValueError("Eine interne Verlinkung zwischen diesen Seiten existiert bereits.")
        if not nofollow:
            edges[i].add(j)
    for i, p in enumerate(pages):
        if p["redirect_to"] in by_url:
            edges[i] = {by_url[p["redirect_to"]]}
    before = pagerank(len(pages), edges)
    edges[source].add(target)
    after = pagerank(len(pages), edges)

    def row(i: int) -> dict:
        return {"url": pages[i]["url"], "before": round(before[i], 6),
                "after": round(after[i], 6), "delta": round(after[i] - before[i], 6)}

    changes = sorted((i for i in range(len(pages)) if i not in (source, target)),
                     key=lambda i: (-abs(after[i] - before[i]), pages[i]["url"]))
    return {"source": row(source), "target": row(target),
            "other_changes": [row(i) for i in changes[:5] if abs(after[i] - before[i]) >= 0.000001],
            "nodes": len(pages), "stored_internal_link_rows": len(links),
            "method": "Simulation eines zusätzlichen Follow-Links im gespeicherten Crawlgraphen. "
                      "Keine Ranking- oder Traffic-Prognose; nicht gecrawlte Seiten und Links bleiben unbekannt."}
