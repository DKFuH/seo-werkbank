"""Shared internal PageRank calculation; not a search-engine metric."""
from __future__ import annotations


def pagerank(n: int, out_edges: list[set[int]], damping: float = 0.85, iterations: int = 40) -> list[float]:
    """Power-iteration PageRank; result is scaled so the average node scores 1.0."""
    if n == 0:
        return []
    rank = [1.0 / n] * n
    for _ in range(iterations):
        new = [(1.0 - damping) / n] * n
        dangling = 0.0
        for i, targets in enumerate(out_edges):
            if targets:
                share = damping * rank[i] / len(targets)
                for t in targets:
                    new[t] += share
            else:
                dangling += rank[i]
        if dangling:
            extra = damping * dangling / n
            new = [v + extra for v in new]
        delta = sum(abs(a - b) for a, b in zip(new, rank, strict=True))
        rank = new
        if delta < 1e-9:
            break
    return [r * n for r in rank]
