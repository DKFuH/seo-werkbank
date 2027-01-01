"""Provider-separated search performance over saved evidence."""
from __future__ import annotations

from datetime import date, timedelta
from math import isfinite
from typing import Literal
from urllib.parse import urlsplit

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, aliased

from ..db import get_db
from ..integrations.bing import parse_ms_date
from ..models import GscRow, SearchProviderRow, SearchProviderSnapshot, User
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


def _preferred_google_source():
    api_row = aliased(GscRow)
    api_on_day = select(api_row.id).where(api_row.site_id == GscRow.site_id, api_row.dataset == GscRow.dataset,
                                          api_row.day == GscRow.day, api_row.source == "api").correlate(GscRow).exists()
    return or_(GscRow.source != "csv", ~api_on_day)


def _google(db: Session, site_id: int, start: date | None, end: date | None) -> dict:
    scope = (GscRow.site_id == site_id, GscRow.dataset == "query_page", GscRow.day.is_not(None), _preferred_google_source())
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
            "source": "Gespeicherte Search-Console-Query-/URL-Daten; API vor CSV pro Tag", "period": "Tagesbeobachtungen"}


def _history_scope(site_id: int, dimension: str) -> tuple:
    return (SearchProviderRow.site_id == site_id, SearchProviderRow.provider == "bing", SearchProviderRow.dimension == dimension)


def _bing_history(db: Session, site_id: int, start: date | None, end: date | None) -> dict | None:
    scope = (*_history_scope(site_id, "total"), SearchProviderRow.granularity == "day")
    available_from, available_to, imported = db.execute(select(
        func.min(SearchProviderRow.period_start), func.max(SearchProviderRow.period_start),
        func.max(SearchProviderRow.imported_at)).where(*scope)).one()
    if available_to is None:
        return None
    to_date = min(end or available_to, available_to)
    from_date = max(start or to_date - timedelta(days=365), available_from)
    rows = db.scalars(select(SearchProviderRow).where(*scope, SearchProviderRow.period_start.between(from_date, to_date))
                      .order_by(SearchProviderRow.period_start))
    return {
        "series": [_point(r.period_start.isoformat(), r.clicks, r.impressions) for r in rows],
        "available_from": available_from, "available_to": available_to, "snapshot_id": None,
        "snapshot_at": imported, "conflicting_dates": 0,
        "source": "Gespeicherte Bing-Historie (alle importierten Traffic-Snapshots)", "period": "Originale Tageswerte des Anbieters",
    }


def _bing(db: Session, site_id: int, start: date | None, end: date | None) -> dict:
    history = _bing_history(db, site_id, start, end)
    if history is not None:
        return history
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
    scope = [GscRow.site_id == site_id, GscRow.dataset == "query_page", GscRow.day.is_not(None),
             entity.is_not(None), entity != "", _preferred_google_source()]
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
    entries = [(key, day, *value) for (key, day), value in buckets.items() if (key, day) not in conflicting]
    return _aggregate_bing(entries, limit), len(conflicting)


def _bing_history_dimensions(db: Session, site_id: int, dimension: str, start: date | None, end: date | None,
                             term: str, limit: int) -> list | None:
    scope = list(_history_scope(site_id, dimension))
    if db.scalar(select(SearchProviderRow.id).where(*scope).limit(1)) is None:
        return None
    if start:
        scope.append(SearchProviderRow.period_start >= start)
    if end:
        scope.append(SearchProviderRow.period_start <= end)
    if term:
        scope.append(SearchProviderRow.key.icontains(term, autoescape=True))
    rows = db.execute(select(SearchProviderRow.key, SearchProviderRow.period_start, SearchProviderRow.clicks,
                             SearchProviderRow.impressions, SearchProviderRow.position).where(*scope).limit(200_000))
    return _aggregate_bing([tuple(row) for row in rows], limit)


def _aggregate_bing(entries: list[tuple], limit: int) -> list:
    """Sum weekly Bing values per key. Position is impression-weighted within Bing only."""
    grouped = {}
    for key, day, *value in entries:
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
    return items[:limit + 1]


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
    google = [] if export_provider == "bing" else _google_dimensions(db, site_id, dimension, start, end, term, limit)
    snapshot, bing, conflicts, source = None, [], 0, "history"
    if export_provider != "google":
        history = _bing_history_dimensions(db, site_id, dimension, start, end, term, limit)
        if history is not None:
            bing = history
        else:
            source = "snapshot"
            snapshot = _latest_snapshot(db, site_id, "queries" if dimension == "query" else "pages")
            if snapshot:
                bing, conflicts = _bing_dimensions(snapshot, dimension, start, end, term, limit)
    if export_provider:
        rows = google if export_provider == "google" else bing
        columns = ["provider", "key", "from", "to", "clicks", "impressions", "ctr", "position"]
        report = to_csv([{**row, "provider": export_provider} for row in rows[:limit]], columns)
        return download(report, f"search-performance-{export_provider}-{dimension}.csv", "text/csv")
    return {
        "dimension": dimension,
        "google": {"items": google[:limit], "truncated": len(google) > limit},
        "bing": {"items": bing[:limit], "truncated": len(bing) > limit, "conflicts": conflicts,
                 "snapshot_at": snapshot.created_at if snapshot else None, "source": source, "granularity": "week"},
    }


def _google_days(db: Session, site_id: int, start: date, end: date) -> dict[date, tuple[float | None, float | None]]:
    rows = db.execute(select(GscRow.day, func.sum(GscRow.clicks), func.sum(GscRow.impressions)).where(
        GscRow.site_id == site_id, GscRow.dataset == "query_page", GscRow.day.between(start, end),
        _preferred_google_source()).group_by(GscRow.day))
    return {day: (_number(c), _number(i)) for day, c, i in rows}


def _bing_days(db: Session, site_id: int, start: date, end: date) -> dict[date, tuple[float | None, float | None]]:
    rows = db.execute(select(SearchProviderRow.period_start, SearchProviderRow.clicks, SearchProviderRow.impressions).where(
        *_history_scope(site_id, "total"), SearchProviderRow.granularity == "day",
        SearchProviderRow.period_start.between(start, end)))
    return {day: (c, i) for day, c, i in rows}


def combine(google: dict[date, tuple], bing: dict[date, tuple]) -> dict:
    """Sum clicks and impressions only over days both providers cover with complete values.

    No position: Google and Bing positions are not comparable and are never averaged across providers.
    """
    def complete(days: dict) -> set:
        return {d for d, (c, i) in days.items() if c is not None and i is not None}

    google_days, bing_days = complete(google), complete(bing)
    common = sorted(google_days & bing_days)
    base = {"position": None, "google_days": len(google_days), "bing_days": len(bing_days),
            "note": "Summe zweier Anbieter; Google-API hat pro Tag Vorrang vor CSV. Keine eindeutigen Besucher, keine Marktanteile, keine gemeinsame Position."}
    if not common:
        if not google_days or not bing_days:
            reason = "Für mindestens einen Anbieter fehlen Tageswerte im Zeitraum."
        else:
            reason = "Die Zeiträume von Google und Bing überschneiden sich nicht."
        return {**base, "reason": reason, "from": None, "to": None, "days": 0, "series": [],
                "google": None, "bing": None, "total": None}
    series = []
    for day in common:
        clicks, impressions = google[day][0] + bing[day][0], google[day][1] + bing[day][1]
        series.append({"date": day.isoformat(), "clicks": clicks, "impressions": impressions,
                       "google_clicks": google[day][0], "bing_clicks": bing[day][0]})

    def totals(days: dict) -> dict:
        clicks, impressions = sum(days[d][0] for d in common), sum(days[d][1] for d in common)
        return {"clicks": clicks, "impressions": impressions}

    g, b = totals(google), totals(bing)
    clicks, impressions = g["clicks"] + b["clicks"], g["impressions"] + b["impressions"]
    gaps = (common[-1] - common[0]).days + 1 - len(common)
    return {**base, "reason": None, "from": common[0], "to": common[-1], "days": len(common), "missing_days": gaps,
            "series": series, "google": g, "bing": b,
            "total": {"clicks": clicks, "impressions": impressions,
                      "ctr": clicks / impressions if impressions and clicks <= impressions else None}}


@router.get("/sites/{site_id}/search-performance/combined")
def search_combined(site_id: int, start: date | None = None, end: date | None = None,
                    user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    """Google + Bing clicks and impressions over the days both cover. Bing weekly query/page values are not used."""
    get_site_for(db, user, site_id)
    end = _validated_end(start, end) or date.today()
    start = start or end - timedelta(days=89)
    return combine(_google_days(db, site_id, start, end), _bing_days(db, site_id, start, end))


@router.get("/search-capabilities")
def search_capabilities(user: User = Depends(current_user)) -> dict:
    from ..services.search_capabilities import STATUSES, matrix

    return {"statuses": list(STATUSES), "items": matrix()}


@router.get("/sites/{site_id}/search-performance/coverage")
def search_coverage(site_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    """Stored history per provider: first and last period, granularity, rows and last import or error."""
    from ..models import Monitor
    from ..services import bing_history

    site = get_site_for(db, user, site_id)
    google = []
    for dataset, lo, hi, count in db.execute(select(
            GscRow.dataset, func.min(GscRow.day), func.max(GscRow.day), func.count())
            .where(GscRow.site_id == site.id).group_by(GscRow.dataset)):
        google.append({"dimension": dataset, "granularity": "day", "from": lo, "to": hi, "rows": count})

    def monitor_of(kind: str) -> Monitor | None:
        return db.scalar(select(Monitor).where(Monitor.site_id == site.id, Monitor.kind == kind).order_by(Monitor.id).limit(1))

    monitor, gsc_monitor = monitor_of("bing"), monitor_of("gsc")
    state = (monitor.state or {}) if monitor else {}
    return {
        "google": {"items": google, "last_run": gsc_monitor.last_run if gsc_monitor else None,
                   "last_status": gsc_monitor.last_status if gsc_monitor else None,
                   "scheduled": bool(gsc_monitor and gsc_monitor.enabled)},
        "bing": {"items": bing_history.coverage(db, site.id), "pending_snapshots": bing_history.pending_snapshots(db, site.id),
                 "last_attempt_at": state.get("last_attempt_at"),
                 "last_success_at": state.get("last_success_at"), "last_error": state.get("last_error"),
                 "scheduled": bool(monitor and monitor.enabled)},
    }
