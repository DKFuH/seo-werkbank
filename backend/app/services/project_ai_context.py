"""Bounded local evidence for the project assistant. No integration requests."""
from __future__ import annotations

from datetime import timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..audit.rules import RULES
from ..models import Competitor, Crawl, GscRow, Issue, SeoResearchRecord, SeoWorkItem, Site


def build_context(db: Session, site: Site, crawl: Crawl | None) -> tuple[dict, list[dict], list[str]]:
    """Context sections, the sources they come from and the data that is missing.

    Each section carries the ``source_id`` (S1, S2, …) of its entry in ``sources`` so the model can cite it
    and the answer can be checked against it.
    """
    data: dict = {"project": {"name": site.name[:150], "domain": site.domain}}
    sources: list[dict] = []
    gaps = []

    def source(section: str, label: str, href: str, period: str | None) -> str:
        source_id = f"S{len(sources) + 1}"
        sources.append({"id": source_id, "section": section, "label": label, "href": href, "period": period})
        data[section]["source_id"] = source_id
        return source_id
    if crawl:
        counts = db.execute(select(Issue.rule_id, func.count()).where(Issue.crawl_id == crawl.id)
                            .group_by(Issue.rule_id).order_by(func.count().desc(), Issue.rule_id).limit(12)).all()
        data["audit"] = {
            "crawl_id": crawl.id, "finished_at": crawl.finished_at, "score": crawl.score,
            "urls": crawl.pages_crawled, "indexable_pages": (crawl.stats or {}).get("indexable_pages"),
            "issue_counts": (crawl.stats or {}).get("issues_by_severity"),
            "top_rules": [{"title": RULES[key].title, "severity": RULES[key].severity, "count": count}
                          for key, count in counts if key in RULES],
        }
        source("audit", "Website-Audit", "/audit", crawl.finished_at.date().isoformat() if crawl.finished_at else None)
    else:
        gaps.append("Website-Audit: kein abgeschlossener Crawl")

    scope = (GscRow.site_id == site.id, GscRow.dataset == "query_page")
    latest = db.scalar(select(func.max(GscRow.day)).where(*scope))
    window = scope
    if latest:
        window += (GscRow.day.between(latest - timedelta(days=27), latest),)
    clicks, impressions, start, end = db.execute(select(
        func.sum(GscRow.clicks), func.sum(GscRow.impressions), func.min(GscRow.day), func.max(GscRow.day),
    ).where(*window)).one()
    if clicks is not None and impressions is not None:
        data["search_console"] = {"clicks": clicks, "impressions": impressions, "observed_from": start, "observed_to": end}
        period = f"{start.isoformat()} – {end.isoformat()}" if start and end else "Undatierter Import"
        source("search_console", "Search Console", "/search-console", period)
    else:
        gaps.append("Search Console: keine gespeicherten Query-/URL-Messwerte")

    competitors = db.execute(select(Competitor.name, Competitor.domain).where(Competitor.site_id == site.id)
                             .order_by(Competitor.id.desc()).limit(10)).all()
    if competitors:
        data["competitors"] = {"items": [{"name": name[:100], "domain": domain} for name, domain in competitors]}
        source("competitors", "Wettbewerber", "/competitors", "Bis zu 10 zuletzt angelegte Einträge")
    else:
        gaps.append("Wettbewerber: keine Einträge")

    work = db.execute(select(SeoWorkItem.title, SeoWorkItem.status, SeoWorkItem.updated_at)
                      .where(SeoWorkItem.site_id == site.id).order_by(SeoWorkItem.updated_at.desc(), SeoWorkItem.id.desc()).limit(12)).all()
    if work:
        data["work"] = {"items": [{"title": title[:140], "status": status, "updated_at": updated} for title, status, updated in work]}
        source("work", "SEO-Maßnahmen", "/seo-work", "Bis zu 12 zuletzt aktualisierte Einträge")
    else:
        gaps.append("SEO-Maßnahmen: keine Einträge")

    serp = db.execute(select(SeoResearchRecord.title, SeoResearchRecord.observed_at)
                      .where(SeoResearchRecord.site_id == site.id, SeoResearchRecord.kind == "serp_feature")
                      .order_by(SeoResearchRecord.observed_at.desc(), SeoResearchRecord.id.desc()).limit(6)).all()
    if serp:
        data["stored_serp_notes"] = {"items": [{"title": title[:140], "observed_at": observed} for title, observed in serp]}
        source("stored_serp_notes", "Gespeicherte SERP-Beobachtungen", "/research", "Bis zu 6 dokumentierte Beobachtungen")
    else:
        gaps.append("SERP: keine gespeicherten Beobachtungen")
    # Matomo figures are only fetched live in the Matomo views; nothing is stored the assistant could cite.
    gaps.append("Matomo: keine gespeicherte Messreihe für den Assistenten verfügbar")
    return data, sources, gaps
