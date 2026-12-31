"""Evidence for an AI content draft of one content task: page text, measured queries, task notes.

The model only receives what the app already shows; the draft is a suggestion for the
editor and passes through the unchanged human approval (content_proposals).
"""
from __future__ import annotations

from datetime import timedelta

from fastapi import HTTPException
from sqlalchemy import case, func, select
from sqlalchemy.orm import Session

from ..models import Crawl, GscRow, Page, SeoContentProposal, SeoWorkItem, Site
from .business_value import assess
from .content_refresh import page_key

QUERY_DAYS = 90
MAX_QUERIES = 25


def _page(db: Session, crawl: Crawl | None, url: str) -> dict | None:
    if crawl is None:
        return None
    key = page_key(url)
    for p in db.scalars(select(Page).where(Page.crawl_id == crawl.id, Page.url.in_({url, key}))):
        text = db.scalar(select(Page.text).where(Page.id == p.id)) or ""
        headings = (p.data or {}).get("headings") or []
        return {"url": p.url, "title": p.title, "meta_description": p.meta_description, "h1": p.h1,
                "headings": [f"H{h.get('level')}: {h.get('text')}" for h in headings[:40] if isinstance(h, dict)],
                "content_excerpt": text[:6000]}
    return None


def _queries(db: Session, site: Site, url: str) -> list[dict]:
    pages = {url, page_key(url)}
    base = [GscRow.site_id == site.id, GscRow.dataset == "query_page", GscRow.page.in_(pages),
            GscRow.query.is_not(None), GscRow.impressions > 0]
    sources = {s for (s,) in db.execute(select(GscRow.source).where(*base).distinct())}
    if not sources:
        return []
    base.append(GscRow.source == ("api" if "api" in sources else "csv"))
    last = db.scalar(select(func.max(GscRow.day)).where(*base))
    if last:
        base.append(GscRow.day >= last - timedelta(days=QUERY_DAYS - 1))
    weighted = func.sum(case((GscRow.position.is_not(None), GscRow.position * GscRow.impressions), else_=0))
    weight = func.sum(case((GscRow.position.is_not(None), GscRow.impressions), else_=0))
    rows = db.execute(select(GscRow.query, func.sum(GscRow.impressions), func.sum(GscRow.clicks), weighted, weight)
                      .where(*base).group_by(GscRow.query)
                      .order_by(func.sum(GscRow.impressions).desc()).limit(MAX_QUERIES)).all()
    out = []
    for query, impressions, clicks, wp, wi in rows:
        signals = assess(query, site.business_profile)
        out.append({"query": query, "impressions": round(impressions or 0), "clicks": round(clicks or 0),
                    "avg_position": round(wp / wi, 1) if wi else None, "intent": signals["intent"],
                    "local": signals["local"]})
    return out


def build_context(db: Session, site: Site, crawl: Crawl | None, work_item_id: int | None) -> dict:
    work = db.scalar(select(SeoWorkItem).where(SeoWorkItem.id == (work_item_id or 0), SeoWorkItem.site_id == site.id,
                                               SeoWorkItem.kind == "content"))
    if work is None:
        raise HTTPException(404, "Content-Vorgang nicht gefunden")
    if not work.target_url:
        raise HTTPException(422, "Der Vorgang hat keine Ziel-URL")
    proposal = db.scalar(select(SeoContentProposal).where(SeoContentProposal.work_item_id == work.id))
    if proposal is not None and proposal.status != "draft":
        raise HTTPException(409, "Nur ein Entwurf in Bearbeitung kann einen KI-Vorschlag erhalten")
    page = _page(db, crawl, work.target_url)
    queries = _queries(db, site, work.target_url)
    if page is None and not queries:
        raise HTTPException(422, "Für diese Ziel-URL gibt es weder Crawl-Text noch GSC-Suchanfragen")
    return {"task": {"title": work.title, "notes": work.notes[:3000], "target_url": work.target_url},
            "search_queries": queries,
            "current_page": page or "Seite nicht im letzten Crawl gefunden",
            "editor_original_text": (proposal.original_text[:4000] if proposal else ""),
            "query_period_days": QUERY_DAYS}
