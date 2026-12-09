"""Normalized Bing history built from immutable snapshots.

Snapshots stay untouched. Their rows are written to ``search_provider_rows`` keyed by site, dimension,
granularity, key and the period start Bing reported, so importing the same or an overlapping snapshot again
updates rows instead of duplicating them. Bing traffic is reported per day; query and page statistics are
weekly values and are stored as weeks, never split into days. Missing values stay NULL.
"""
from __future__ import annotations

import hashlib
import json
from collections.abc import Iterable
from dataclasses import asdict, dataclass
from datetime import date, timedelta
from math import isfinite
from urllib.parse import urlsplit

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..integrations import bing
from ..models import SearchProviderRow, SearchProviderSnapshot, Site, utcnow

PROVIDER = "bing"
# operation -> (dimension, granularity)
OPERATIONS: dict[str, tuple[str, str]] = {"traffic": ("total", "day"), "queries": ("query", "week"), "pages": ("page", "week")}
SNAPSHOT_LIMIT_BYTES = 2_000_000


@dataclass
class ImportStats:
    inserted: int = 0
    updated: int = 0
    unchanged: int = 0
    skipped_older: int = 0  # an existing row already came from a newer snapshot
    conflicts: int = 0  # one snapshot reported different values for the same key and period
    invalid: int = 0

    def add(self, other: ImportStats) -> None:
        for name, value in asdict(other).items():
            setattr(self, name, getattr(self, name) + value)

    def as_dict(self) -> dict:
        return asdict(self)


def number(value: object) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    try:
        return float(value) if isfinite(value) and 0 <= value <= 9_007_199_254_740_991 else None
    except OverflowError:
        return None


def key_hash(key: str) -> str:
    return hashlib.sha256(key.encode("utf-8")).hexdigest()


def _valid_page(key: str) -> bool:
    try:
        url = urlsplit(key)
    except ValueError:
        return False
    return url.scheme in {"http", "https"} and bool(url.hostname) and url.username is None


def normalize(snapshot: SearchProviderSnapshot) -> tuple[list[dict], int, int]:
    """Rows of one snapshot as normalized dicts, plus counts of conflicting and invalid entries."""
    if snapshot.operation not in OPERATIONS:
        return [], 0, 0
    dimension, granularity = OPERATIONS[snapshot.operation]
    raw = snapshot.payload.get("data") if isinstance(snapshot.payload, dict) else None
    rows: dict[tuple[str, date], dict] = {}
    conflicting: set[tuple[str, date]] = set()
    invalid = 0
    for item in raw if isinstance(raw, list) else ():
        if not isinstance(item, dict):
            invalid += 1
            continue
        try:
            start = date.fromisoformat(bing.parse_ms_date(item.get("Date")) or "")
        except (ValueError, OverflowError, OSError):
            invalid += 1
            continue
        key = ""
        if dimension != "total":
            key = item.get("Query") if dimension == "query" else (item.get("Query") or item.get("Page"))
            if not isinstance(key, str) or not key.strip() or len(key) > 2048 or (dimension == "page" and not _valid_page(key)):
                invalid += 1
                continue
            key = key.strip()
        row = {
            "dimension": dimension, "granularity": granularity, "key": key, "period_start": start,
            "period_end": start + timedelta(days=6 if granularity == "week" else 0),
            "clicks": number(item.get("Clicks")), "impressions": number(item.get("Impressions")),
            "position": number(item.get("AvgImpressionPosition")) if dimension != "total" else None,
        }
        marker = (key, start)
        if marker in rows and rows[marker] != row:
            conflicting.add(marker)
        rows[marker] = row
    clean = [row for marker, row in rows.items() if marker not in conflicting]
    return clean, len(conflicting), invalid


def import_snapshot(db: Session, snapshot: SearchProviderSnapshot) -> ImportStats:
    """Upsert one snapshot. A row from a newer snapshot is never overwritten by an older one."""
    stats = ImportStats()
    rows, stats.conflicts, stats.invalid = normalize(snapshot)
    if not rows:
        return stats
    dimension, granularity = OPERATIONS[snapshot.operation]
    starts = [row["period_start"] for row in rows]
    existing = {
        (row.key_hash, row.period_start): row
        for row in db.scalars(select(SearchProviderRow).where(
            SearchProviderRow.site_id == snapshot.site_id, SearchProviderRow.provider == PROVIDER,
            SearchProviderRow.dimension == dimension, SearchProviderRow.granularity == granularity,
            SearchProviderRow.period_start.between(min(starts), max(starts)),
        ))
    }
    now = utcnow()
    for row in rows:
        digest = key_hash(row["key"])
        current = existing.get((digest, row["period_start"]))
        values = {k: row[k] for k in ("period_end", "clicks", "impressions", "position")}
        if current is None:
            db.add(SearchProviderRow(site_id=snapshot.site_id, provider=PROVIDER, key_hash=digest, snapshot_id=snapshot.id,
                                     imported_at=now, **row))
            stats.inserted += 1
        elif current.snapshot_id is not None and current.snapshot_id > snapshot.id:
            stats.skipped_older += 1
        elif all(getattr(current, k) == v for k, v in values.items()):
            current.snapshot_id = snapshot.id
            stats.unchanged += 1
        else:
            for k, v in values.items():
                setattr(current, k, v)
            current.snapshot_id, current.imported_at = snapshot.id, now
            stats.updated += 1
    db.flush()
    return stats


def _snapshots(db: Session, site_id: int) -> Iterable[SearchProviderSnapshot]:
    return db.scalars(select(SearchProviderSnapshot).where(
        SearchProviderSnapshot.site_id == site_id, SearchProviderSnapshot.provider == PROVIDER,
        SearchProviderSnapshot.operation.in_(tuple(OPERATIONS)),
    ).order_by(SearchProviderSnapshot.id))


def rebuild(db: Session, site_id: int) -> dict:
    """Re-import every stored Bing snapshot of the site, oldest first. No API request."""
    total = ImportStats()
    count = 0
    for snapshot in _snapshots(db, site_id):
        total.add(import_snapshot(db, snapshot))
        count += 1
    db.commit()
    return {"snapshots": count, **total.as_dict()}


async def capture_snapshot(db: Session, site: Site, settings: dict, operation: str, *, property_url: str | None = None,
                           keyword: str | None = None, url: str | None = None) -> SearchProviderSnapshot:
    """Read one allowlisted Bing operation for the site and store it unchanged as a snapshot."""
    if property_url is None:
        property_url = bing.match_site([s for s in await bing.sites(settings) if s.get("verified")], site.url)
        if property_url is None:
            raise LookupError("Keine verifizierte Bing-Website gefunden.")
    payload = await bing.read_intelligence(settings, property_url, operation, keyword=keyword, url=url)
    if len(json.dumps(payload, ensure_ascii=False).encode("utf-8")) > SNAPSHOT_LIMIT_BYTES:
        raise OverflowError("Bing-Antwort zu groß für einen Snapshot.")
    snapshot = SearchProviderSnapshot(site_id=site.id, provider=PROVIDER, operation=operation, property_url=property_url,
                                      parameters={"keyword": keyword, "url": url}, payload=payload)
    db.add(snapshot)
    db.flush()
    return snapshot


async def sync(db: Session, site: Site, settings: dict) -> dict:
    """Capture traffic, query and page snapshots and import them. Stops at the first quota error."""
    property_url = bing.match_site([s for s in await bing.sites(settings) if s.get("verified")], site.url)
    if property_url is None:
        raise LookupError("Keine verifizierte Bing-Website gefunden.")
    total = ImportStats()
    captured: list[int] = []
    for operation in OPERATIONS:
        snapshot = await capture_snapshot(db, site, settings, operation, property_url=property_url)
        captured.append(snapshot.id)
        total.add(import_snapshot(db, snapshot))
        db.commit()
    return {"snapshot_ids": captured, **total.as_dict()}


def coverage(db: Session, site_id: int) -> list[dict]:
    """Stored Bing history per dimension: covered periods, granularity, row count and last import."""
    rows = db.execute(select(
        SearchProviderRow.dimension, SearchProviderRow.granularity, func.min(SearchProviderRow.period_start),
        func.max(SearchProviderRow.period_end), func.count(), func.max(SearchProviderRow.imported_at),
    ).where(SearchProviderRow.site_id == site_id, SearchProviderRow.provider == PROVIDER)
        .group_by(SearchProviderRow.dimension, SearchProviderRow.granularity)).all()
    return [{"dimension": d, "granularity": g, "from": lo, "to": hi, "rows": n, "last_import_at": at}
            for d, g, lo, hi, n, at in rows]


def pending_snapshots(db: Session, site_id: int) -> int:
    """Stored traffic/query/page snapshots newer than the last import (e.g. captured before migration 0019)."""
    latest = db.scalar(select(func.max(SearchProviderRow.snapshot_id)).where(
        SearchProviderRow.site_id == site_id, SearchProviderRow.provider == PROVIDER)) or 0
    return db.scalar(select(func.count()).select_from(SearchProviderSnapshot).where(
        SearchProviderSnapshot.site_id == site_id, SearchProviderSnapshot.provider == PROVIDER,
        SearchProviderSnapshot.operation.in_(tuple(OPERATIONS)), SearchProviderSnapshot.id > latest)) or 0
