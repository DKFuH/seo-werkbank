"""Bounded evidence about the distribution of existing audit findings."""
from __future__ import annotations

from collections import Counter
from urllib.parse import urlsplit

AUDIT_URL_SAMPLE_LIMIT = 500


def audit_directory_evidence(urls: list[str], total_urls: int) -> list[dict]:
    """Describe a deterministic URL sample, never infer a shared template cause.

    The caller provides distinct page-level URLs in a stable order. Counts refer
    to this sample; site-wide findings have no associated URL in this analysis.
    Only first path segments are shown, excluding query strings and credentials.
    """
    sampled = sorted(set(urls))[:AUDIT_URL_SAMPLE_LIMIT]
    counts: Counter[str] = Counter()
    for url in sampled:
        try:
            path = urlsplit(url).path
        except ValueError:
            continue
        parts = [part for part in path.split("/") if part]
        # Do not decode a slash or query marker into a misleading path segment.
        first = parts[0][:100] if parts else ""
        directory = "/" + first + "/" if len(parts) > 1 else "/"
        counts[directory] += 1
    if not counts:
        return []
    top = sorted(counts.items(), key=lambda item: (-item[1], item[0]))[:5]
    return [
        {"label": "Verzeichnis-Auswertung", "value": f"{len(sampled)} von {total_urls} betroffenen URLs"},
        {"label": "Häufige Pfade (Stichprobe)",
         "value": "; ".join(f"{path} ({count})" for path, count in top)},
    ]

