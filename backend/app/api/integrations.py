"""Search Console, backlinks, monitoring/alerts, settings, AI and local-SEO citation imports."""
from __future__ import annotations

import asyncio
import hashlib
import json
from datetime import UTC, date, timedelta
from typing import Any, Literal
from urllib.parse import urlencode, urlsplit

from fastapi import APIRouter, Depends, Form, HTTPException, Query, UploadFile
from fastapi.responses import RedirectResponse
from pydantic import AwareDatetime, BaseModel, Field, ValidationError
from sqlalchemy import delete, func, or_, select, update
from sqlalchemy.orm import Session

from ..audit.explanation_evidence import explanation_evidence
from ..audit.rules import RULES, rule_dict
from ..backlink_inputs import BacklinkIn
from ..config import get_settings
from ..db import get_db, session_scope
from ..integrations import ai, bing, gsc
from ..integrations import matomo as mt
from ..jobs import JobContext, JobLimitError, jobs
from ..models import (
    Alert,
    Backlink,
    Citation,
    Crawl,
    CroPageResult,
    CroRun,
    GscRow,
    Issue,
    Job,
    Link,
    Monitor,
    Page,
    SeoResearchRecord,
    Site,
    User,
    utcnow,
)
from ..reports.exports import to_csv, to_xlsx
from ..security.auth import admin_user, current_user, get_site_for
from ..services import backlinks as bl
from ..services import competitors as comp_service
from ..services import monitoring
from ..services.ai_evidence import grounding_report
from ..services.project_ai_context import build_context as build_project_ai_context
from ..services.refresh_draft import build_context as build_refresh_draft_context
from ..services.settings_store import DEFAULTS, get_setting, masked, set_setting
from .deps import download, get_crawl_for, latest_crawl, page_params, read_upload

router = APIRouter(tags=["integrations"])


# ----------------------------------------------------------------------------- Search Console
@router.get("/gsc/status")
def gsc_status(user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    cfg = get_setting(db, "gsc")
    return {"client_configured": bool(cfg.get("client_id") and cfg.get("client_secret")), "connected": gsc.is_connected(db, user.id),
            "redirect_uri": gsc.redirect_uri()}


@router.get("/gsc/auth-url")
def gsc_auth_url(user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    try:
        return {"url": gsc.auth_url(db, gsc.issue_state(user.id))}
    except gsc.GscError as exc:
        raise HTTPException(400, str(exc)) from exc


@router.get("/gsc/callback", include_in_schema=False)
def gsc_callback(code: str | None = None, state: str | None = None, error: str | None = None) -> RedirectResponse:
    """OAuth redirect target. It is reached by a plain browser navigation without credentials, so it does not
    exchange anything: it forwards ``code`` and ``state`` in the URL *fragment* (never sent to a server, kept out of
    logs and Referer headers) to the app, which completes the exchange with the signed-in user's bearer token."""
    if error or not code or not state or len(code) > 2048 or len(state) > 2048:
        target = "/search-console#gsc_error=cancelled"
    else:
        target = "/search-console#" + urlencode({"gsc_code": code, "gsc_state": state})
    return RedirectResponse(target, status_code=303, headers={"Referrer-Policy": "no-referrer", "Cache-Control": "no-store"})


class GscExchangeIn(BaseModel):
    code: str = Field(min_length=1, max_length=2048)
    state: str = Field(min_length=1, max_length=2048)


@router.post("/gsc/exchange")
async def gsc_exchange(body: GscExchangeIn, user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    """Finish the OAuth flow. ``state`` must have been issued to the calling account."""
    try:
        gsc.consume_state(body.state, user.id)
    except gsc.GscForbidden as exc:
        raise HTTPException(403, str(exc)) from exc
    try:
        await gsc.exchange_code(db, user.id, body.code)
        db.commit()
    except gsc.GscError as exc:
        raise HTTPException(400, "Google hat die Anfrage abgelehnt. OAuth-Client-Einstellungen prüfen und erneut versuchen.") from exc
    return {"connected": True}


@router.post("/gsc/disconnect")
def gsc_disconnect(user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    gsc.disconnect(db, user.id)
    db.commit()
    return {"ok": True}


@router.get("/gsc/properties")
async def gsc_properties(user: User = Depends(current_user), db: Session = Depends(get_db)) -> list[dict]:
    try:
        return await gsc.list_properties(db, user.id)
    except gsc.GscError as exc:
        raise HTTPException(400, str(exc)) from exc


class GscSyncIn(BaseModel):
    days: int = Field(90, ge=3, le=480)


@router.post("/sites/{site_id}/gsc/sync", status_code=202)
async def gsc_sync(site_id: int, body: GscSyncIn | None = None, user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    site = get_site_for(db, user, site_id)
    if not site.gsc_property:
        raise HTTPException(400, "Zuerst eine Search-Console-Property für diese Website wählen")
    if not gsc.is_connected(db, user.id):
        raise HTTPException(400, "Die Search Console ist nicht verbunden")
    days, prop, uid, sid = (body or GscSyncIn()).days, site.gsc_property, user.id, site.id

    async def _job(ctx):
        ctx.update(0.1, "Search-Console-Daten werden geladen", force=True)
        with session_scope() as s:
            return await gsc.sync(s, uid, sid, prop, days)

    return {"job_id": jobs.start("gsc_sync", _job, owner_id=user.id, site_id=site.id)}


@router.post("/sites/{site_id}/gsc/import")
async def gsc_import(site_id: int, file: UploadFile, replace: bool = False, mapping: str | None = Form(None, max_length=2000),
                     number_format: Literal["auto", "de", "en"] = Form("auto"),
                     user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    site = get_site_for(db, user, site_id)
    try:
        return gsc.import_csv(db, site.id, await read_upload(file), replace, mapping, number_format)
    except gsc.GscError as exc:
        raise HTTPException(400, str(exc)) from exc


@router.get("/sites/{site_id}/gsc/performance")
def gsc_performance(site_id: int, start: date | None = None, end: date | None = None, user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    return gsc.performance(db, get_site_for(db, user, site_id).id, start, end)


@router.get("/sites/{site_id}/gsc/insights")
def gsc_insights(site_id: int, days: int = Query(28, ge=7, le=180), user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    return gsc.insights(db, get_site_for(db, user, site_id).id, days)



class GscInspectIn(BaseModel):
    url: str = Field(min_length=10, max_length=2048)


@router.post("/sites/{site_id}/gsc/inspect")
async def gsc_inspect(site_id: int, body: GscInspectIn, user: User = Depends(current_user),
                      db: Session = Depends(get_db)) -> dict:
    site = get_site_for(db, user, site_id)
    url = body.url.strip()
    from .deps import checked_url
    url = checked_url(url)
    base_host = (urlsplit(site.url).hostname or "").lower().removeprefix("www.")
    url_host = (urlsplit(url).hostname or "").lower().removeprefix("www.")
    if base_host != url_host:
        raise HTTPException(422, "Nur URLs der ausgewählten Website erlaubt")
    if not site.gsc_property or not gsc.is_connected(db, user.id):
        raise HTTPException(400, "Search Console verbinden und Property auswählen")
    prop = site.gsc_property
    property_host = prop.removeprefix("sc-domain:")
    if prop.startswith("sc-domain:"):
        valid = url_host == property_host.lower() or url_host.endswith("." + property_host.lower())
    else:
        valid = url.startswith(prop)
    if not valid:
        raise HTTPException(422, "Die URL ist nicht von der gespeicherten Google-Property abgedeckt")
    try:
        return await gsc.inspect_url(db, user.id, prop, url)
    except gsc.GscError as exc:
        raise HTTPException(502, str(exc)) from exc


@router.delete("/sites/{site_id}/gsc/data", status_code=204)
def gsc_clear(site_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)) -> None:
    site = get_site_for(db, user, site_id)
    db.execute(delete(GscRow).where(GscRow.site_id == site.id))
    db.commit()


# ----------------------------------------------------------------------------- backlinks
@router.get("/sites/{site_id}/backlinks/summary")
def backlink_summary(site_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    return bl.summary(db, get_site_for(db, user, site_id))


@router.get("/sites/{site_id}/backlinks/intelligence")
def backlink_intelligence(site_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    return bl.intelligence_summary(db, get_site_for(db, user, site_id))


def _save_backlink(db: Session, site: Site, body: BacklinkIn, row: Backlink | None = None) -> dict:
    data = body.model_dump()
    data["assessment"] = {k: v for k, v in data["assessment"].items() if v is not None}
    if body.assessment.domain_rating is not None and not (body.assessment.rating_provider or "").strip():
        raise HTTPException(422, "Bitte den Anbieter des Domain Ratings angeben.")
    try:
        return _backlink_out(bl.save_manual(db, site, data, row))
    except FileExistsError as exc:
        raise HTTPException(409, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


@router.post("/sites/{site_id}/backlinks", status_code=201)
def backlink_create(site_id: int, body: BacklinkIn, user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    return _save_backlink(db, get_site_for(db, user, site_id), body)


@router.put("/sites/{site_id}/backlinks/{backlink_id}")
def backlink_update(site_id: int, backlink_id: int, body: BacklinkIn,
                    user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    site = get_site_for(db, user, site_id)
    row = db.scalar(select(Backlink).where(Backlink.site_id == site.id, Backlink.id == backlink_id).with_for_update())
    if row is None:
        raise HTTPException(404, "Eintrag nicht gefunden.")
    return _save_backlink(db, site, body, row)


@router.get("/sites/{site_id}/backlinks/{backlink_id:int}")
def backlink_detail(site_id: int, backlink_id: int, page: int = 1, per_page: int = 25,
                    user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    site = get_site_for(db, user, site_id)
    row = db.scalar(select(Backlink).where(Backlink.site_id == site.id, Backlink.id == backlink_id))
    if row is None:
        raise HTTPException(404, "Eintrag nicht gefunden.")
    data = _backlink_out(row, include_links=False)
    offset, limit = page_params(page, per_page)
    links = (row.evidence or {}).get("links", [])
    return {**data, "profiles": bl.quality_profiles(row),
            "occurrences": {"items": links[offset:offset + limit], "total": len(links), "page": page, "per_page": limit}}


@router.get("/sites/{site_id}/backlinks/{backlink_id:int}/history")
def backlink_history(site_id: int, backlink_id: int, user: User = Depends(current_user),
                     db: Session = Depends(get_db)) -> dict:
    site = get_site_for(db, user, site_id)
    if db.scalar(select(Backlink.id).where(Backlink.site_id == site.id, Backlink.id == backlink_id)) is None:
        raise HTTPException(404, "Eintrag nicht gefunden.")
    records = db.scalars(select(SeoResearchRecord).where(
        SeoResearchRecord.site_id == site.id, SeoResearchRecord.kind == "link_transition",
        SeoResearchRecord.source == "verification",
        SeoResearchRecord.payload["backlink_id"].as_integer() == backlink_id,
    ).order_by(SeoResearchRecord.id.desc()).limit(10))
    return {"items": [record.payload for record in records]}


@router.get("/sites/{site_id}/backlinks")
def backlink_list(site_id: int, q: str | None = Query(None, max_length=200), status: str | None = None, rel: str | None = None,
                  category: str | None = Query(None, max_length=30),
                  page: int = 1, per_page: int = 50, include_links: bool = True,
                  user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    site = get_site_for(db, user, site_id)
    stmt = select(Backlink).where(Backlink.site_id == site.id)
    if q:
        like = f"%{q.strip()}%"
        stmt = stmt.where(or_(Backlink.source_url.ilike(like), Backlink.target_url.ilike(like), Backlink.anchor.ilike(like)))
    if status:
        stmt = stmt.where(Backlink.status == status)
    if rel in ("follow", "nofollow"):
        stmt = stmt.where(Backlink.nofollow.is_(rel == "nofollow"))
    if category:
        stmt = stmt.where(Backlink.assessment["category"].as_string() == category)
    total = db.scalar(select(func.count()).select_from(stmt.subquery()))
    offset, limit = page_params(page, per_page)
    rows = db.scalars(stmt.order_by(Backlink.source_domain, Backlink.id).offset(offset).limit(limit)).all()
    items = [_backlink_out(b, include_links=include_links) for b in rows]
    if include_links:
        for item, row in zip(items, rows, strict=True):
            item["profiles"] = bl.quality_profiles(row)
    return {"total": total, "page": page, "per_page": limit, "items": items}


def _backlink_out(b: Backlink, *, include_links: bool = True) -> dict:
    evidence = b.evidence
    if evidence is not None and not include_links:
        evidence = {k: v for k, v in evidence.items() if k != "links"}
        evidence["occurrence_count"] = len(b.evidence.get("links", []))
    return {"id": b.id, "source_url": b.source_url, "source_domain": b.source_domain, "target_url": b.target_url, "anchor": b.anchor,
            "nofollow": b.nofollow, "origin": b.origin, "status": b.status, "http_status": b.http_status,
            "evidence": evidence, "assessment": b.assessment,
            "first_seen": b.first_seen.isoformat(), "last_checked": b.last_checked.isoformat() if b.last_checked else None}


@router.post("/sites/{site_id}/backlinks/import")
async def backlink_import(site_id: int, file: UploadFile, origin: str = Query("import", max_length=20, pattern=r"^[a-z0-9_-]+$"),
                          mapping: str | None = Form(None, max_length=2000),
                          verify_after: bool = False, estimate_relevance: bool = False,
                          user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    site = get_site_for(db, user, site_id)
    ids: list[int] = []
    try:
        result = bl.import_csv(db, site, await read_upload(file), origin, mapping, verification_ids=ids if verify_after else None)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    if ids:
        async def _job(ctx):
            return await bl.verify_backlinks(site_id, ctx, len(ids), estimate_relevance=estimate_relevance, backlink_ids=ids)

        try:
            result["job_id"] = jobs.start("backlink_verify", _job, owner_id=user.id, site_id=site_id)
        except JobLimitError:
            result["verification_note"] = "Import gespeichert. Die automatische Prüfung konnte wegen des Joblimits nicht starten."
    return result


@router.post("/sites/{site_id}/backlinks/verify", status_code=202)
async def backlink_verify(site_id: int, limit: int = Query(300, ge=1, le=5000), estimate_relevance: bool = False,
                          user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    site = get_site_for(db, user, site_id)
    sid = site.id

    async def _job(ctx):
        return await bl.verify_backlinks(sid, ctx, limit, estimate_relevance=estimate_relevance)

    try:
        return {"job_id": jobs.start("backlink_verify", _job, owner_id=user.id, site_id=site.id, dedupe_key=str(site.id))}
    except JobLimitError as exc:
        raise HTTPException(429, str(exc)) from exc


@router.delete("/sites/{site_id}/backlinks", status_code=204)
def backlink_clear(site_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)) -> None:
    site = get_site_for(db, user, site_id)
    db.execute(delete(Backlink).where(Backlink.site_id == site.id))
    db.commit()


@router.get("/sites/{site_id}/backlinks/export")
def backlink_export(site_id: int, format: str = "csv", user: User = Depends(current_user), db: Session = Depends(get_db)):
    site = get_site_for(db, user, site_id)
    rows = [{k: v for k, v in _backlink_out(b).items() if k != "id"} for b in db.scalars(select(Backlink).where(Backlink.site_id == site.id).limit(200_000))]
    if format == "xlsx":
        s = bl.summary(db, site)
        return download(to_xlsx({"Backlinks": rows, "Referring domains": s.get("top_domains", []), "Anchors": s.get("top_anchors", [])}),
                        f"backlinks-{site.domain}.xlsx", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    return download(to_csv(rows), f"backlinks-{site.domain}.csv", "text/csv")


# ----------------------------------------------------------------------------- local SEO citations
@router.post("/imports/preview")
async def import_preview(file: UploadFile, kind: Literal["gsc", "backlinks", "citations", "keywords"] = Query(...),
                         user: User = Depends(current_user)) -> dict:
    """Columns, sample values and the suggested column per field, so the user can check the mapping before importing."""
    from ..services import csv_import

    try:
        return csv_import.preview(await read_upload(file), kind)
    except csv_import.ImportFormatError as exc:
        raise HTTPException(400, str(exc)) from exc


@router.post("/sites/{site_id}/citations/import")
async def citations_import(site_id: int, file: UploadFile, mapping: str | None = Form(None, max_length=2000),
                           user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    """CSV columns: source, url, name, address, phone (e.g. an export from a listings tool or a hand-made sheet)."""
    from ..services import csv_import

    site = get_site_for(db, user, site_id)
    try:
        _, rows, cols = csv_import.resolve(await read_upload(file), "citations", mapping)
    except csv_import.ImportFormatError as exc:
        raise HTTPException(400, str(exc)) from exc

    def get(row: list[str], field: str) -> str:
        i = cols.get(field)
        return row[i].strip() if i is not None and i < len(row) else ""

    db.execute(delete(Citation).where(Citation.site_id == site.id))
    n = 0
    for row in rows:
        source = get(row, "source")
        if not source or n >= 5000:
            continue
        db.add(Citation(site_id=site.id, source=source[:255], url=get(row, "url")[:2048] or None,
                        name=get(row, "name")[:255] or None, address=get(row, "address")[:500] or None,
                        phone=get(row, "phone")[:60] or None))
        n += 1
    db.commit()
    return {"imported": n}


# ----------------------------------------------------------------------------- monitoring & alerts
class MonitorIn(BaseModel):
    kind: Literal["uptime", "audit", "sitemap", "metadata", "competitor", "gsc", "bing"]
    name: str | None = Field(None, max_length=255)
    interval_hours: float | None = Field(None, ge=0.25, le=24 * 60)
    config: dict[str, Any] = Field(default_factory=dict)
    enabled: bool = True


class MonitorPatch(BaseModel):
    name: str | None = Field(None, max_length=255)
    interval_hours: float | None = Field(None, ge=0.25, le=24 * 60)
    config: dict[str, Any] | None = None
    enabled: bool | None = None


def _monitor_out(m: Monitor) -> dict:
    state = m.state or {}
    summary = None
    if m.kind == "uptime":
        summary = {u: v for u, v in state.items() if isinstance(v, dict)}
    elif m.kind == "sitemap":
        summary = {"urls": state.get("count")}
    elif m.kind == "audit":
        summary = {k: state.get(k) for k in ("last_crawl_id", "score")}
    elif m.kind == "gsc":
        summary = {"tracked": len(state.get("positions", {})), "as_of": state.get("as_of"), "note": state.get("note")}
    elif m.kind == "bing":
        summary = {k: state.get(k) for k in ("last_attempt_at", "last_success_at", "last_error", "last_result")}
    return {"id": m.id, "site_id": m.site_id, "kind": m.kind, "kind_label": monitoring.KINDS[m.kind], "name": m.name,
            "interval_hours": m.interval_hours, "config": m.config, "enabled": m.enabled, "last_status": m.last_status,
            "last_run": m.last_run.isoformat() if m.last_run else None, "next_run": m.next_run.isoformat() if m.next_run else None,
            "summary": summary}


def _clean_config(config: dict) -> dict:
    from ..crawler.engine import CrawlConfig
    from .deps import checked_url
    out: dict[str, Any] = {}
    if isinstance(config.get("urls"), list):
        out["urls"] = [checked_url(str(u)) for u in config["urls"][:50]]
    if isinstance(config.get("crawl"), dict):
        out["crawl"] = CrawlConfig(**config["crawl"]).model_dump(exclude_unset=True)
    for key, lo, hi in (("position_change", 1, 50), ("days", 7, 180), ("slow_ms", 300, 30000), ("slow_repeat", 1, 10)):
        if key in config:
            out[key] = max(lo, min(hi, float(config[key])))
    return out


@router.get("/monitoring/kinds")
def monitor_kinds(user: User = Depends(current_user)) -> dict:
    return {"kinds": monitoring.KINDS, "default_interval_hours": monitoring.DEFAULT_INTERVAL}


@router.get("/sites/{site_id}/monitors")
def list_monitors(site_id: int, user: User = Depends(current_user), db: Session = Depends(get_db),
                  status_only: bool = False) -> list[dict]:
    site = get_site_for(db, user, site_id)
    monitors = db.scalars(select(Monitor).where(Monitor.site_id == site.id).order_by(Monitor.id))
    if status_only:
        return [
            {"id": m.id, "kind": m.kind, "enabled": m.enabled, "last_status": m.last_status,
             "last_run": m.last_run, "next_run": m.next_run}
            for m in monitors
        ]
    return [_monitor_out(m) for m in monitors]


@router.post("/sites/{site_id}/monitors", status_code=201)
def create_monitor(site_id: int, body: MonitorIn, user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    site = get_site_for(db, user, site_id)
    if db.scalar(select(func.count()).select_from(Monitor).where(Monitor.site_id == site.id)) >= 30:
        raise HTTPException(400, "A site can have at most 30 monitors")
    interval = body.interval_hours or monitoring.DEFAULT_INTERVAL[body.kind]
    if body.kind == "audit":
        interval = max(interval, 6)
    m = Monitor(site_id=site.id, kind=body.kind, name=body.name or monitoring.KINDS[body.kind].split(" (")[0], interval_hours=interval,
                config=_clean_config(body.config), enabled=body.enabled, next_run=utcnow())
    db.add(m)
    db.commit()
    return _monitor_out(m)


def _get_monitor(db: Session, user: User, monitor_id: int) -> Monitor:
    m = db.get(Monitor, monitor_id)
    if m is None:
        raise HTTPException(404, "Monitor nicht gefunden")
    get_site_for(db, user, m.site_id)
    return m


@router.patch("/monitors/{monitor_id}")
def update_monitor(monitor_id: int, body: MonitorPatch, user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    m = _get_monitor(db, user, monitor_id)
    if body.name is not None:
        m.name = body.name
    if body.interval_hours is not None:
        m.interval_hours = max(body.interval_hours, 6) if m.kind == "audit" else body.interval_hours
        m.next_run = utcnow() + timedelta(hours=m.interval_hours)
    if body.config is not None:
        m.config = _clean_config(body.config)
    if body.enabled is not None:
        m.enabled = body.enabled
    db.commit()
    return _monitor_out(m)


@router.delete("/monitors/{monitor_id}", status_code=204)
def delete_monitor(monitor_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)) -> None:
    db.delete(_get_monitor(db, user, monitor_id))
    db.commit()


@router.post("/monitors/{monitor_id}/run", status_code=202)
async def run_monitor_now(monitor_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    m = _get_monitor(db, user, monitor_id)
    try:
        return {"job_id": monitoring.start_monitor_job(m.id)}
    except monitoring.MonitorBusyError as exc:
        raise HTTPException(409, str(exc)) from exc


@router.get("/alerts")
def list_alerts(site_id: int | None = None, unread: bool = False, page: int = 1, per_page: int = 50,
                user: User = Depends(current_user), db: Session = Depends(get_db),
                q: str | None = Query(None, max_length=200)) -> dict:
    sites = {s.id: s.name for s in db.scalars(select(Site).where(Site.owner_id == user.id))}
    stmt = select(Alert).where(Alert.site_id.in_(list(sites) or [-1]))
    if site_id:
        stmt = stmt.where(Alert.site_id == site_id)
    if unread:
        stmt = stmt.where(Alert.read.is_(False))
    if q:
        like = f"%{q.strip()}%"
        stmt = stmt.where(or_(Alert.title.ilike(like), Alert.message.ilike(like)))
    total = db.scalar(select(func.count()).select_from(stmt.subquery()))
    offset, limit = page_params(page, per_page)
    rows = db.scalars(stmt.order_by(Alert.created_at.desc(), Alert.id.desc()).offset(offset).limit(limit)).all()
    return {"total": total, "unread": db.scalar(select(func.count()).select_from(Alert).where(Alert.site_id.in_(list(sites) or [-1]), Alert.read.is_(False))),
            "items": [{"id": a.id, "site_id": a.site_id, "site": sites.get(a.site_id), "severity": a.severity, "title": a.title, "message": a.message,
                       "data": a.data, "read": a.read, "created_at": a.created_at.isoformat()} for a in rows]}


class AlertsRead(BaseModel):
    ids: list[int] | None = None  # None = all


@router.post("/alerts/read")
def mark_alerts_read(body: AlertsRead, user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    site_ids = list(db.scalars(select(Site.id).where(Site.owner_id == user.id)))
    stmt = select(Alert).where(Alert.site_id.in_(site_ids or [-1]), Alert.read.is_(False))
    if body.ids is not None:
        stmt = stmt.where(Alert.id.in_(body.ids[:5000]))
    n = 0
    for a in db.scalars(stmt):
        a.read = True
        n += 1
    db.commit()
    return {"updated": n}


@router.get("/alerts/export")
def export_alerts(user: User = Depends(current_user), db: Session = Depends(get_db)):
    rows = [{k: a[k] for k in ("created_at", "site", "severity", "title", "message", "read")} for a in list_alerts(None, False, 1, 500, user, db, q=None)["items"]]
    return download(to_csv(rows), "alerts.csv", "text/csv")


# ----------------------------------------------------------------------------- settings (admin)
@router.get("/settings")
def read_settings(user: User = Depends(admin_user), db: Session = Depends(get_db)) -> dict:
    return {k: masked(k, get_setting(db, k)) for k in DEFAULTS}


class SettingsIn(BaseModel):
    serp: dict[str, str] | None = None
    pagespeed: dict[str, str] | None = None
    ai: dict[str, str] | None = None
    gsc: dict[str, str] | None = None
    matomo: dict[str, str] | None = None
    bing: dict[str, str] | None = None
    indexnow: dict[str, str] | None = None
    notifications: dict[str, str] | None = None


@router.put("/settings")
def write_settings(body: SettingsIn, user: User = Depends(admin_user), db: Session = Depends(get_db)) -> dict:
    data = body.model_dump(exclude_none=True)
    if "serp" in data and data["serp"].get("provider") not in (None, "none", "searxng", "google_cse", "brave"):
        raise HTTPException(422, "Unbekannter SERP-Anbieter")
    if "ai" in data and data["ai"].get("provider") not in (None, "none", "ollama", "openai_compatible"):
        raise HTTPException(422, "Unbekannter KI-Anbieter")
    if "ai" in data:
        try:
            ai.GenerationOptions.model_validate(data["ai"])
            technical, _ = ai.task_configuration(data["ai"], "explain_issue")
            ai.GenerationOptions.model_validate(technical)
        except ValidationError as exc:
            raise HTTPException(422, "KI-Temperatur: 0 bis 1. Maximale Ausgabetoken: ganze Zahl zwischen 64 und 4096.") from exc
        for profile in ai.PROFILE_TASKS:
            key = f"model_{profile}"
            if key in data["ai"]:
                model = data["ai"][key].strip()
                if len(model) > 160 or any(ord(char) < 32 for char in model):
                    raise HTTPException(422, "Ungültige Modellkennung für das KI-Profil")
                data["ai"][key] = model
        if data["ai"].get("stream_responses", "false") not in {"true", "false"}:
            raise HTTPException(422, "KI-Streaming muss ein- oder ausgeschaltet sein")
    if "indexnow" in data:
        key = (data["indexnow"].get("key") or "").strip()
        if key and not bing.KEY_RE.fullmatch(key):
            raise HTTPException(422, "IndexNow-Schlüssel: 8–128 Zeichen aus a–z, A–Z, 0–9 und '-'")
        loc = (data["indexnow"].get("key_location") or "").strip()
        if loc and (urlsplit(loc).scheme != "https" or not urlsplit(loc).hostname or not loc.endswith(".txt")):
            raise HTTPException(422, "Ort der Schlüsseldatei muss eine https-URL auf eine .txt-Datei sein")
    if "notifications" in data:
        n = data["notifications"]
        if n.get("enabled", "false") not in ("true", "false"):
            raise HTTPException(422, "Benachrichtigungen müssen ein- oder ausgeschaltet sein")
        if n.get("min_severity", "high") not in ("low", "medium", "high", "critical"):
            raise HTTPException(422, "Ungültiger Schweregrad")
        if n.get("smtp_port") and (not n["smtp_port"].isdigit() or not (1 <= int(n["smtp_port"]) <= 65535)):
            raise HTTPException(422, "Ungültiger SMTP-Port")
        hook = n.get("webhook_url", "")
        if hook and hook != "********":
            parsed = urlsplit(hook)
            if parsed.scheme != "https" or parsed.port not in (None, 443) or parsed.username or parsed.password:
                raise HTTPException(422, "Webhook muss HTTPS auf Port 443 ohne Credentials verwenden")
    for key, value in data.items():
        for k, v in value.items():
            if len(v) > 2048:
                raise HTTPException(422, f"Wert für {key}.{k} ist zu lang")
            if k.endswith("url") and v and v != "********":
                parts = urlsplit(v)
                if parts.scheme not in ("http", "https") or not parts.hostname:
                    raise HTTPException(422, f"{key}.{k} must be an http(s) URL")
                if parts.username or parts.password or parts.query or parts.fragment:
                    raise HTTPException(422, f"{key}.{k} must not contain credentials, a query string or a fragment")
        set_setting(db, key, value)
    db.commit()
    return read_settings(user, db)


# ----------------------------------------------------------------------------- Matomo
@router.get("/matomo/sites")
async def matomo_sites(user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    try:
        return {"sites": await mt.sites(get_setting(db, "matomo"))}
    except mt.MatomoError as exc:
        raise HTTPException(400, str(exc)) from exc


@router.get("/sites/{site_id}/matomo/overview")
async def matomo_overview(site_id: int, days: int = Query(30, ge=1, le=365), id_site: int | None = Query(None, ge=1),
                          user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    site = get_site_for(db, user, site_id)
    settings = get_setting(db, "matomo")
    try:
        if id_site is None:
            id_site = mt.match_site(await mt.sites(settings), site.url)
            if id_site is None:
                raise HTTPException(400, "Keine Matomo-Website mit gleicher Domain gefunden; bitte Matomo-Site-ID wählen.")
        data = await mt.overview(settings, id_site, days)
    except mt.MatomoError as exc:
        raise HTTPException(400, str(exc)) from exc
    crawl = latest_crawl(db, site.id)
    crawl_pages = []
    if crawl:
        crawl_pages = [{"id": i, "url": u, "title": t, "indexable": ix, "word_count": w, "inlinks": il, "issue_count": ic}
                       for i, u, t, ix, w, il, ic in db.execute(
                           select(Page.id, Page.url, Page.title, Page.indexable, Page.word_count, Page.inlinks, Page.issue_count)
                           .where(Page.crawl_id == crawl.id, Page.is_html.is_(True)).limit(20000))]
    joined = mt.join_crawl(data.pop("pages"), crawl_pages)
    return {**data, **joined, "crawl_id": crawl.id if crawl else None}


# ----------------------------------------------------------------------------- AI
class ChatTurn(BaseModel):
    question: str = Field(max_length=800)
    answer: str = Field(max_length=1200)


class AITaskIn(BaseModel):
    task: str
    site_id: int | None = None
    crawl_id: int | None = None
    page_id: int | None = None
    rule_id: str | None = None
    keyword: str | None = Field(None, max_length=200)
    serp: dict[str, Any] | None = None  # result of /serp/analyze, passed back by the UI
    note: str = Field("", max_length=500)
    question: str = Field("", max_length=800)
    history: list[ChatTurn] = Field(default_factory=list, max_length=4)
    work_item_id: int | None = None
    cro_result_id: int | None = None


@router.get("/ai/status")
async def ai_status(user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    st = await ai.cached_status(get_setting(db, "ai"), refresh=True)
    st = dict(st)
    st["tasks"] = {k: {"label": v["label"], "needs": v["needs"]} for k, v in ai.TASKS.items()}
    return st


def _audit_context(db: Session, crawl: Crawl) -> dict:
    stats = crawl.stats or {}
    rules = sorted(((r, c) for r, c in (stats.get("issues_by_rule") or {}).items() if r in RULES),
                   key=lambda rc: (["critical", "high", "medium", "low"].index(RULES[rc[0]].severity), -rc[1]))
    return {"site_score": crawl.score, "urls_crawled": stats.get("total_urls"), "indexable_pages": stats.get("indexable_pages"),
            "issues_by_severity": stats.get("issues_by_severity"), "links": stats.get("links"), "redirects": stats.get("redirects"),
            "issues": [{"title": RULES[r].title, "severity": RULES[r].severity, "affected_urls": c, "fix": RULES[r].fix} for r, c in rules[:40]]}


def _page_context(db: Session, crawl: Crawl, page_id: int) -> dict:
    p = db.get(Page, page_id)
    if p is None or p.crawl_id != crawl.id:
        raise HTTPException(404, "Seite nicht gefunden")
    text = db.scalar(select(Page.text).where(Page.id == p.id)) or ""
    data = p.data or {}
    return {"url": p.url, "title": p.title, "meta_description": p.meta_description, "h1": p.h1, "word_count": p.word_count,
            "headings": [f"H{h['level']}: {h['text']}" for h in (data.get("headings") or [])[:40]],
            "existing_schema_types": [i.get("@type") for i in (data.get("jsonld") or []) if isinstance(i, dict)],
            "content_excerpt": text[:5000]}


def _prepare_ai_run(body: AITaskIn, user: User, db: Session) -> tuple[str, dict, int | None, dict]:
    if body.task not in ai.TASKS:
        raise HTTPException(404, "Unbekannte KI-Aufgabe")
    needs = ai.TASKS[body.task]["needs"]
    crawl = get_crawl_for(db, user, body.crawl_id) if body.crawl_id else None
    site = get_site_for(db, user, body.site_id) if body.site_id else (db.get(Site, crawl.site_id) if crawl else None)
    if site is not None and crawl is not None and crawl.site_id != site.id:
        raise HTTPException(400, "Crawl und Projekt gehören nicht zusammen")
    if crawl is None and site is not None:
        crawl = latest_crawl(db, site.id)
    data: dict[str, Any] = {}
    evidence = None
    source_metadata = {}
    if needs in ("audit", "issue", "page", "page_links", "gsc") and crawl is None and needs != "gsc":
        raise HTTPException(400, "Diese Aufgabe braucht einen abgeschlossenen Crawl")
    if needs == "project_chat":
        if body.site_id is None or site is None or not body.question.strip():
            raise HTTPException(422, "Wähle ein Projekt und gib eine Frage ein")
        if crawl and (crawl.competitor_id is not None or crawl.status != "completed"):
            raise HTTPException(422, "Für diese Frage ist ein abgeschlossener Projekt-Crawl erforderlich")
        data, sources, gaps = build_project_ai_context(db, site, crawl)
        # Keep the question and real evidence ahead of lower-priority conversational history.
        data = {"question": body.question.strip(), "sources": sources, "missing": gaps, **data,
                "prior_turns": [turn.model_dump() for turn in body.history]}
        source_metadata = {"sources": sources, "missing_sources": gaps}
    elif needs == "audit":
        data = {"site": site.url if site else None, "audit": _audit_context(db, crawl)}
        if site and body.task == "action_plan":
            ins = gsc.insights(db, site.id)
            if ins.get("has_data"):
                data["search_console"] = {"opportunities": ins["opportunities"][:15], "declining_queries": ins["declining_queries"][:15]}
    elif needs == "issue":
        if not body.rule_id or body.rule_id not in RULES:
            raise HTTPException(400, "rule_id is required")
        rows = db.execute(select(Issue.url, Issue.details).where(Issue.crawl_id == crawl.id, Issue.rule_id == body.rule_id).limit(10)).all()
        total = db.scalar(select(func.count()).select_from(Issue).where(Issue.crawl_id == crawl.id, Issue.rule_id == body.rule_id))
        rule = rule_dict(body.rule_id)
        evidence = explanation_evidence(rule)
        # Keep the curated source block before the potentially long crawl examples in the bounded prompt.
        data = {"explanation_evidence": evidence, "rule": rule, "affected_url_count": total,
                "examples": [{"url": u, "details": d} for u, d in rows]}
    elif needs == "page":
        if not body.page_id:
            raise HTTPException(400, "page_id is required")
        data = {"page": _page_context(db, crawl, body.page_id), "target_keyword": body.keyword}
    elif needs == "page_links":
        if not body.page_id:
            raise HTTPException(400, "page_id is required")
        target = _page_context(db, crawl, body.page_id)
        linked = set(db.scalars(select(Link.target_url).where(Link.crawl_id == crawl.id, Link.source_page_id == body.page_id)))
        cands = db.execute(select(Page.url, Page.title, Page.h1).where(Page.crawl_id == crawl.id, Page.indexable.is_(True), Page.id != body.page_id)
                           .order_by(Page.pagerank.desc()).limit(120)).all()
        data = {"target_page": target, "candidate_pages": [{"url": u, "title": t, "h1": h} for u, t, h in cands if u not in linked][:80]}
    elif needs == "competitors":
        if site is None:
            raise HTTPException(400, "site_id is required")
        data = comp_service.compact_ai_comparison(comp_service.compare(db, site))
    elif needs == "serp":
        if not body.serp or not body.keyword:
            raise HTTPException(400, "Zuerst eine SERP-Analyse ausführen, dann das Briefing anfordern")
        s = body.serp
        data = {"keyword": body.keyword, "intent": s.get("intent"), "summary": s.get("summary"), "heading_topics": (s.get("heading_topics") or [])[:20],
                "common_terms": (s.get("common_terms") or [])[:30], "questions": (s.get("questions") or [])[:15],
                "results": [{"position": r.get("position"), "title": r.get("title"), "url": r.get("url"), "word_count": r.get("word_count"),
                             "h2_count": r.get("h2_count")} for r in (s.get("results") or [])[:10]]}
    elif needs == "work_item":
        if site is None:
            raise HTTPException(400, "site_id is required")
        data = build_refresh_draft_context(db, site, crawl, body.work_item_id)
    elif needs == "cro_page":
        if not body.cro_result_id:
            raise HTTPException(400, "cro_result_id is required")
        row = db.get(CroPageResult, body.cro_result_id)
        run = db.get(CroRun, row.run_id) if row else None
        if row is None or run is None or (site is not None and run.site_id != site.id):
            raise HTTPException(404, "Prüfergebnis nicht gefunden")
        site = get_site_for(db, user, run.site_id)
        crawl = None  # only the stored check counts, not whatever was crawled since
        view = row.measurements.get("mobile") or row.measurements.get("desktop") or {}
        data = {"url": row.url, "title": row.title, "h1": row.h1,
                "findings": [{"viewport": viewport, "title": f["title"]} for viewport, found in row.findings.items()
                             for f in found if f["status"] == "issue"],
                "ctas": [cta["label"] for cta in (view.get("ctas") or [])[:20]],
                "first_view_text": view.get("first_view_text"), "page_text": row.page_text}
    elif needs == "gsc":
        if site is None:
            raise HTTPException(400, "site_id is required")
        ins = gsc.insights(db, site.id)
        if not ins.get("has_data") or not ins.get("dated"):
            raise HTTPException(400, "Diese Aufgabe braucht datierte Search-Console-Daten für zwei Vergleichszeiträume")
        data = {"window_days": ins["window_days"], "declining_queries": ins["declining_queries"][:25], "declining_pages": ins["declining_pages"][:15],
                "lost_queries": ins["lost_queries"][:15]}
        if crawl:
            urls = [d["key"] for d in ins["declining_pages"][:15]]
            found = db.execute(select(Issue.url, Issue.rule_id).where(Issue.crawl_id == crawl.id, Issue.url.in_(urls), Issue.severity.in_(("critical", "high")))).all()
            data["audit_findings_on_declining_pages"] = [{"url": u, "issue": RULES[r].title} for u, r in found if r in RULES]
    metadata = {
        "task": body.task,
        **source_metadata,
        "context": {
            "crawl_id": crawl.id if crawl else None,
            "rule_id": body.rule_id,
            "page_id": body.page_id,
            **({"work_item_id": body.work_item_id} if needs == "work_item" else {}),
            **({"cro_result_id": body.cro_result_id} if needs == "cro_page" else {}),
            "prompt_version": ai.PROMPT_VERSION,
            "source_digest": hashlib.sha256(json.dumps(data, sort_keys=True, default=str).encode()).hexdigest(),
        },
        **({"explanation_evidence": evidence} if evidence is not None else {}),
        "grounding": "Aus den in der App angezeigten Daten zum gewählten Element erstellt. Vor dem Handeln prüfen; ein Sprachmodell kann sich irren.",
    }
    if "portfolio_coverage" in data:
        metadata["portfolio_coverage"] = data["portfolio_coverage"]
    prompt, trimmed = ai.build_prompt_with_report(body.task, data, body.note)
    if trimmed:
        metadata["context_trimmed"] = trimmed
    return prompt, metadata, site.id if site is not None else None, data


def _evidence_check(task: str, answer: str, data: dict, metadata: dict) -> dict:
    """For project answers: figures and [S#] citations that the supplied data does not back."""
    if task != "project_chat":
        return {}
    ids = [source["id"] for source in metadata.get("sources", []) if source.get("id")]
    return {"evidence_check": grounding_report(answer, data, ids)}


async def _checked_model(cfg: dict, profile: str) -> None:
    """Refuse a run whose model the provider's catalog does not list. Unknown availability is allowed."""
    if await ai.model_available(cfg) is False:
        label = "Standardmodell" if profile == "default" else f"Profil „{profile}“"
        raise HTTPException(422, f"Das Modell „{cfg.get('model')}“ ({label}) ist beim KI-Anbieter nicht verfügbar. "
                                 "In den Einstellungen ein vorhandenes Modell wählen; es wird kein anderes Modell ersatzweise genutzt.")


def _run_identity(cfg: dict, profile: str) -> dict:
    note = ai.billing_note(cfg)
    return {"provider": cfg.get("provider"), "model": cfg.get("model"), "profile": profile,
            **({"billing_note": note} if note else {})}


@router.post("/ai/run")
async def ai_run(body: AITaskIn, user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    """Compatibility endpoint for existing synchronous API clients."""
    prompt, metadata, _site_id, data = _prepare_ai_run(body, user, db)
    cfg, profile = ai.task_configuration(get_setting(db, "ai"), body.task)
    await _checked_model(cfg, profile)
    try:
        async with ai.provider_slot(wait_seconds=get_settings().ai_run_wait_seconds):
            completion = await ai.complete_with_metadata(cfg, prompt)
    except ai.AIBusyError as exc:
        raise HTTPException(429, str(exc)) from exc
    except ai.AIError as exc:
        raise HTTPException(400, str(exc)) from exc
    return {**metadata, "output": completion.text, "truncated": completion.truncated, **_run_identity(cfg, profile),
            **_evidence_check(body.task, completion.text, data, metadata)}


@router.post("/ai/jobs", status_code=202)
async def start_ai_job(body: AITaskIn, user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    prompt, metadata, site_id, data = _prepare_ai_run(body, user, db)
    cfg, profile = ai.task_configuration(get_setting(db, "ai"), body.task)
    if cfg.get("provider", "none") == "none":
        raise HTTPException(400, "Kein KI-Anbieter eingerichtet (Einstellungen → KI-Anbieter).")
    await _checked_model(cfg, profile)
    timeout = get_settings().ai_timeout_seconds
    controls = {key: cfg.get(key) for key in ("provider", "model", "temperature", "max_output_tokens", "stream_responses")}
    request_key = json.dumps([site_id, body.model_dump(mode="json"), controls], sort_keys=True)
    dedupe_key = hashlib.sha256(request_key.encode()).hexdigest()

    async def perform(ctx: JobContext) -> dict:
        if ai.slots_busy():
            ctx.update(message="Wartet auf einen freien KI-Platz", force=True)
        async with ai.provider_slot():
            return await ask(ctx)

    async def ask(ctx: JobContext) -> dict:
        ctx.update(message="KI-Anbieter wird gefragt", force=True)
        first_partial = True
        partial = ""
        fallback = False

        def publish_partial(answer: str) -> None:
            nonlocal first_partial, partial
            partial = answer
            ctx.update(message="Teilantwort verfügbar", partial_output=answer, force=first_partial)
            first_partial = False

        def stopped(reason: str) -> None:
            # Whatever was streamed stays visible after a stop, marked as incomplete, never as an answer.
            if partial:
                ctx.result_on_stop = {**metadata, "partial_output": partial, "incomplete": True,
                                      "stop_reason": reason, **_run_identity(cfg, profile)}

        async def generate() -> ai.Completion:
            nonlocal fallback
            if cfg.get("stream_responses") != "true":
                return await ai.complete_with_metadata(cfg, prompt)
            try:
                return await ai.stream_completion(cfg, prompt, publish_partial)
            except ai.StreamingUnsupported:
                if partial:
                    raise
                # Same provider and model, once, without streaming. Never another model or provider.
                fallback = True
                ctx.update(message="Anbieter ohne Streaming – vollständige Antwort wird abgewartet", force=True)
                return await ai.complete_with_metadata(cfg, prompt)

        try:
            completion = await asyncio.wait_for(generate(), timeout=timeout)
        except asyncio.CancelledError:
            stopped("cancelled")
            raise
        except TimeoutError:
            stopped("timeout")
            raise RuntimeError(f"Der KI-Anbieter hat innerhalb von {timeout} Sekunden nicht geantwortet.") from None
        except ai.StreamEnded:
            stopped("stream_ended")
            raise RuntimeError("Der Antwortstrom des KI-Anbieters endete ohne Abschluss.") from None
        except Exception:
            stopped("provider_error")
            # Provider failures can carry URLs, tokens or response bodies. Log only the local message.
            raise RuntimeError("Die KI-Anfrage ist fehlgeschlagen. Prüfe Anbieter, Modell und Verbindung.") from None
        return {**metadata, "output": completion.text, "truncated": completion.truncated, **_run_identity(cfg, profile),
                **({"streaming_fallback": True} if fallback else {}), **_evidence_check(body.task, completion.text, data, metadata)}

    try:
        job_id = jobs.start("ai", perform, owner_id=user.id, site_id=site_id, dedupe_key=dedupe_key)
    except JobLimitError as exc:
        raise HTTPException(429, str(exc)) from exc
    return {"job_id": job_id}


def _saved_ai_jobs(site_id: int, owner_id: int):
    return (
        Job.site_id == site_id, Job.owner_id == owner_id, Job.kind == "ai",
        Job.status == "completed", Job.result["output"].as_string().is_not(None),
    )


@router.get("/sites/{site_id}/ai/results")
def saved_ai_results(
    site_id: int,
    rule_id: str | None = Query(None, max_length=100),
    page: int = Query(1, ge=1),
    per_page: int = Query(20, ge=1, le=50),
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
) -> dict:
    get_site_for(db, user, site_id)
    scope = _saved_ai_jobs(site_id, user.id)
    if rule_id:
        scope += (Job.result["context"]["rule_id"].as_string() == rule_id,)
    total = db.scalar(select(func.count()).select_from(Job).where(*scope))
    current = latest_crawl(db, site_id)
    rows = db.scalars(select(Job).where(*scope).order_by(Job.id.desc()).offset((page - 1) * per_page).limit(per_page))
    return {
        "total": total,
        "items": [_saved_ai_result(job, current.id if current else None) for job in rows],
    }


def _saved_ai_result(job: Job, latest_crawl_id: int | None) -> dict:
    context = job.result.get("context", {})
    outdated = (
        context.get("prompt_version") != ai.PROMPT_VERSION
        or (context.get("crawl_id") is not None and context["crawl_id"] != latest_crawl_id)
    )
    return {
        "id": job.id, "site_id": job.site_id, "finished_at": job.finished_at.isoformat() if job.finished_at else None,
        "outdated": outdated, "result": job.result,
    }


@router.get("/sites/{site_id}/ai/results/expiry")
def preview_expired_ai_results(
    site_id: int, older_than_days: int = Query(ge=1, le=3650),
    user: User = Depends(current_user), db: Session = Depends(get_db),
) -> dict:
    get_site_for(db, user, site_id)
    cutoff = utcnow() - timedelta(days=older_than_days)
    count = db.scalar(select(func.count()).select_from(Job).where(
        *_saved_ai_jobs(site_id, user.id), Job.finished_at < cutoff,
    ))
    return {"count": count, "cutoff": cutoff.replace(tzinfo=UTC).isoformat()}


@router.delete("/sites/{site_id}/ai/results/expiry")
def delete_expired_ai_results(
    site_id: int, before: AwareDatetime,
    user: User = Depends(current_user), db: Session = Depends(get_db),
) -> dict:
    get_site_for(db, user, site_id)
    cutoff = before.astimezone(UTC).replace(tzinfo=None)
    if cutoff > utcnow() - timedelta(days=1):
        raise HTTPException(422, "Aufbewahrung schützt Ergebnisse aus den letzten 24 Stunden.")
    operation = db.execute(update(Job).where(
        *_saved_ai_jobs(site_id, user.id), Job.finished_at < cutoff,
    ).values(result={}).execution_options(synchronize_session=False))
    db.commit()
    return {"deleted": operation.rowcount}


@router.delete("/sites/{site_id}/ai/results/{job_id}", status_code=204)
def delete_saved_ai_result(
    site_id: int, job_id: int,
    user: User = Depends(current_user), db: Session = Depends(get_db),
) -> None:
    get_site_for(db, user, site_id)
    job = db.scalar(select(Job).where(Job.id == job_id, *_saved_ai_jobs(site_id, user.id)))
    if job is None:
        raise HTTPException(404, "KI-Ergebnis nicht gefunden")
    # Keep the job's operational status, but remove output, context and evidence.
    job.result = {}
    db.commit()
