"""Explicit project and crawl views exposed to the MCP reader."""
from enum import StrEnum

PROJECT_VIEWS = {
    "tracking_rendering": ("diagnostics/tracking-overview", "crawl_id pages_audited conversion_links method", {}),
    "index_candidates": ("index-intelligence/candidates", "items source note", {"limit": 25}),
    "search_coverage": ("search-performance/coverage", "google bing", {}),
    "indexing": ("index-intelligence/history", "items total_stored method", {"limit": 25}),
    "ranktracker": ("rank-targets", "items method", {}),
    "keyword_mapping": ("keywords/mapping", "items crawl_id pages_considered summary gsc_available method message", {}),
    "serp_features": ("research/serp-features", "sources method", {}),
    "ai_mentions": ("ai-visibility/observations", "items method", {"limit": 25}),
    "ai_recommendations": ("ai-prompt-tests", "items method", {}),
    "geo_citations": ("research/geo-citations", "platforms samples_reviewed method", {}),
    "geo_draft": ("geo/llms-txt-draft", "crawl_id text method", {}),
    "seo_timeline": ("research/change-timeline", "items method", {}),
    "topic_radar": ("competitor-topic-radar", "has_data reason topics method", {"limit": 25}),
    "research": ("research", "items categories method", {"limit": 25}),
    "content_refresh": ("content-refresh", "has_data reason pages total_pages source start_date end_date notes method", {"limit": 25}),
    "content_gaps": ("content-gap", "has_data reason clusters total_clusters source start_date end_date notes method", {}),
    "content_intelligence": ("content-intelligence", "has_data reason decay trends cannibalisation source start_date end_date notes", {"limit": 25}),
    "content_topics": ("content-intelligence/topics", "has_data reason crawl_id crawl_date eligible_rows analyzed_pages pages_with_word_pairs total_groups excluded_broad_terms groups total_questions questions similar_title_pairs total_similar_title_pairs truncated method", {"limit": 25}),
    "content_studio": ("content-studio", "cases buyer_questions brand_claims experiments method", {}),
    "content_evidence": ("research/content-evidence", "items method", {}),
    "quality_cro": ("research/cro-audit", "crawl_id items method", {}),
    "provider_status": ("external-intelligence/status", "providers note", {}),
    "conversion_trust": ("conversion-trust", "crawl_id pages sources method", {}),
    "local_evidence": ("local-action-plan", "citations review_requests method", {}),
    "website_health": ("website-health", "has_monitor period monitor summary bars candles incidents method", {}),
    "economic_opportunities": ("dependency-audit", "has_data reason total_clicks total_impressions landingpage_concentration search_term_concentration channel_resilience method", {}),
    "research_topic_coverage": ("research/topic-coverage", "crawl_id items sampled_pages pages_truncated topics_truncated method", {}),
    "research_questions": ("research/question-tree", "topics method", {}),
    "research_journeys": ("research/journeys", "crawl_id items method", {}),
    "research_comparisons": ("research/comparison-review", "items method", {}),
    "research_asset_briefs": ("research/asset-briefs", "items method", {}),
    "research_indexing": ("research/indexing-review", "crawl_id items method", {}),
    "link_recovery": ("link-recovery", "items total_lost note", {}),
    "image_diagnostics": ("diagnostics/images", "crawl_id pages method", {"limit": 25}),
    "schema_pages": ("schema-manager/pages", "crawl_id pages", {}),
    "directory_evidence": ("authority/directories", "items method", {}),
    "ai_source_stability": ("authority/ai-source-stability", "items observations_considered method", {}),
    "experiments": ("experiments", "items count method", {}),
    "ai_results": ("ai/results", "total items", {"per_page": 10}),
}
CRAWL_VIEWS = {
    "duplicates": ("duplicates", "duplicate_content near_duplicate_content title_duplicate description_duplicate h1_duplicate"),
    "link_opportunities": ("link-opportunities", "items total method"),
    "link_context": ("link-opportunities/context", "items total inspected truncated method"),
    "link_topics": ("link-topic-groups", "crawl_id eligible_rows analyzed_pages truncated total_groups groups method"),
    "internal_links": ("internal-links", "top_pages weak_pages orphans inlink_distribution depth_distribution anchors pagerank_note placement_sample"),
    "sitemaps": ("sitemaps", "url_count urls_crawled indexable_pages files robots canonical_mismatch non_indexable_in_sitemap indexable_missing_from_sitemap indexing_note"),
    "structured_data": ("schema", "types pages_without_schema pages"),
    "international_seo": ("hreflang", "pages_with_hreflang hreflang_values html_lang_values url_locales issues sitemap_checked is_multilingual"),
    "local_seo": ("local", "has_local_schema nap gbp_note"),
}
ProjectView = StrEnum("ProjectView", {name.upper(): name for name in PROJECT_VIEWS})
CrawlView = StrEnum("CrawlView", {name.upper(): name for name in CRAWL_VIEWS})


def bounded_view(data: dict, keys: str, limit: int, view: str) -> dict:
    """Keep the public evidence fields and cap every returned collection."""
    clipped = False

    def bounded(value, depth: int = 0):
        nonlocal clipped
        if isinstance(value, (dict, list)) and depth >= 7:
            clipped |= bool(value)
            return {} if isinstance(value, dict) else []
        if isinstance(value, list):
            clipped |= len(value) > limit
            return [bounded(item, depth + 1) for item in value[:limit]]
        if isinstance(value, dict):
            clipped |= len(value) > 100
            return {key: bounded(value[key], depth + 1) for key in list(value)[:100]}
        if isinstance(value, str) and len(value) > 2000:
            clipped = True
            return value[:2000]
        return value

    result = {key: data[key] for key in keys.split() if key in data}
    if view == "tracking_rendering":
        links = result.get("conversion_links", {})
        result["conversion_links"] = {key: links[key] for key in ("tel_count", "mailto_count") if key in links}
    elif view == "research":
        result["items"] = [{key: row[key] for key in ("id", "kind", "title", "observed_at") if key in row}
                           for row in result.get("items", [])]
    elif view == "priorities":
        result["active_work"] = [{key: value for key, value in row.items() if key != "dependency_notes"}
                                 for row in result.get("active_work", [])]
    return {"view": view, "data": bounded(result), "truncated": clipped}
