"""Site-wide analysis run after a crawl: link graph, redirects, duplicates, canonicals, hreflang,
sitemap consistency, image checks, scoring and summary statistics."""
from __future__ import annotations

import re
from collections import Counter, defaultdict, deque
from itertools import islice
from types import SimpleNamespace
from urllib.parse import urlsplit

from sqlalchemy import delete, insert, select, text, update

from ..crawler.parser import hamming
from ..crawler.sitemaps import SitemapReport
from ..db import session_scope
from ..models import Crawl, Issue, Link, Page
from .hreflang import language_of, locale_from_path
from .rules import PAGE_PENALTY, PROFILE_RULE_IDS, RULES, SITE_PENALTY
from .schema_validator import all_types

DEEP = 4
LARGE_IMAGE = 300_000
NEAR_DUP_BITS = 3
_UNVERIFIABLE = {401, 403, 405, 406, 429, 999}
SITE_RULE_IDS = {r.id for r in RULES.values() if r.scope == "site"}
POST_RULES = {  # rules produced by this module; cleared before re-analysis
    "redirect_loop", "redirect_chain", "redirect_broken", "link_to_redirect", "broken_internal_link",
    "broken_external_link", "broken_image", "img_large", "orphan_page", "deep_page", "single_inlink",
    "title_duplicate", "description_duplicate", "h1_duplicate", "duplicate_content", "near_duplicate_content", "template_content",
    "canonical_broken", "canonical_chain", "hreflang_no_return", "hreflang_broken", "intl_duplicate",
    "sitemap_non_indexable", "not_in_sitemap", "duplicate_paragraph", "ambiguous_internal_anchor", "hreflang_inconsistent_set",
    "broken_js_resource", "broken_css_resource", "redirected_js_resource", "redirected_css_resource",
    "internal_https_to_http", "redirect_https_to_http", "canonical_to_redirect", "sitemap_multiple",
    "only_nofollow_inlinks", "one_dofollow_inlink",
} | SITE_RULE_IDS


def _calculate_profile_scores(pages, page_rules, site_rules) -> dict[str, dict[str, int | float | None]]:
    scored_pages = [
        page for page in pages
        if (page.is_html or page.status_code is None or (page.status_code or 0) >= 400)
        and not page.blocked_by_robots
    ]
    result = {}
    for profile, rule_ids in PROFILE_RULE_IDS.items():
        page_scores = [
            max(0.0, 100.0 - sum(PAGE_PENALTY[severity] for rule_id, severity in page_rules.get(page.id, ())
                                 if rule_id in rule_ids))
            for page in scored_pages
        ]
        site_penalty = sum(SITE_PENALTY[severity] for rule_id, severity in site_rules if rule_id in rule_ids)
        score = round(max(0.0, sum(page_scores) / len(page_scores) - site_penalty), 1) if page_scores else None
        result[profile] = {"score": score, "rule_count": len(rule_ids)}
    return result


def calculate_profile_scores(pages, issue_rows) -> dict[str, dict[str, int | float | None]]:
    page_rules: dict[int, set[tuple[str, str]]] = defaultdict(set)
    site_rules: list[tuple[str, str]] = []
    for page_id, rule_id, severity in issue_rows:
        if page_id is None:
            site_rules.append((rule_id, severity))
        else:
            page_rules[page_id].add((rule_id, severity))
    return _calculate_profile_scores(pages, page_rules, site_rules)


def is_broken_external(status: int | None, error: str | None) -> bool:
    if status is None:
        return bool(error) and error != "timeout" and not error.startswith("blocked")
    return status >= 400 and status not in _UNVERIFIABLE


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


TEMPLATE_SHARE = 0.5  # share of shared 5-word sequences from which two pages count as built from one template
_WORDS = re.compile(r"[^\W_]+", re.UNICODE)


def template_pairs(items: list[tuple[int, str]], threshold: float = TEMPLATE_SHARE, n: int = 5) -> dict[int, dict[int, float]]:
    """Pages whose texts share most of their word sequences (Jaccard of 5-word shingles >= threshold).

    Catches pages generated from one template with a few words swapped (city names, product names), which the
    SimHash near-duplicate check misses once enough words differ. Sequences that occur on very many pages
    (site-wide calls to action, contact boxes) are ignored so they do not link every page with every other one.
    """
    shingles: dict[int, set[int]] = {}
    for pid, body in items:
        words = _WORDS.findall((body or "").lower())
        if len(words) >= n:
            shingles[pid] = {hash(" ".join(words[i : i + n])) for i in range(len(words) - n + 1)}
    index: dict[int, list[int]] = defaultdict(list)
    for pid, sh in shingles.items():
        for h in sh:
            index[h].append(pid)
    cap = max(25, len(shingles) // 10)
    shared: dict[tuple[int, int], int] = defaultdict(int)
    for members in index.values():
        if 1 < len(members) <= cap:
            members = sorted(members)
            for i, a in enumerate(members):
                for b in members[i + 1 :]:
                    shared[(a, b)] += 1
    out: dict[int, dict[int, float]] = defaultdict(dict)
    for (a, b), inter in shared.items():
        share = inter / (len(shingles[a]) + len(shingles[b]) - inter)
        if share >= threshold:
            out[a][b] = out[b][a] = round(share, 2)
    return out


def near_duplicate_pairs(items: list[tuple[int, str]]) -> dict[int, set[int]]:
    """Find items whose SimHash differs by <= NEAR_DUP_BITS bits using 4x16-bit banding."""
    buckets: dict[tuple[int, int], list[int]] = defaultdict(list)
    values = {}
    for key, sh in items:
        v = int(sh, 16)
        values[key] = sh
        for band in range(4):
            buckets[(band, (v >> (band * 16)) & 0xFFFF)].append(key)
    pairs: dict[int, set[int]] = defaultdict(set)
    for members in buckets.values():
        if len(members) < 2:
            continue
        head = members[:200]  # cap comparisons for very large buckets of templated pages
        for a in members:
            for b in head:
                if a != b and b not in pairs[a] and hamming(values[a], values[b]) <= NEAR_DUP_BITS:
                    pairs[a].add(b)
                    pairs[b].add(a)
    return pairs


def analyse_crawl(crawl_id: int, *, sitemap: SitemapReport | None = None, site_checks: dict | None = None,
                  external_status: dict[str, dict] | None = None, image_status: dict[str, dict] | None = None,
                  resource_status: dict[str, dict] | None = None, limit_hit: bool = False) -> dict:
    sitemap = sitemap or SitemapReport()
    site_checks = site_checks or {}
    external_status = external_status or {}
    image_status = image_status or {}
    resource_status = resource_status or {}
    issues: list[dict] = []

    with session_scope() as db:
        crawl = db.get(Crawl, crawl_id)
        start_url = crawl.start_url
        db.execute(delete(Issue).where(Issue.crawl_id == crawl_id, Issue.rule_id.in_(POST_RULES)))

        cols = (Page.id, Page.url, Page.status_code, Page.error, Page.is_html, Page.redirect_to, Page.indexable,
                Page.indexability_reason, Page.title, Page.meta_description, Page.h1, Page.canonical, Page.content_hash,
                Page.simhash, Page.lang, Page.in_sitemap, Page.blocked_by_robots, Page.found_via, Page.word_count,
                Page.response_ms, Page.content_type, Page.size_bytes)
        pages = [SimpleNamespace(**row._mapping) for row in db.execute(select(*cols).where(Page.crawl_id == crawl_id))]
        by_url = {p.url: p for p in pages}
        by_id = {p.id: p for p in pages}
        index = {p.id: i for i, p in enumerate(pages)}
        n = len(pages)

        def add(rule_id: str, page, details: dict) -> None:
            r = RULES[rule_id]
            issues.append({"crawl_id": crawl_id, "page_id": page.id if page is not None else None,
                           "url": page.url if page is not None else start_url, "rule_id": rule_id,
                           "severity": r.severity, "category": r.category, "details": details})

        # ---------------------------------------------------------------- redirects
        def resolve(url: str) -> tuple[list[str], str]:
            """Follow redirect_to pointers. Returns (hops, outcome) with outcome ok|loop|broken|external|unknown."""
            hops, seen, cur = [], {url}, url
            while True:
                p = by_url.get(cur)
                if p is None:
                    ext = external_status.get(cur)
                    if ext is None:
                        return hops, "unknown"
                    return hops, "broken" if is_broken_external(ext.get("status"), ext.get("error")) else "external"
                if not p.redirect_to:
                    bad = p.status_code is None or p.status_code >= 400
                    return hops, "broken" if bad and not p.blocked_by_robots else "ok"
                hops.append(p.redirect_to)
                if p.redirect_to in seen:
                    return hops, "loop"
                seen.add(p.redirect_to)
                cur = p.redirect_to
                if len(hops) > 20:
                    return hops, "loop"

        final_of: dict[str, str] = {}
        redirect_rows = []
        for p in pages:
            if not p.redirect_to:
                continue
            hops, outcome = resolve(p.url)
            final_of[p.url] = hops[-1] if hops else p.url
            redirect_rows.append({"url": p.url, "status": p.status_code, "hops": len(hops), "chain": hops[:12], "outcome": outcome})
            if outcome == "loop":
                add("redirect_loop", p, {"chain": hops[:12]})
            else:
                if len(hops) > 1:
                    add("redirect_chain", p, {"hops": len(hops), "chain": hops[:12]})
                if outcome == "broken":
                    add("redirect_broken", p, {"chain": hops[:12]})

        # ---------------------------------------------------------------- links
        out_edges: list[set[int]] = [set() for _ in range(n)]
        in_sources: list[set[int]] = [set() for _ in range(n)]
        broken_int: dict[int, list] = defaultdict(list)
        broken_ext: dict[int, list] = defaultdict(list)
        to_redirect: dict[int, list] = defaultdict(list)
        target_updates: dict[str, tuple[int | None, str | None]] = {}
        incoming_follow: Counter = Counter()
        incoming_nofollow: Counter = Counter()
        insecure_links: dict[int, list] = defaultdict(list)
        link_counts = Counter()
        anchor_targets: dict[str, set[str]] = defaultdict(set)
        anchor_sources: dict[str, set[int]] = defaultdict(set)
        for src_id, target, anchor, nofollow, internal in db.execute(
            select(Link.source_page_id, Link.target_url, Link.anchor, Link.nofollow, Link.is_internal)
            .where(Link.crawl_id == crawl_id).execution_options(yield_per=5000)
        ):
            link_counts["internal" if internal else "external"] += 1
            if internal:
                if src_id in by_id and urlsplit(by_id[src_id].url).scheme == "https" and urlsplit(target).scheme == "http":
                    insecure_links[src_id].append(target)
                t_for_count = by_url.get(target)
                if t_for_count is not None and src_id in by_id and src_id != t_for_count.id:
                    (incoming_nofollow if nofollow else incoming_follow)[t_for_count.id] += 1
                if anchor and src_id in index:
                    key = " ".join(anchor.casefold().split())
                    if len(key) >= 3:
                        anchor_targets[key].add(target)
                        anchor_sources[key].add(src_id)
                t = by_url.get(target)
                if t is None:
                    continue  # not crawled (limit reached or excluded)
                target_updates[target] = (t.status_code, t.error)
                if src_id in index and t.id != src_id:
                    if not nofollow:
                        out_edges[index[src_id]].add(index[t.id])
                    in_sources[index[t.id]].add(index[src_id])
                if t.blocked_by_robots:
                    continue
                if t.status_code is None or t.status_code >= 400:
                    broken_int[src_id].append({"url": target, "status": t.status_code, "error": t.error, "anchor": anchor})
                elif t.redirect_to:
                    to_redirect[src_id].append({"url": target, "status": t.status_code, "final": final_of.get(target)})
            else:
                ext = external_status.get(target)
                if ext is None:
                    continue
                target_updates[target] = (ext.get("status"), ext.get("error"))
                if is_broken_external(ext.get("status"), ext.get("error")):
                    broken_ext[src_id].append({"url": target, "status": ext.get("status"), "error": ext.get("error"), "anchor": anchor})
        for src_id, targets in insecure_links.items():
            add("internal_https_to_http", by_id[src_id], {"targets": list(dict.fromkeys(targets))[:20]})
        for p in pages:
            followed = incoming_follow[p.id]
            unfollowed = incoming_nofollow[p.id]
            if p.indexable and followed == 0 and unfollowed:
                add("only_nofollow_inlinks", p, {"nofollow": unfollowed, "crawl_limited": limit_hit})
            elif p.indexable and followed == 1:
                add("one_dofollow_inlink", p, {"dofollow": followed, "nofollow": unfollowed, "crawl_limited": limit_hit})
        ambiguous_by_source: dict[int, list] = defaultdict(list)
        for anchor, targets in anchor_targets.items():
            if len(targets) > 1:
                for src_id in anchor_sources[anchor]:
                    ambiguous_by_source[src_id].append({"anchor": anchor[:200], "targets": sorted(targets)[:10]})
        for src_id, entries in ambiguous_by_source.items():
            add("ambiguous_internal_anchor", by_id[src_id], {"anchors": entries[:20]})
        for src_id, items in broken_int.items():
            link_counts["broken_internal"] += len(items)
            add("broken_internal_link", by_id[src_id], {"count": len(items), "links": items[:25]})
        for src_id, items in broken_ext.items():
            link_counts["broken_external"] += len(items)
            add("broken_external_link", by_id[src_id], {"count": len(items), "links": items[:25]})
        for src_id, items in to_redirect.items():
            add("link_to_redirect", by_id[src_id], {"count": len(items), "links": items[:25]})
        if target_updates:
            stmt = text("UPDATE links SET target_status = :s, target_error = :e WHERE crawl_id = :c AND target_url = :u")
            db.execute(stmt, [{"s": s, "e": e, "c": crawl_id, "u": u} for u, (s, e) in target_updates.items()])

        # redirects pass link equity and reachability to their target
        for p in pages:
            if p.redirect_to and urlsplit(p.url).scheme == "https" and urlsplit(p.redirect_to).scheme == "http":
                add("redirect_https_to_http", p, {"target": p.redirect_to})
            if p.redirect_to and p.redirect_to in by_url:
                out_edges[index[p.id]] = {index[by_url[p.redirect_to].id]}

        # ---------------------------------------------------------------- depth (BFS) and PageRank
        depth: list[int | None] = [None] * n
        start = by_url.get(start_url)
        if start is not None:
            depth[index[start.id]] = 0
            dq = deque([index[start.id]])
            while dq:
                i = dq.popleft()
                step = 0 if pages[i].redirect_to else 1
                for j in out_edges[i]:
                    nd = depth[i] + step
                    if depth[j] is None or nd < depth[j]:
                        depth[j] = nd
                        (dq.appendleft if step == 0 else dq.append)(j)
        ranks = pagerank(n, out_edges)

        # ---------------------------------------------------------------- architecture
        sitemap_has_urls = bool(sitemap.urls)
        for i, p in enumerate(pages):
            p.inlinks = len(in_sources[i])
            p.depth = depth[i]
            p.pagerank = round(ranks[i], 4) if ranks else 0.0
            if not p.indexable:
                continue
            if p.inlinks == 0 and p.url != start_url and depth[i] is None:
                add("orphan_page", p, {"found_via": p.found_via, "in_sitemap": p.in_sitemap})
            elif depth[i] is not None and depth[i] > DEEP:
                add("deep_page", p, {"depth": depth[i]})
            if p.inlinks == 1 and depth[i] not in (None, 0, 1):
                add("single_inlink", p, {})
            if sitemap_has_urls and not p.in_sitemap:
                add("not_in_sitemap", p, {})
        for p in pages:
            sitemap_files = sitemap.urls.get(p.url, {}).get("sitemaps", [])
            if len(sitemap_files) > 1:
                add("sitemap_multiple", p, {"sitemaps": sitemap_files[:20]})
            if p.in_sitemap and not p.indexable:
                add("sitemap_non_indexable", p, {"reason": p.indexability_reason or (f"HTTP {p.status_code}" if p.status_code else p.error),
                                                 "sitemap": sitemap.urls.get(p.url, {}).get("sitemap")})

        # ---------------------------------------------------------------- duplicates
        indexable = [p for p in pages if p.indexable]
        dup_groups = {}
        duplicate_hreflang = {
            pid: (data or {}).get("hreflang", [])[:20]
            for pid, data in db.execute(select(Page.id, Page.data).where(Page.crawl_id == crawl_id, Page.is_html.is_(True)))
            if (data or {}).get("hreflang")
        }
        for attr, rule in (("title", "title_duplicate"), ("meta_description", "description_duplicate"),
                           ("h1", "h1_duplicate"), ("content_hash", "duplicate_content")):
            groups: dict[str, list] = defaultdict(list)
            for p in indexable:
                v = getattr(p, attr)
                if v and (attr != "content_hash" or p.word_count >= 30):
                    groups[v.strip().lower() if attr != "content_hash" else v].append(p)
            groups = {k: v for k, v in groups.items() if len(v) > 1}
            dup_groups[rule] = len(groups)
            for value, members in groups.items():
                for p in members:
                    others = [m.url for m in members if m.id != p.id]
                    add(rule, p, {"value": None if attr == "content_hash" else value[:200], "count": len(members), "other_urls": others[:10],
                                  "canonical": p.canonical, "lang": p.lang,
                                  "hreflang": duplicate_hreflang.get(p.id, [])})
        candidates = [(p.id, p.simhash) for p in indexable if p.simhash and p.word_count >= 50]
        near = near_duplicate_pairs(candidates)
        near_count = 0
        for pid, others in near.items():
            p = by_id[pid]
            others = [by_id[o].url for o in others if by_id[o].content_hash != p.content_hash]
            if others:
                near_count += 1
                add("near_duplicate_content", p, {"other_urls": others[:10], "canonical": p.canonical,
                                                  "lang": p.lang, "hreflang": duplicate_hreflang.get(p.id, [])})
        dup_groups["near_duplicate_pages"] = near_count
        long_pages = {p.id for p in indexable if (p.word_count or 0) >= 150}
        if len(long_pages) > 1:
            texts = list(db.execute(select(Page.id, Page.text).where(Page.crawl_id == crawl_id, Page.id.in_(long_pages))))
            flagged_near = {pid for pid in near}
            template_count = 0
            for pid, others in template_pairs(texts).items():
                p = by_id[pid]
                others = {o: v for o, v in others.items() if by_id[o].content_hash != p.content_hash
                          and not (pid in flagged_near and o in near.get(pid, set()))}
                if others:
                    template_count += 1
                    add("template_content", p, {"other_urls": [{"url": by_id[o].url, "shared": v}
                                                               for o, v in sorted(others.items(), key=lambda x: -x[1])][:10],
                                                "canonical": p.canonical, "lang": p.lang,
                                                "hreflang": duplicate_hreflang.get(p.id, [])})
            dup_groups["template_pages"] = template_count

        # Compare bounded paragraph hashes; only content retained during this crawl is eligible.
        paragraph_groups: dict[str, list[tuple[int, str]]] = defaultdict(list)
        for pid, data in db.execute(select(Page.id, Page.data).where(Page.crawl_id == crawl_id, Page.is_html.is_(True))):
            if pid not in by_id or not by_id[pid].indexable:
                continue
            seen = set()
            for paragraph in (data or {}).get("paragraphs", [])[:100]:
                if not isinstance(paragraph, dict):
                    continue
                digest = paragraph.get("hash")
                excerpt = paragraph.get("excerpt", "")
                if isinstance(digest, str) and digest not in seen:
                    paragraph_groups[digest].append((pid, excerpt))
                    seen.add(digest)
        repeated: dict[int, list] = defaultdict(list)
        for members in paragraph_groups.values():
            if len(members) < 2:
                continue
            for pid, paragraph in members:
                repeated[pid].append({"excerpt": paragraph[:200], "other_urls": list(islice((by_id[other].url for other, _ in members if other != pid), 10))})
        for pid, entries in repeated.items():
            add("duplicate_paragraph", by_id[pid], {"paragraphs": entries[:10]})

        # ---------------------------------------------------------------- canonicals
        for p in pages:
            if not p.is_html or not p.canonical or p.canonical == p.url:
                continue
            t = by_url.get(p.canonical)
            if t is None:
                continue
            if t.redirect_to and t.status_code in (301, 302, 303, 307, 308):
                add("canonical_to_redirect", p, {"canonical": p.canonical, "status": t.status_code, "redirect_to": t.redirect_to})
            elif t.status_code != 200 or t.indexability_reason in ("noindex", "blocked by robots.txt"):
                add("canonical_broken", p, {"canonical": p.canonical, "status": t.status_code, "reason": t.indexability_reason})
            elif t.canonical and t.canonical != t.url:
                add("canonical_chain", p, {"canonical": p.canonical, "points_to": t.canonical})

        # ---------------------------------------------------------------- per-page JSON data pass
        hreflang_of: dict[int, list[dict]] = {}
        schema_types = Counter()
        pages_with_schema = 0
        start_data: dict = {}
        for pid, data in db.execute(select(Page.id, Page.data).where(Page.crawl_id == crawl_id, Page.is_html.is_(True))
                                    .execution_options(yield_per=500)):
            data = data or {}
            p = by_id[pid]
            if p.url == start_url or (start is not None and final_of.get(start_url) == p.url):
                start_data = data
            if data.get("hreflang"):
                hreflang_of[pid] = data["hreflang"]
            types = all_types(data.get("jsonld") or [])
            if types or data.get("microdata_types"):
                pages_with_schema += 1
            schema_types.update(types)
            if resource_status:
                findings: dict[str, list] = defaultdict(list)
                for resource in data.get("resources", []):
                    kind, url = resource.get("type"), resource.get("url")
                    st = resource_status.get(url)
                    if kind not in ("javascript", "css") or not st:
                        continue
                    suffix = "js_resource" if kind == "javascript" else "css_resource"
                    code = st.get("status")
                    if code is not None and code >= 400 and code not in _UNVERIFIABLE:
                        findings["broken_" + suffix].append({"url": url, "status": code})
                    elif st.get("hops", 0) > 0 and code is not None and code < 400:
                        findings["redirected_" + suffix].append({"url": url, "status": code, "final_url": st.get("final_url")})
                for rule_id, resources in findings.items():
                    add(rule_id, p, {"count": len(resources), "resources": resources[:20]})
            if image_status and data.get("images"):
                broken, large = [], []
                for img in data["images"]:
                    st = image_status.get(img["src"])
                    if not st:
                        continue
                    if (st.get("status") or 0) >= 400 and st.get("status") not in _UNVERIFIABLE:
                        broken.append({"url": img["src"], "status": st["status"]})
                    elif st.get("bytes") and st["bytes"] > LARGE_IMAGE:
                        large.append({"url": img["src"], "bytes": st["bytes"]})
                if broken:
                    add("broken_image", p, {"count": len(broken), "images": broken[:20]})
                if large:
                    add("img_large", p, {"count": len(large), "images": large[:20]})

        # ---------------------------------------------------------------- hreflang reciprocity
        for pid, alts in hreflang_of.items():
            p = by_id[pid]
            missing, broken = [], []
            for alt in alts:
                href = alt["href"]
                if href == p.url:
                    continue
                t = by_url.get(href)
                if t is None:
                    continue
                if t.status_code != 200 or not t.indexable:
                    broken.append({"hreflang": alt["lang"], "url": href, "status": t.status_code, "reason": t.indexability_reason})
                    continue
                back = {a["href"] for a in hreflang_of.get(t.id, [])}
                if p.url not in back:
                    missing.append({"hreflang": alt["lang"], "url": href})
            if missing:
                add("hreflang_no_return", p, {"alternates": missing[:20]})
            if broken:
                add("hreflang_broken", p, {"alternates": broken[:20]})
        for pid, alts in hreflang_of.items():
            expected = {(a["lang"].lower(), a["href"]) for a in alts if a.get("lang") and a.get("href")}
            differs = []
            for _, href in expected:
                target = by_url.get(href)
                if target is None or target.id == pid or target.id not in hreflang_of:
                    continue
                actual = {(a["lang"].lower(), a["href"]) for a in hreflang_of[target.id] if a.get("lang") and a.get("href")}
                if actual != expected:
                    differs.append(target.url)
            if differs:
                add("hreflang_inconsistent_set", by_id[pid], {"different_urls": differs[:20]})
        by_hash: dict[str, list] = defaultdict(list)
        for p in indexable:
            if p.content_hash and p.word_count >= 30:
                by_hash[p.content_hash].append(p)
        for members in by_hash.values():
            locales = {language_of(m.lang) or "" for m in members} | {locale_from_path(urlsplit(m.url).path) or "" for m in members}
            if len(members) > 1 and len(locales - {""}) > 1 and not any(m.id in hreflang_of for m in members):
                for m in members:
                    add("intl_duplicate", m, {"other_urls": [o.url for o in members if o.id != m.id][:10]})

        # ---------------------------------------------------------------- site-level rules
        robots = site_checks.get("robots") or {}
        if robots:
            if robots.get("blocks_start"):
                add("robots_blocks_site", None, {"robots_status": robots.get("status")})
            if (robots.get("status") or 0) >= 500:
                add("robots_unreachable", None, {"status": robots.get("status")})
            elif not robots.get("present"):
                add("robots_missing", None, {"status": robots.get("status")})
            if robots.get("errors"):
                add("robots_syntax", None, {"errors": robots["errors"]})
            # Engine-specific blocks that this crawl (using its own user agent) would not notice.
            if not robots.get("blocks_start") and (robots.get("status") or 0) < 500:
                if robots.get("googlebot_blocks_start"):
                    add("robots_googlebot_blocked", None, {"robots_status": robots.get("status")})
                if robots.get("bingbot_blocks_start"):
                    add("robots_bingbot_blocked", None, {"robots_status": robots.get("status")})
            if robots.get("bingbot_missing_generic"):
                add("robots_bingbot_group_incomplete", None, {"missing_disallows": robots["bingbot_missing_generic"]})
        tls = site_checks.get("tls") or {}
        if 0 <= tls.get("days_remaining", -1) <= 30:
            add("tls_expiring", None, tls)
        good_files = [f for f in sitemap.files if f.status == 200 and f.kind != "unknown"]
        if not good_files:
            add("sitemap_missing", None, {})
        elif robots.get("present") and not robots.get("sitemaps"):
            add("sitemap_not_in_robots", None, {"sitemaps": [f.url for f in good_files][:5]})
        if any(f.kind == "urlset" for f in good_files) and sitemap.urls and not any(v.get("lastmod") for v in sitemap.urls.values()):
            add("sitemap_lastmod_missing", None, {"urls": len(sitemap.urls)})
        bad_files = [f for f in sitemap.files if f.errors]
        if bad_files:
            add("sitemap_invalid", None, {"sitemaps": [{"url": f.url, "errors": f.errors[:5]} for f in bad_files][:10]})
        hv = site_checks.get("http_version")
        if hv and hv.get("status") is not None and not (hv.get("redirect_to") or "").startswith("https://"):
            if hv["status"] < 400:
                add("https_not_enforced", None, hv)
        var = site_checks.get("host_variant")
        if var and var.get("status") == 200 and var.get("final_host") == var.get("host"):
            add("host_variants", None, var)
        geo_site = site_checks.get("geo") or {}
        if geo_site.get("blocked_search"):
            add("geo_ai_search_blocked", None, {"crawlers": geo_site["blocked_search"]})
        if geo_site.get("blocked_user"):
            add("geo_ai_user_blocked", None, {"crawlers": geo_site["blocked_user"]})
        if geo_site and not geo_site.get("llms_ok"):
            add("geo_llms_missing", None, {"status": geo_site.get("llms_status")})
        elif geo_site.get("llms_issues"):
            add("geo_llms_incomplete", None, {"issues": geo_site["llms_issues"]})
        if geo_site.get("cloudflare_blocks"):
            add("geo_cloudflare_ai_block", None, {"crawlers": geo_site["cloudflare_blocks"]})
        if geo_site.get("restrictive"):
            add("geo_content_signal_restrictive", None, {"signals": geo_site["restrictive"]})
        if start is not None and start_data:
            if start_url.startswith("https://") and not start_data.get("hsts"):
                add("hsts_missing", None, {})
            if not start_data.get("favicon"):
                add("favicon_missing", None, {})

        # ---------------------------------------------------------------- persist issues, score
        for i in range(0, len(issues), 2000):
            db.execute(insert(Issue), issues[i : i + 2000])
        db.flush()
        page_rules: dict[int, set[tuple[str, str]]] = defaultdict(set)
        sev_counts, rule_counts, cat_counts = Counter(), Counter(), Counter()
        site_penalty = 0.0
        site_rules: list[tuple[str, str]] = []
        for pid, rule_id, sev, cat in db.execute(select(Issue.page_id, Issue.rule_id, Issue.severity, Issue.category).where(Issue.crawl_id == crawl_id)):
            sev_counts[sev] += 1
            rule_counts[rule_id] += 1
            cat_counts[cat] += 1
            if pid is None:
                site_penalty += SITE_PENALTY[sev]
                site_rules.append((rule_id, sev))
            else:
                page_rules[pid].add((rule_id, sev))
        updates, scored = [], []
        for p in pages:
            rules = page_rules.get(p.id, set())
            score = None
            if p.is_html or p.status_code is None or (p.status_code or 0) >= 400:
                if not p.blocked_by_robots:
                    score = max(0.0, 100.0 - sum(PAGE_PENALTY[s] for _, s in rules))
                    scored.append(score)
            updates.append({"id": p.id, "inlinks": p.inlinks, "depth": p.depth, "pagerank": p.pagerank,
                            "score": score, "issue_count": len(rules)})
        for i in range(0, len(updates), 2000):
            db.execute(update(Page), updates[i : i + 2000])
        site_score = round(max(0.0, (sum(scored) / len(scored) if scored else 0.0) - site_penalty), 1) if scored else None
        profile_scores = _calculate_profile_scores(pages, page_rules, site_rules)

        # ---------------------------------------------------------------- statistics
        status_classes = Counter()
        for p in pages:
            if p.blocked_by_robots:
                status_classes["blocked"] += 1
            elif p.status_code is None:
                status_classes["error"] += 1
            else:
                status_classes[f"{p.status_code // 100}xx"] += 1
        html_ok = [p for p in pages if p.is_html and p.status_code == 200]
        depth_dist = Counter(str(p.depth) if p.depth is not None else "unreachable" for p in html_ok)
        reasons = Counter(p.indexability_reason for p in pages if p.is_html and not p.indexable and p.indexability_reason)
        types = Counter((p.content_type or "unknown").split("/")[-1] if p.status_code else "n/a" for p in pages)
        stats = {
            "score": site_score,
            "profile_scores": profile_scores,
            "total_urls": n,
            "html_pages": len(html_ok),
            "indexable_pages": len(indexable),
            "non_indexable_pages": len(html_ok) - len(indexable),
            "non_indexable_reasons": dict(reasons),
            "status_classes": dict(status_classes),
            "content_types": dict(types.most_common(12)),
            "depth_distribution": dict(depth_dist),
            "issues_by_severity": {s: sev_counts.get(s, 0) for s in ("critical", "high", "medium", "low")},
            "issues_by_category": dict(cat_counts),
            "issues_by_rule": dict(rule_counts),
            "affected_pages": len(page_rules),
            "avg_word_count": round(sum(p.word_count for p in indexable) / len(indexable)) if indexable else 0,
            "avg_response_ms": round(sum(p.response_ms for p in html_ok) / len(html_ok)) if html_ok else 0,
            "links": {"internal": link_counts["internal"], "external": link_counts["external"],
                      "broken_internal": link_counts["broken_internal"], "broken_external": link_counts["broken_external"],
                      "external_checked": len(external_status)},
            "images_checked": len(image_status),
            "redirects": {"total": len(redirect_rows), "chains": sum(1 for r in redirect_rows if r["hops"] > 1),
                          "loops": sum(1 for r in redirect_rows if r["outcome"] == "loop")},
            "duplicates": dup_groups,
            "schema": {"pages_with_schema": pages_with_schema, "types": dict(schema_types.most_common(40))},
            "hreflang_pages": len(hreflang_of),
            "sitemap": {**sitemap.to_dict(),
                        "urls_crawled": sum(1 for p in pages if p.in_sitemap),
                        "with_lastmod": sum(1 for v in sitemap.urls.values() if v.get("lastmod")),
                        "lastmod_by_year": dict(Counter(v["lastmod"][:4] for v in sitemap.urls.values() if v.get("lastmod"))),
                        "not_crawled": [u for u in sitemap.urls if u not in by_url][:200]},
            "site_checks": site_checks,
            "limit_reached": limit_hit,
        }
        crawl.stats = stats
        crawl.score = site_score
        crawl.pages_crawled = n
        return stats
