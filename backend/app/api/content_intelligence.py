"""Read-only Content Intelligence on dated, paired GSC observations."""
from __future__ import annotations

from datetime import timedelta

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..db import get_db
from ..keywords.intent import normalize
from ..models import Crawl, GscRow, Page, User
from ..security.auth import current_user, get_site_for
from ..services import query_intents
from ..services.content_intelligence import cannibalisation, decay, trends
from ..services.topic_groups import MAX_TOPIC_PAGES, topic_groups
from .rank_gsc import _enrich_intent_page_review

router = APIRouter(tags=["content-intelligence"])


@router.get("/sites/{site_id}/content-intelligence")
def content_intelligence(
    site_id: int, days: int = Query(28, ge=7, le=90),
    limit: int = Query(60, ge=1, le=100),
    user: User = Depends(current_user), db: Session = Depends(get_db),
) -> dict:
    site = get_site_for(db, user, site_id)
    base = [
        GscRow.site_id == site.id, GscRow.dataset == "query_page",
        GscRow.day.is_not(None), GscRow.query.is_not(None), GscRow.page.is_not(None),
        GscRow.impressions > 0,
    ]
    available = {x for (x,) in db.execute(select(GscRow.source).where(*base).distinct())}
    source = "api" if "api" in available else "csv" if "csv" in available else None
    if source is None:
        return {"has_data": False, "reason": "Datierte GSC-Suchanfrage-URL-Paare erforderlich.",
                "decay": [], "cannibalisation": [], "trends": []}
    conditions = [*base, GscRow.source == source]
    end = db.scalar(select(func.max(GscRow.day)).where(*conditions))
    if not end:
        return {"has_data": False, "reason": "Datierte GSC-Daten erforderlich.",
                "decay": [], "cannibalisation": [], "trends": []}
    first = end - timedelta(days=2 * days - 1)
    split = end - timedelta(days=days - 1)
    fetched = list(db.scalars(select(GscRow).where(*conditions, GscRow.day.between(first, end))
                              .order_by(GscRow.impressions.desc()).limit(50001)))
    clipped = len(fetched) > 50000
    rows = [{"day": row.day, "query": row.query, "page": row.page,
             "clicks": row.clicks, "impressions": row.impressions,
             "position": row.position} for row in fetched[:50000]]
    overlaps = cannibalisation(rows, split, limit=limit)
    if overlaps:
        stored = query_intents.observations(db, site.id)
        review_rows = []
        for overlap in overlaps:
            key = normalize(overlap["query"])
            overlap["search_intent"] = query_intents.effective(key, site, stored.get(key, {}))
            for entry in overlap["urls"]:
                review_rows.append({"best_url": entry["url"], "impressions": entry["impressions"],
                                    "search_intent": overlap["search_intent"], "entry": entry})
        _enrich_intent_page_review(db, site.id, review_rows, "all")
        for item in review_rows:
            item["entry"]["intent_page_review"] = item["intent_page_review"]
    return {
        "has_data": True, "source": source, "start_date": first.isoformat(),
        "split_date": split.isoformat(), "end_date": end.isoformat(),
        "days_per_window": days, "truncated": clipped, "observations": len(rows),
        "decay": decay(rows, split, limit=limit),
        "cannibalisation": overlaps,
        "trends": trends(rows, split, limit=limit),
        "notes": [
            "Zeitfenster gleich lang, jedoch nicht saisonbereinigt. Ursachen sind Hypothesen.",
            "GSC liefert nur einen Teil aller Queries; Query-URL-Metriken können gegenüber Query-Metriken abweichen.",
            "URL-Wechsel und mehrere Landingpages sind kein Beweis einer schädlichen Kannibalisierung.",
            "GSC-Query-URL-Paare werden nach Datenquelle getrennt, API hat Vorrang vor CSV.",
        ] + (["Wegen 50.000 Zeilenlimit gekürzt; Interpretationen können verzerrt sein."] if clipped else [])
          + (["Zusätzliche CSV-Daten nicht doppelt addiert."] if source == "api" and "csv" in available else []),
    }


@router.get("/sites/{site_id}/content-intelligence/topics")
def content_topic_groups(site_id: int, limit: int = Query(30, ge=1, le=100),
                         user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    site = get_site_for(db, user, site_id)
    crawl = db.scalar(select(Crawl).where(Crawl.site_id == site.id, Crawl.competitor_id.is_(None),
                      Crawl.status == "completed").order_by(Crawl.id.desc()).limit(1))
    if crawl is None:
        return {"has_data": False, "reason": "Eigenen Crawl zuerst abschließen.", "groups": []}
    conditions = (Page.crawl_id == crawl.id, Page.indexable.is_(True),
                  Page.is_html.is_(True), Page.status_code == 200)
    total = db.scalar(select(func.count()).select_from(Page).where(*conditions)) or 0
    cols = (Page.url, Page.title, Page.h1, Page.inlinks, Page.pagerank)
    pages = [dict(row._mapping) for row in db.execute(select(*cols).where(*conditions)
             .order_by(Page.url, Page.id).limit(MAX_TOPIC_PAGES))]
    return {"has_data": True, "crawl_id": crawl.id, "crawl_date": crawl.finished_at.isoformat() if crawl.finished_at else None,
            "eligible_rows": total, "truncated": total > MAX_TOPIC_PAGES, **topic_groups(pages, limit),
            "method": "Wiederkehrende Wortpaare aus einzelnen Titeln und H1. "
                      "Seitengruppen sind lexikalische Kandidaten, keine nachgewiesenen Themencluster. "
                      "Die erste URL nach internem PageRank/Inlinks ist ein Prüfhinweis, keine bestätigte Pillar-Page."}
