"""CRO page check: choose pages, run the browser check, read findings and screenshots."""
from __future__ import annotations

import time
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import get_db
from ..integrations.matomo import norm_url
from ..jobs import JobContext, jobs
from ..models import CroPageResult, CroRun, Page, User
from ..security.auth import current_user, get_site_for
from ..services import cro_runs
from ..services.cro_context import RULE_REVISION, compare_findings
from ..services.page_traffic import Traffic, TrafficSource
from .deps import latest_crawl

router = APIRouter(tags=["cro"])
MAX_PAGES = 25
TRAFFIC_TTL_S = 120
TRAFFIC_TIMEOUT_S = 20
_traffic_cache: dict[tuple, tuple[float, Traffic]] = {}


async def _cached_traffic(owner_id: int, site_id: int, site_url: str, source: TrafficSource) -> Traffic:
    """Searching the page list must not query the analytics provider again, least of all one that is down."""
    now = time.monotonic()
    for key in [k for k, (at, _) in _traffic_cache.items() if now - at > TRAFFIC_TTL_S]:
        del _traffic_cache[key]
    key = (owner_id, site_id, site_url, source)
    if key not in _traffic_cache:
        traffic = await cro_runs.page_traffic(owner_id, site_id, site_url, source, cro_runs.TRAFFIC_DAYS,
                                              timeout_s=TRAFFIC_TIMEOUT_S)
        _traffic_cache[key] = (time.monotonic(), traffic)
        return traffic
    return _traffic_cache[key][1]


class RunIn(BaseModel):
    urls: list[str] = Field(min_length=1, max_length=MAX_PAGES)
    source: TrafficSource = "auto"
    device_focus: Literal["neutral", "mobile", "desktop"] = "neutral"
    dynamic_wait_seconds: Literal[0, 10, 45] = 0
    page_intents: dict[str, Literal["informational", "commercial", "transactional", "navigational", "unknown"]] = Field(default_factory=dict, max_length=MAX_PAGES)


def _run_out(run: CroRun) -> dict:
    return {"id": run.id, "crawl_id": run.crawl_id, "job_id": run.job_id, "status": run.status,
            "summary": run.summary or {}, "error": run.error, "created_at": run.created_at.isoformat(),
            "finished_at": run.finished_at.isoformat() if run.finished_at else None}


def _eligible(crawl_id: int):
    return (Page.crawl_id == crawl_id, Page.is_html.is_(True), Page.indexable.is_(True))


@router.get("/sites/{site_id}/cro/candidates")
async def candidates(site_id: int, source: TrafficSource = "auto", q: str = Query("", max_length=200),
                     limit: int = Query(100, ge=1, le=500),
                     user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    site = get_site_for(db, user, site_id)
    owner_id, site_url = user.id, site.url
    db.rollback()  # hand the connection back while an external provider answers
    traffic = await _cached_traffic(owner_id, site_id, site_url, source)
    crawl = latest_crawl(db, site_id)
    pages: dict[str, dict] = {}
    if crawl:
        stmt = select(Page.url, Page.title, Page.inlinks).where(*_eligible(crawl.id))
        if q.strip():
            stmt = stmt.where(Page.url.icontains(q.strip(), autoescape=True) | Page.title.icontains(q.strip(), autoescape=True))
        for url, title, inlinks in db.execute(stmt):
            key = norm_url(url)
            # Tracking parameters and trailing slashes describe the same page: offer the shortest address once.
            if key not in pages or len(url) < len(pages[key]["url"]):
                pages[key] = {"url": url, "title": title, "inlinks": inlinks,
                              "visits": traffic.values.get(key, 0.0) if traffic.values else None}
    items = sorted(pages.values(), key=lambda p: (-(p["visits"] or 0), -p["inlinks"], p["url"]))[:limit]
    return {"source": traffic.source, "metric": traffic.metric, "days": traffic.days, "warnings": traffic.warnings,
            "browser_available": cro_runs.playwright_available(), "crawl_id": crawl.id if crawl else None,
            "total": len(pages), "items": items}


@router.post("/sites/{site_id}/cro/runs", status_code=202)
async def create_run(site_id: int, body: RunIn, user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    site = get_site_for(db, user, site_id)
    if not cro_runs.playwright_available():
        raise HTTPException(409, "Für den Seitencheck müssen Playwright und Chromium installiert sein.")
    crawl = latest_crawl(db, site.id)
    if crawl is None:
        raise HTTPException(409, "Zuerst einen Website-Crawl abschließen.")
    urls = list(dict.fromkeys(body.urls))
    found = set(db.scalars(select(Page.url).where(*_eligible(crawl.id), Page.url.in_(urls))))
    if missing := [url for url in urls if url not in found]:
        raise HTTPException(422, f"Nur indexierbare Seiten des letzten Crawls sind prüfbar. Nicht gefunden: {missing[0][:200]}")
    if cro_runs.has_active_run(db, site.id):
        raise HTTPException(409, "Für diese Website läuft bereits ein Seitencheck.")
    if set(body.page_intents) - set(urls):
        raise HTTPException(422, "Suchintentionen nur für ausgewählte Seiten angeben.")
    run = CroRun(site_id=site.id, crawl_id=crawl.id, status="queued", config={
        "urls": urls, "source": body.source, "device_focus": body.device_focus,
        "dynamic_wait_seconds": body.dynamic_wait_seconds, "page_intents": body.page_intents})
    owner_id = user.id

    async def task(ctx: JobContext) -> dict:
        return await cro_runs.execute_run(run_id, owner_id, ctx)

    # The task first runs when this coroutine yields, so the row is stored with its job id before that.
    run.job_id = jobs.start("cro_check", task, owner_id=owner_id, site_id=site.id)
    try:
        db.add(run)
        db.commit()
        run_id = run.id
    except Exception:
        jobs.cancel(run.job_id)
        raise
    return _run_out(run)


@router.get("/sites/{site_id}/cro/runs")
def list_runs(site_id: int, refresh: bool = True, user: User = Depends(current_user), db: Session = Depends(get_db)) -> list[dict]:
    site = get_site_for(db, user, site_id)
    if refresh:
        cro_runs.has_active_run(db, site.id)
    return [_run_out(run) for run in db.scalars(
        select(CroRun).where(CroRun.site_id == site.id).order_by(CroRun.id.desc()).limit(20))]


@router.get("/sites/{site_id}/cro/runs/{run_id}")
def get_run(site_id: int, run_id: int, refresh: bool = True, user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    site = get_site_for(db, user, site_id)
    if refresh:
        cro_runs.has_active_run(db, site.id)
    run = db.scalar(select(CroRun).where(CroRun.id == run_id, CroRun.site_id == site.id))
    if run is None:
        raise HTTPException(404, "Seitencheck nicht gefunden")
    rows = db.scalars(select(CroPageResult).where(CroPageResult.run_id == run.id)).all()
    rows = sorted(rows, key=lambda r: (r.visits is None, -(r.visits or 0), r.id))
    previous = None
    if run.status == "completed" and (run.summary or {}).get("rule_revision") == RULE_REVISION:
        previous = db.scalar(select(CroRun).where(CroRun.site_id == site.id, CroRun.id < run.id,
                             CroRun.status == "completed").order_by(CroRun.id.desc()).limit(1))
        if previous is not None and (previous.summary or {}).get("rule_revision") != RULE_REVISION:
            previous = None
    prior_rows = {r.url: r for r in db.scalars(select(CroPageResult).where(CroPageResult.run_id == previous.id))} if previous else {}
    same_dynamic = previous is not None and (previous.summary or {}).get("dynamic_wait_seconds") == (run.summary or {}).get("dynamic_wait_seconds")
    return {**_run_out(run), "comparison_run_id": previous.id if previous else None, "items": [
        {"id": r.id, "url": r.url, "title": r.title, "visits": r.visits, "findings": r.findings, "error": r.error,
         "comparison": compare_findings(prior_rows[r.url].findings, r.findings, same_dynamic=same_dynamic)
                       if r.url in prior_rows and not r.error and not prior_rows[r.url].error else None}
        for r in rows]}


@router.get("/sites/{site_id}/cro/results/{result_id}/screenshot/{viewport}")
def screenshot(site_id: int, result_id: int, viewport: Literal["mobile", "desktop"],
               user: User = Depends(current_user), db: Session = Depends(get_db)) -> FileResponse:
    site = get_site_for(db, user, site_id)
    run_id = db.scalar(select(CroPageResult.run_id).join(CroRun, CroRun.id == CroPageResult.run_id).where(
        CroPageResult.id == result_id, CroRun.site_id == site.id))
    path = cro_runs.screenshot_path(site.id, run_id, result_id, viewport) if run_id else None
    if path is None or not path.is_file():
        raise HTTPException(404, "Screenshot nicht gefunden")
    return FileResponse(path, media_type="image/jpeg", headers={"Cache-Control": "private, max-age=3600"})
