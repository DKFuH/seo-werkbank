"""Site keyword inventory, intent storage and optional paid provider."""
from __future__ import annotations

import hashlib
from datetime import timedelta

import httpx
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..keywords.intent import classify, map_dataforseo, normalize
from ..models import GscRow, Keyword, QueryIntent, SearchProviderRow, Site, utcnow
from . import external_intelligence as ext

DATAFORSEO_URL = "https://api.dataforseo.com/v3/dataforseo_labs/google/search_intent/live"


def inventory(db: Session, site_id: int) -> dict[str, set[str]]:
    result: dict[str, set[str]] = {}
    sources = (
        ("keyword", select(Keyword.keyword).where(Keyword.site_id == site_id)),
        ("google", select(GscRow.query).where(GscRow.site_id == site_id, GscRow.query.is_not(None)).distinct()),
        ("bing", select(SearchProviderRow.key).where(SearchProviderRow.site_id == site_id,
                    SearchProviderRow.provider == "bing", SearchProviderRow.dimension == "query").distinct()),
    )
    for source, stmt in sources:
        for text in db.scalars(stmt):
            key = normalize(text)
            if key and len(key) <= 700:
                result.setdefault(key, set()).add(source)
    return result


def observations(db: Session, site_id: int) -> dict[str, dict[str, QueryIntent]]:
    result: dict[str, dict[str, QueryIntent]] = {}
    for row in db.scalars(select(QueryIntent).where(QueryIntent.site_id == site_id)):
        result.setdefault(row.query_key, {})[row.provider] = row
    return result


def serialized(row: QueryIntent) -> dict:
    return {**row.result, "provider": row.provider, "updated_at": row.updated_at.isoformat() + "Z"}


def effective(key: str, site: Site, saved: dict[str, QueryIntent], provider: str = "builtin") -> dict:
    row = saved.get("manual") or saved.get(provider)
    if row:
        return serialized(row)
    if provider == "dataforseo":
        return {"intent": "unknown", "secondary": [], "provider": "dataforseo", "method": "not_requested",
                "confidence": None, "confidence_kind": None, "local": None, "own_brand": None}
    return {**classify(key, site.business_profile), "provider": "builtin", "updated_at": None}


def save(db: Session, site_id: int, key: str, provider: str, result: dict) -> None:
    digest = hashlib.sha256(key.encode()).hexdigest()
    stmt = select(QueryIntent).where(QueryIntent.site_id == site_id, QueryIntent.query_hash == digest,
                                     QueryIntent.provider == provider)
    current = db.scalar(stmt)
    if current is None:
        try:
            with db.begin_nested():
                db.add(QueryIntent(site_id=site_id, query_key=key, query_hash=digest, provider=provider, result=result))
                db.flush()
            return
        except IntegrityError:
            current = db.scalar(stmt)
            if current is None:
                raise
    current.result = result
    current.updated_at = utcnow()


def uncached(keys: list[str], stored: dict, provider: str, refresh_days: int, force: bool) -> list[str]:
    cutoff = utcnow() - timedelta(days=refresh_days)
    return [key for key in keys if force or provider not in stored.get(key, {})
            or stored[key][provider].updated_at < cutoff]


async def dataforseo(db: Session, site: Site, user_id: int, keys: list[str]) -> dict:
    cfg = ext.config(db, "dataforseo", user_id, site.id)
    if not cfg.get("login") or not cfg.get("password"):
        raise ValueError("DataForSEO ist für diese Website nicht eingerichtet")
    async with httpx.AsyncClient(timeout=45) as client:
        response = await client.post(DATAFORSEO_URL, auth=(cfg["login"], cfg["password"]), json=[{"keywords": keys}])
        if response.status_code != 200:
            raise ValueError(f"DataForSEO: HTTP {response.status_code}")
        return map_dataforseo(response.json(), keys, site.business_profile)
