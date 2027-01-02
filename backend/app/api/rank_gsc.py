"""Keyword portfolio from Search Console: tracked target keywords, all GSC queries, keyword detail and change journal."""
from __future__ import annotations

from datetime import date
from typing import Literal

import httpx
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from ..audit.intent_page_review import intent_page_review
from ..audit.page_types import apply_page_type_override, suggest_page_type
from ..db import get_db
from ..keywords import intent as intent_rules
from ..keywords import research
from ..models import Crawl, Keyword, KeywordNote, Page, PageTypeOverride, QueryIntent, User
from ..security.auth import current_user, get_site_for
from ..services import external_intelligence as ext
from ..services import query_intents as qi
from ..services import rank_portfolio as rp

router = APIRouter(tags=["keyword-portfolio"])
ALLOWED_DAYS = (7, 28, 90, 180, 365)
Device = Literal["all", "desktop", "mobile", "tablet"]
Measurement = Literal["national", "lokal", "marke"]


def _device(d: str) -> str | None:
    return None if d == "all" else d


def _days(d: int) -> int:
    if d not in ALLOWED_DAYS:
        raise HTTPException(422, "Zeitraum muss 7, 28, 90, 180 oder 365 Tage sein")
    return d


class KeywordIn(BaseModel):
    keyword: str = Field(min_length=1, max_length=160)
    label: str | None = Field(None, max_length=40)
    target_url: str | None = Field(None, max_length=2048)
    measurement: Measurement = "national"
    priority: int = Field(2, ge=1, le=3)


class KeywordPatch(BaseModel):
    tracked: bool | None = None
    label: str | None = Field(None, max_length=40)
    target_url: str | None = Field(None, max_length=2048)
    measurement: Measurement | None = None
    priority: int | None = Field(None, ge=1, le=3)


class NoteIn(BaseModel):
    event_date: date
    title: str = Field(min_length=1, max_length=160)
    details: str = Field("", max_length=2000)


def _keyword(db: Session, site_id: int, keyword_id: int) -> Keyword:
    k = db.scalar(select(Keyword).where(Keyword.id == keyword_id, Keyword.site_id == site_id))
    if k is None:
        raise HTTPException(404, "Keyword nicht gefunden")
    return k


def _track(db: Session, site_id: int, text: str, **fields) -> Keyword:
    """Track an existing keyword of the site (same normalised text) or create it; keeps the GSC history by text."""
    key = rp.norm(text)
    if not key:
        raise HTTPException(422, "Keyword fehlt")
    k = next((x for x in db.scalars(select(Keyword).where(Keyword.site_id == site_id)) if rp.norm(x.keyword) == key), None)
    if k is None:
        k = Keyword(site_id=site_id, keyword=key[:500], source="tracking", intent=research.classify_intent(key)["intent"], metrics={})
        db.add(k)
    k.tracked = True
    for name, value in fields.items():
        if value is not None:
            setattr(k, name, value)
    db.commit()
    db.refresh(k)
    return k



def _enrich_intent_page_review(db: Session, site_id: int, rows: list[dict], device: str,
                               *, source: str = "google_query_page_all_devices") -> None:
    """Only join exact observed URL pairs with the latest completed first-party crawl."""
    if device != "all":
        # best_urls uses query_page rows across all devices, not device-specific pairs.
        for row in rows:
            row["intent_page_review"] = {"status": "unknown", "reason": "URL-Zuordnung liegt nur geräteübergreifend vor."}
        return
    crawl = db.scalar(select(Crawl).where(Crawl.site_id == site_id, Crawl.competitor_id.is_(None),
                      Crawl.status == "completed").order_by(Crawl.finished_at.desc(), Crawl.id.desc()).limit(1))
    urls = list(dict.fromkeys(row["best_url"] for row in rows if row.get("best_url") and row.get("impressions", 0) > 0))[:1000]
    hints: dict[str, dict] = {}
    if crawl is not None:
        for i in range(0, len(urls), 200):
            overrides = {item.url: item.page_type for item in db.scalars(select(PageTypeOverride).where(
                PageTypeOverride.site_id == site_id, PageTypeOverride.url.in_(urls[i:i + 200])))}
            cols = (Page.url, Page.is_html, Page.status_code, Page.blocked_by_robots, Page.error, Page.data)
            for record in db.execute(select(*cols).where(Page.crawl_id == crawl.id, Page.url.in_(urls[i:i + 200]))):
                reliable = record.is_html and record.status_code == 200 and not record.blocked_by_robots and not record.error
                hints[record.url] = apply_page_type_override(suggest_page_type(dict(record._mapping)),
                                                             overrides.get(record.url) if reliable else None)
    for row in rows:
        hint = hints.get(row.get("best_url")) if row.get("impressions", 0) > 0 else None
        review = intent_page_review(row["search_intent"], hint)
        if hint is None:
            review["reason"] = "Keine exakte URL-Beobachtung im letzten Crawl oder keine Impressionen im Zeitraum."
        row["intent_page_review"] = {**review, "crawl_date": crawl.finished_at.isoformat() if crawl and crawl.finished_at else None,
                                     "page_type_evidence": hint.get("evidence", []) if hint else [],
                                     "page_type_source": hint.get("source") if hint else None,
                                     "source": source}

@router.get("/sites/{site_id}/rank-gsc/portfolio")
def portfolio(site_id: int, days: int = 28, device: Device = "all", label: str | None = Query(None, max_length=40),
              q: str | None = Query(None, max_length=160), user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    site = get_site_for(db, user, site_id)
    result = rp.portfolio(db, site.id, days=_days(days), device=_device(device), label=label or None, q=q)
    stored = qi.observations(db, site.id)
    for row in result["rows"]:
        key = rp.norm(row["keyword"])
        row["search_intent"] = qi.effective(key, site, stored.get(key, {}))
    _enrich_intent_page_review(db, site.id, result["rows"], device)
    return result


@router.get("/sites/{site_id}/rank-gsc/queries")
def queries(site_id: int, days: int = 28, device: Device = "all", scope: Literal["all", "tracked", "untracked"] = "all",
            bucket: Literal["all", "opportunity", "top3", "top10", "top20", "top50", "51plus"] = "all",
            min_impressions: int = Query(0, ge=0, le=100000), q: str | None = Query(None, max_length=160),
            sort: Literal["query", "position", "movement", "impressions", "clicks", "ctr"] = "impressions",
            dir: Literal["asc", "desc"] = "desc", page: int = Query(1, ge=1, le=10000),
            user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    site = get_site_for(db, user, site_id)
    result = rp.all_queries(db, site.id, days=_days(days), device=_device(device), scope=scope, bucket=bucket,
                            min_impressions=min_impressions, q=q, sort=sort, direction=dir, page=page)
    stored = qi.observations(db, site.id)
    for row in result["rows"]:
        row["search_intent"] = qi.effective(row["query"], site, stored.get(row["query"], {}))
    _enrich_intent_page_review(db, site.id, result["rows"], device)
    return result


@router.get("/sites/{site_id}/rank-gsc/keywords/{keyword_id}")
def keyword_detail(site_id: int, keyword_id: int, days: int = 90, device: Device = "all",
                   user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    site = get_site_for(db, user, site_id)
    return rp.keyword_detail(db, site.id, _keyword(db, site.id, keyword_id), days=_days(days), device=_device(device))


@router.post("/sites/{site_id}/rank-gsc/keywords", status_code=201)
def add_keyword(site_id: int, body: KeywordIn, user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    site = get_site_for(db, user, site_id)
    k = _track(db, site.id, body.keyword, label=body.label or None, target_url=body.target_url or None,
               measurement=body.measurement, priority=body.priority)
    return {"id": k.id, "keyword": k.keyword, "tracked": k.tracked}


class AdoptIn(BaseModel):
    query: str = Field(min_length=1, max_length=160)
    label: str | None = Field(None, max_length=40)


@router.post("/sites/{site_id}/rank-gsc/adopt", status_code=201)
def adopt(site_id: int, body: AdoptIn, user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    """Move a GSC query into the portfolio; its GSC history is used as is (matched by text)."""
    site = get_site_for(db, user, site_id)
    k = _track(db, site.id, body.query, label=body.label or "gsc")
    return {"id": k.id, "keyword": k.keyword, "tracked": True}


@router.patch("/sites/{site_id}/rank-gsc/keywords/{keyword_id}")
def update_keyword(site_id: int, keyword_id: int, body: KeywordPatch, user: User = Depends(current_user),
                   db: Session = Depends(get_db)) -> dict:
    site = get_site_for(db, user, site_id)
    k = _keyword(db, site.id, keyword_id)
    for name, value in body.model_dump(exclude_unset=True).items():
        setattr(k, name, value if value != "" else None)
    db.commit()
    return {"id": k.id, "tracked": k.tracked, "label": k.label, "target_url": k.target_url,
            "measurement": k.measurement, "priority": k.priority}


@router.post("/sites/{site_id}/rank-gsc/keywords/{keyword_id}/notes", status_code=201)
def add_note(site_id: int, keyword_id: int, body: NoteIn, user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    site = get_site_for(db, user, site_id)
    k = _keyword(db, site.id, keyword_id)
    note = KeywordNote(keyword_id=k.id, event_date=body.event_date, title=body.title, details=body.details)
    db.add(note)
    db.commit()
    return {"id": note.id, "date": note.event_date.isoformat(), "title": note.title, "details": note.details}


@router.delete("/sites/{site_id}/rank-gsc/keywords/{keyword_id}/notes/{note_id}", status_code=204)
def delete_note(site_id: int, keyword_id: int, note_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)) -> None:
    site = get_site_for(db, user, site_id)
    k = _keyword(db, site.id, keyword_id)
    note = db.scalar(select(KeywordNote).where(KeywordNote.id == note_id, KeywordNote.keyword_id == k.id))
    if note is None:
        raise HTTPException(404, "Notiz nicht gefunden")
    db.delete(note)
    db.commit()


Intent = Literal["informational", "commercial", "transactional", "navigational", "unknown"]
IntentProvider = Literal["builtin", "dataforseo"]


@router.get("/sites/{site_id}/rank-gsc/intents")
def intent_inventory(site_id: int, provider: IntentProvider = "builtin",
                     source: Literal["all", "keyword", "google", "bing"] = "all",
                     intent: Intent | Literal["all"] = "all",
                     q: str | None = Query(None, max_length=160), page: int = Query(1, ge=1),
                     user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    site = get_site_for(db, user, site_id)
    inventory = qi.inventory(db, site.id)
    stored = qi.observations(db, site.id)
    rows = []
    summary = {k: 0 for k in intent_rules.INTENTS}
    needle = intent_rules.normalize(q or "")
    for key, sources in sorted(inventory.items()):
        if (source != "all" and source not in sources) or needle not in key:
            continue
        saved = stored.get(key, {})
        value = qi.effective(key, site, saved, provider)
        summary[value["intent"]] += 1
        if intent != "all" and intent != value["intent"]:
            continue
        rows.append({"keyword": key, "sources": sorted(sources), "classification": value,
                     "observations": {name: qi.serialized(row) for name, row in saved.items()}})
    return {"rows": rows[(page - 1) * 100:page * 100], "total": len(rows),
            "pages": max(1, (len(rows) + 99) // 100), "summary": summary,
            "dataforseo_connected": ext.status(db, "dataforseo", user.id, site.id)["connected"]}


class ClassifyIntentsIn(BaseModel):
    keywords: list[str] = Field(min_length=1, max_length=100)
    provider: IntentProvider = "builtin"
    acknowledge_cost: bool = False
    refresh_days: int = Field(90, ge=1, le=365)
    force: bool = False


@router.post("/sites/{site_id}/rank-gsc/intents/classify")
async def classify_intents(site_id: int, body: ClassifyIntentsIn, user: User = Depends(current_user),
                           db: Session = Depends(get_db)) -> dict:
    site = get_site_for(db, user, site_id)
    keys = list(dict.fromkeys(intent_rules.normalize(k) for k in body.keywords))
    inventory = qi.inventory(db, site.id)
    if any(not k or len(k) > 700 or k not in inventory for k in keys):
        raise HTTPException(422, "Nur vorhandene Suchanfragen oder Keywords dieser Website auswählen")
    if body.provider == "dataforseo" and not body.acknowledge_cost:
        raise HTTPException(422, "Kostenpflichtige DataForSEO-Abfrage ausdrücklich bestätigen")
    stored = qi.observations(db, site.id)
    pending = qi.uncached(keys, stored, body.provider, body.refresh_days, body.force)
    result = {"items": {}, "cost_usd": None}
    if pending:
        if body.provider == "builtin":
            result["items"] = {key: intent_rules.classify(key, site.business_profile) for key in pending}
        else:
            if not ext.status(db, "dataforseo", user.id, site.id)["connected"]:
                raise HTTPException(422, "DataForSEO ist für diese Website nicht eingerichtet")
            try:
                result = await qi.dataforseo(db, site, user.id, pending)
            except (ValueError, httpx.HTTPError, KeyError, TypeError, AttributeError) as exc:
                # Do not expose URLs, credentials or upstream response bodies.
                raise HTTPException(502, "DataForSEO-Suchintention konnte nicht abgerufen werden; keine Wiederholung ausgelöst") from exc
        for key, value in result["items"].items():
            if key in pending:
                qi.save(db, site.id, key, body.provider, value)
        db.commit()
    return {"requested": len(keys), "classified": len(result["items"]),
            "cached": len(keys) - len(pending), "missing": [k for k in pending if k not in result["items"]],
            "cost_usd": result["cost_usd"], "provider": body.provider}


class ManualIntentIn(BaseModel):
    keyword: str = Field(min_length=1, max_length=700)
    intent: Intent
    local: bool | None = None
    own_brand: bool | None = None
    reason: str = Field("", max_length=500)


@router.put("/sites/{site_id}/rank-gsc/intents/manual")
def manual_intent(site_id: int, body: ManualIntentIn, user: User = Depends(current_user),
                  db: Session = Depends(get_db)) -> dict:
    site = get_site_for(db, user, site_id)
    key = intent_rules.normalize(body.keyword)
    if key not in qi.inventory(db, site.id):
        raise HTTPException(422, "Keyword nicht in dieser Website vorhanden")
    value = {"intent": body.intent, "secondary": [], "local": body.local, "own_brand": body.own_brand,
             "confidence": None, "confidence_kind": None, "evidence": {"reason": body.reason}, "method": "manual"}
    qi.save(db, site.id, key, "manual", value)
    db.commit()
    return {"keyword": key, **value}


@router.delete("/sites/{site_id}/rank-gsc/intents/manual", status_code=204)
def reset_manual_intent(site_id: int, keyword: str = Query(min_length=1, max_length=700),
                        user: User = Depends(current_user), db: Session = Depends(get_db)) -> None:
    site = get_site_for(db, user, site_id)
    db.execute(delete(QueryIntent).where(QueryIntent.site_id == site.id,
                                       QueryIntent.query_key == intent_rules.normalize(keyword),
                                       QueryIntent.provider == "manual"))
    db.commit()
