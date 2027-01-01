"""Lexical topic-group candidates from actual crawl headings; no demand estimates."""
from __future__ import annotations

from collections import defaultdict

from ..text import is_question, term_counts

MAX_TOPIC_PAGES = 1000
MAX_TOPIC_EXAMPLES = 10


def topic_groups(pages: list[dict], limit: int = 30) -> dict:
    """Find repeated word pairs in individual titles/H1, excluding broad site terms."""
    ordered = sorted(pages, key=lambda p: p["url"])
    # The input is already bounded by the query. Duplicate URLs do not add support.
    distinct = {p["url"]: p for p in ordered}
    eligible = list(distinct.values())[:MAX_TOPIC_PAGES]
    observations = 0
    topics: dict[str, list[dict]] = defaultdict(list)
    questions: dict[str, dict] = {}
    for page in eligible:
        fields: dict[str, list[str]] = defaultdict(list)
        for name in ("title", "h1"):
            value = (page.get(name) or "")[:500]
            question = " ".join(value.split())
            if 8 <= len(question) <= 200 and is_question(question):
                entry = questions.setdefault(question.casefold(), {"text": question, "examples": []})
                if len(entry["examples"]) < MAX_TOPIC_EXAMPLES:
                    entry["examples"].append({"url": page["url"], "field": name})
            for term in term_counts(value, max_n=2):
                if " " in term and 7 <= len(term) <= 70:
                    fields[term].append(name)
        if fields:
            observations += 1
        for term, matches in fields.items():
            topics[term].append({"url": page["url"], "title": (page.get("title") or "")[:500],
                                 "h1": (page.get("h1") or "")[:500], "matched_fields": matches,
                                 "inlinks": page.get("inlinks"), "pagerank": page.get("pagerank")})
    groups = []
    skipped_broad = 0
    for term, members in topics.items():
        if len(members) < 2:
            continue
        if observations >= 5 and len(members) / observations >= 0.6:
            skipped_broad += 1
            continue
        members.sort(key=lambda member: (-(member["pagerank"] or 0), -(member["inlinks"] or 0), member["url"]))
        groups.append({"term": term, "observed_pages": len(members), "examples": members[:MAX_TOPIC_EXAMPLES],
                       "candidate_url": members[0]["url"]})
    groups.sort(key=lambda group: (-group["observed_pages"], group["term"]))
    return {"analyzed_pages": len(eligible), "pages_with_word_pairs": observations, "total_groups": len(groups),
            "excluded_broad_terms": skipped_broad, "groups": groups[:max(1, min(limit, 100))],
            "total_questions": len(questions), "questions": list(questions.values())[:20]}
