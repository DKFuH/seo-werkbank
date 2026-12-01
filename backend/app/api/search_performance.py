"""Provider-separated search performance over saved evidence."""
from __future__ import annotations

from datetime import date, timedelta
from math import isfinite

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..db import get_db
from ..integrations.bing import parse_ms_date
from ..models import GscRow, SearchProviderSnapshot, User
from ..security.auth import current_user, get_site_for

router = APIRouter(tags=["search-performance"])


def _number(value: object) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    try:
        return float(value) if isfinite(value) and value >= 0 else None
    except OverflowError:
        return None


def _point(day: str, clicks: float | None, impressions: float | None, position: float | None = None) -> dict:
    return {
        "date": day, "clicks": clicks, "impressions": impressions, "position": position,
        "ctr": clicks / impressions if clicks is not None and impressions and clicks <= impressions else None,
    }


def _google(db: Session, site_id: int, start: date | None, end: date | None) -> dict:
    scope = (GscRow.site_id == site_id, GscRow.dataset == "query_page", GscRow.day.is_not(None))
    available_start, available_end = db.execute(select(func.min(GscRow.day), func.max(GscRow.day)).where(*scope)).one()
    series = []
    if available_end is not None:
        to_date = min(end or available_end, available_end)
        default_start = to_date - timedelta(days=min(to_date.toordinal() - 1, 89))
        from_date = max(start or default_start, available_start)
        rows = db.execute(select(
            GscRow.day, func.sum(GscRow.clicks), func.sum(GscRow.impressions),
            func.sum(GscRow.position * GscRow.impressions)
            / func.nullif(func.sum(GscRow.impressions).filter(GscRow.position.is_not(None)), 0),
        ).where(*scope, GscRow.day.between(from_date, to_date)).group_by(GscRow.day).order_by(GscRow.day))
        series = [_point(day.isoformat(), _number(clicks), _number(impressions), _number(position))
                  for day, clicks, impressions, position in rows]
    return {"series": series, "available_from": available_start, "available_to": available_end,
            "source": "Gespeicherte Search-Console-Query-/URL-Daten", "period": "Tagesbeobachtungen"}


def _bing(db: Session, site_id: int, start: date | None, end: date | None) -> dict:
    snapshot = db.scalar(select(SearchProviderSnapshot).where(
        SearchProviderSnapshot.site_id == site_id, SearchProviderSnapshot.provider == "bing",
        SearchProviderSnapshot.operation == "traffic",
    ).order_by(SearchProviderSnapshot.id.desc()).limit(1))
    if snapshot is None:
        return {"source": "Gespeicherter Bing-Traffic-Snapshot", "series": [], "snapshot_id": None}
    points = {}
    conflicting = set()
    raw = snapshot.payload.get("data") if isinstance(snapshot.payload, dict) else None
    for row in raw if isinstance(raw, list) else ():
        if not isinstance(row, dict):
            continue
        try:
            day = date.fromisoformat(parse_ms_date(row.get("Date")) or "")
        except (ValueError, OverflowError, OSError):
            continue
        point = _point(day.isoformat(), _number(row.get("Clicks")), _number(row.get("Impressions")))
        if day in points and point != points[day]:
            conflicting.add(day)
        points[day] = point
    series = [point for day, point in sorted(points.items(), reverse=True)
              if day not in conflicting and (start is None or day >= start) and (end is None or day <= end)][:366]
    return {
        "series": list(reversed(series)), "available_from": min(points, default=None), "available_to": max(points, default=None),
        "snapshot_id": snapshot.id, "snapshot_at": snapshot.created_at, "conflicting_dates": len(conflicting),
        "source": "Gespeicherter Bing-Traffic-Snapshot", "period": "Originale Datumsmarken des Anbieters",
    }


@router.get("/sites/{site_id}/search-performance")
def search_performance(
    site_id: int, start: date | None = None, end: date | None = None,
    user: User = Depends(current_user), db: Session = Depends(get_db),
) -> dict:
    get_site_for(db, user, site_id)
    if start and end and (end < start or (end - start).days > 365):
        raise HTTPException(422, "Wähle einen gültigen Zeitraum von höchstens 366 Tagen")
    if start and not end:
        end = start + timedelta(days=min(365, date.max.toordinal() - start.toordinal()))
    google = _google(db, site_id, start, end)
    bing = _bing(db, site_id, start, end)
    return {
        "google": google, "bing": bing,
        "comparison_note": "Die Quellen haben unterschiedliche Abdeckung und Datumsgranularität. Fehlende Messwerte bleiben leer.",
    }
