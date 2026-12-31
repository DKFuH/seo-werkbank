"""Read-only GSC -> page-specific editorial opportunities."""
from __future__ import annotations

from datetime import timedelta
from typing import Literal

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy import case, func, select
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import GscRow, Page, SeoWorkItem, User
from ..security.auth import current_user, get_site_for
from ..services.content_refresh import build_refresh_pages, page_key
from .content_gap import own_site_url
from .deps import latest_crawl

router = APIRouter(tags=["content-refresh"])


@router.get("/sites/{site_id}/content-refresh")
def content_refresh(site_id: int, days: int = Query(28, ge=7, le=180),
                    min_impressions: int = Query(20, ge=1, le=100000),
                    limit: int = Query(50, ge=1, le=100),
                    sort: Literal["business", "potential"] = "business",
                    user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    site = get_site_for(db, user, site_id)
    return content_refresh_for_site(db, site, days=days, min_impressions=min_impressions, limit=limit, sort=sort)


def content_refresh_for_site(db: Session, site, *, days: int = 28, min_impressions: int = 20,
                             limit: int = 50, sort: str = "business") -> dict:
    """Shared, read-only refresh calculation for one authorized site."""
    base = [GscRow.site_id == site.id, GscRow.dataset == "query_page"]
    paired = [*base, GscRow.page.is_not(None), GscRow.query.is_not(None), GscRow.impressions > 0]
    # Prefer API pairs if available. NEVER add API and CSV copies together.
    sources = db.execute(select(GscRow.source, func.count()).where(*paired).group_by(GscRow.source)).all()
    found = {name: count for name, count in sources}
    source = "api" if found.get("api") else "csv" if found.get("csv") else None
    unpaired = db.scalar(select(func.count()).select_from(GscRow).where(*base,
        (GscRow.page.is_(None) | GscRow.query.is_(None)))) or 0
    if not source:
        return {"has_data": False, "reason": "GSC-Daten mit Suchanfrage UND URL benötigt. "
                "Einzelne Suchanfragen- oder Seiten-Exporte erlauben keine Zuordnung.", "unpaired_rows": unpaired,
                "pages": [], "total_pages": 0}

    source_pairs = [*paired, GscRow.source == source]
    last_day = db.scalar(select(func.max(GscRow.day)).where(*source_pairs))
    if last_day:
        first_day = last_day - timedelta(days=days - 1)
        source_pairs.append(GscRow.day.between(first_day, last_day))
    else:
        first_day = None
        source_pairs.append(GscRow.day.is_(None))

    weighted_position = func.sum(case((GscRow.position.is_not(None), GscRow.position * GscRow.impressions), else_=0))
    position_weight = func.sum(case((GscRow.position.is_not(None), GscRow.impressions), else_=0))
    rows = db.execute(select(GscRow.page, GscRow.query, func.sum(GscRow.clicks),
                             func.sum(GscRow.impressions), weighted_position, position_weight)
                      .where(*source_pairs).group_by(GscRow.page, GscRow.query)
                      .order_by(func.sum(GscRow.impressions).desc()).limit(10001)).all()
    clipped = len(rows) > 10000
    pairs = [{"page": page, "query": query, "clicks": clicks, "impressions": impressions,
              "position": weighted / weight if weight else None}
             for page, query, clicks, impressions, weighted, weight in rows[:10000]]

    crawl = latest_crawl(db, site.id)
    wanted = {page_key(r["page"]) for r in pairs}
    crawled: dict[str, dict] = {}
    if crawl:
        for p in db.scalars(select(Page).where(Page.crawl_id == crawl.id, Page.indexable.is_(True)).limit(10001)):
            key = page_key(p.url)
            if key in wanted:
                crawled[key] = {"title": p.title, "headings": (p.data or {}).get("headings", []), "text": p.text or ""}

    result = build_refresh_pages(pairs, crawled, min_impressions=min_impressions, limit=limit,
                                 profile=site.business_profile, sort=sort)
    result.update(has_data=True, source=source, start_date=first_day.isoformat() if first_day else None,
                  end_date=last_day.isoformat() if last_day else None, days=days, unpaired_rows=unpaired,
                  truncated=clipped, crawl_id=crawl.id if crawl else None,
                  notes=["Keine Zuordnung für GSC-Zeilen ohne gleichzeitige Suchanfrage und URL."
                         ] if unpaired else [])
    if clipped:
        result["notes"].append("Auf die 10.000 Query-URL-Paare mit den meisten Impressionen begrenzt.")
    if not last_day:
        result["notes"].append("CSV ohne Datum: Zeitraum ist nicht bekannt; Filter 'Tage' hat keine Wirkung.")
    if source == "api" and found.get("csv"):
        result["notes"].append("CSV-Duplikate nicht addiert; nur API-Daten ausgewertet.")
    return result


class RefreshQueryIn(BaseModel):
    query: str = Field(min_length=1, max_length=700)
    impressions: int = Field(0, ge=0)
    position: float | None = Field(None, ge=0, le=1000)
    signals: list[str] = Field(default_factory=list, max_length=12)


class WorkFromRefresh(BaseModel):
    page_url: str = Field(min_length=8, max_length=2048)
    queries: list[RefreshQueryIn] = Field(min_length=1, max_length=10)


@router.post("/sites/{site_id}/content-refresh/work", status_code=201)
def save_refresh_work(site_id: int, body: WorkFromRefresh, user: User = Depends(current_user),
                      db: Session = Depends(get_db)) -> dict:
    """Turn a refresh finding into a planned content task. Nothing is written or published."""
    site = get_site_for(db, user, site_id)
    target_url = own_site_url(site, body.page_url)
    lines = []
    for q in body.queries:
        measured = f"{q.impressions} Impr." + (f", Ø Pos. {q.position:.1f}" if q.position is not None else "")
        extra = f"; Signale: {', '.join(s[:60] for s in q.signals)}" if q.signals else ""
        lines.append(f"- {q.query[:200]} ({measured}{extra})")
    item = SeoWorkItem(
        site_id=site.id, kind="content", status="planned",
        title=("Content-Refresh: " + (body.queries[0].query))[:300], target_url=target_url,
        notes="Herkunft: Content-Refresh. Suchanfragen dieser Seite (GSC, gemessen):\n" + "\n".join(lines) +
              "\nFragen hinter den Suchanfragen beantworten statt Begriffe einzufügen. "
              "Nach dem Veröffentlichen startet automatisch eine Messung nach 14, 28 und 56 Tagen.",
    )
    db.add(item)
    db.commit()
    db.refresh(item)
    return {"id": item.id, "status": item.status, "target_url": item.target_url, "remote_publication": False}
