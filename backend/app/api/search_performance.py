"""Provider-separated search performance over saved evidence."""
from __future__ import annotations

from datetime import date, timedelta
from math import isfinite
from typing import Literal
from urllib.parse import urlsplit

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..db import get_db
from ..integrations.bing import parse_ms_date
from ..models import GscRow, SearchProviderSnapshot, User
from ..reports.exports import to_csv
from ..security.auth import current_user, get_site_for
from .deps import download

router = APIRouter(tags=["search-performance"])


def _number(value: object) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    try:
        return float(value) if isfinite(value) and 0 <= value <= 9_007_199_254_740_991 else None
    except OverflowError:
        return None


def _metrics(clicks: float | None, impressions: float | None, position: float | None) -> dict:
    return {
        "clicks": clicks, "impressions": impressions, "position": position,
        "ctr": clicks / impressions if clicks is not None and impressions and clicks <= impressions else None,
    }


def _point(day: str, clicks: float | None, impressions: float | None, position: float | None = None) -> dict:
    return {"date": day, **_metrics(clicks, impressions, position)}


def _validated_end(start: date | None, end: date | None) -> date | None:
    if start and end and (end < start or (end - start).days > 365):
        raise HTTPException(422, "Wähle einen gültigen Zeitraum von höchstens 366 Tagen")
    if start and not end:
        return start + timedelta(days=min(365, date.max.toordinal() - start.toordinal()))
    return end


def _latest_snapshot(db: Session, site_id: int, operation: str) -> SearchProviderSnapshot | None:
    return db.scalar(select(SearchProviderSnapshot).where(
        SearchProviderSnapshot.site_id == site_id, SearchProviderSnapshot.provider == "bing",
        SearchProviderSnapshot.operation == operation,
    ).order_by(SearchProviderSnapshot.id.desc()).limit(1))


def _snapshot_entries(snapshot: SearchProviderSnapshot):
    raw = snapshot.payload.get("data") if isinstance(snapshot.payload, dict) else None
    for row in raw if isinstance(raw, list) else ():
        if not isinstance(row, dict):
            continue
        try:
            yield date.fromisoformat(parse_ms_date(row.get("Date")) or ""), row
        except (ValueError, OverflowError, OSError):
            continue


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
    snapshot = _latest_snapshot(db, site_id, "traffic")
    if snapshot is None:
        return {"source": "Gespeicherter Bing-Traffic-Snapshot", "series": [], "snapshot_id": None}
    points = {}
    conflicting = set()
    for day, row in _snapshot_entries(snapshot):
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
    end = _validated_end(start, end)
    google = _google(db, site_id, start, end)
    bing = _bing(db, site_id, start, end)
    return {
        "google": google, "bing": bing,
        "comparison_note": "Die Quellen haben unterschiedliche Abdeckung und Datumsgranularität. Fehlende Messwerte bleiben leer.",
    }


def _summary(key: str, clicks: float | None, impressions: float | None, position: float | None, start: date, end: date) -> dict:
    return {"key": key, "from": start, "to": end, **_metrics(clicks, impressions, position)}


def _google_dimensions(db: Session, site_id: int, dimension: str, start: date | None, end: date | None, term: str, limit: int) -> list:
    entity = GscRow.query if dimension == "query" else GscRow.page
    scope = [GscRow.site_id == site_id, GscRow.dataset == "query_page", GscRow.day.is_not(None), entity.is_not(None), entity != ""]
    latest = db.scalar(select(func.max(GscRow.day)).where(*scope))
    if latest is None:
        return []
    end = min(end or latest, latest)
    start = start or end - timedelta(days=min(end.toordinal() - 1, 89))
    scope.append(GscRow.day.between(start, end))
    if term:
        scope.append(entity.icontains(term, autoescape=True))
    clicks, impressions = func.sum(GscRow.clicks), func.sum(GscRow.impressions)
    position = func.sum(GscRow.position * GscRow.impressions) / func.nullif(
        func.sum(GscRow.impressions).filter(GscRow.position.is_not(None)), 0,
    )
    rows = db.execute(select(entity, clicks, impressions, position, func.min(GscRow.day), func.max(GscRow.day))
                      .where(*scope).group_by(entity).order_by(clicks.desc(), impressions.desc(), entity).limit(limit + 1))
    return [_summary(key, _number(c), _number(i), _number(p), lo, hi) for key, c, i, p, lo, hi in rows]


def _bing_dimensions(snapshot: SearchProviderSnapshot, dimension: str, start: date | None, end: date | None,
                    term: str, limit: int) -> tuple[list, int]:
    buckets = {}
    conflicting = set()
    for day, row in _snapshot_entries(snapshot):
        if (start and day < start) or (end and day > end):
            continue
        key = row.get("Query") or (row.get("Page") if dimension == "page" else None)
        if not isinstance(key, str) or not key or len(key) > 2048 or (term and term.casefold() not in key.casefold()):
            continue
        if dimension == "page":
            try:
                url = urlsplit(key)
                if url.scheme not in {"http", "https"} or not url.hostname or url.username is not None:
                    continue
            except ValueError:
                continue
        value = (_number(row.get("Clicks")), _number(row.get("Impressions")), _number(row.get("AvgImpressionPosition")))
        marker = (key, day)
        if marker in buckets and value != buckets[marker]:
            conflicting.add(marker)
        buckets[marker] = value
    grouped = {}
    for marker, value in buckets.items():
        if marker not in conflicting:
            key, day = marker
            grouped.setdefault(key, []).append((day, *value))
    items = []
    for key, rows in grouped.items():
        clicks = sum(row[1] for row in rows) if all(row[1] is not None for row in rows) else None
        impressions = sum(row[2] for row in rows) if all(row[2] is not None for row in rows) else None
        weighted = [(row[2], row[3]) for row in rows if row[2] and row[3] is not None]
        weight = sum(i for i, _ in weighted)
        position = sum(i * p for i, p in weighted) / weight if weight else None
        items.append(_summary(key, clicks, impressions, position, min(row[0] for row in rows), max(row[0] for row in rows)))
    items.sort(key=lambda row: (-(row["clicks"] if row["clicks"] is not None else -1), -(row["impressions"] or 0), row["key"]))
    return items[:limit + 1], len(conflicting)


@router.get("/sites/{site_id}/search-performance/dimensions", response_model=None)
def search_dimensions(
    site_id: int,
    dimension: Literal["query", "page"] = "query",
    start: date | None = None, end: date | None = None,
    q: str = Query("", max_length=200), limit: int = Query(100, ge=1, le=250),
    export_provider: Literal["google", "bing"] | None = None,
    user: User = Depends(current_user), db: Session = Depends(get_db),
) -> Response | dict:
    get_site_for(db, user, site_id)
    end = _validated_end(start, end)
    term = q.strip()
    snapshot = _latest_snapshot(db, site_id, "queries" if dimension == "query" else "pages")
    google = [] if export_provider == "bing" else _google_dimensions(db, site_id, dimension, start, end, term, limit)
    bing, conflicts = _bing_dimensions(snapshot, dimension, start, end, term, limit) if snapshot and export_provider != "google" else ([], 0)
    if export_provider:
        rows = google if export_provider == "google" else bing
        columns = ["provider", "key", "from", "to", "clicks", "impressions", "ctr", "position"]
        report = to_csv([{**row, "provider": export_provider} for row in rows[:limit]], columns)
        return download(report, f"search-performance-{export_provider}-{dimension}.csv", "text/csv")
    return {
        "dimension": dimension,
        "google": {"items": google[:limit], "truncated": len(google) > limit},
        "bing": {"items": bing[:limit], "truncated": len(bing) > limit, "conflicts": conflicts,
                 "snapshot_at": snapshot.created_at if snapshot else None},
    }
