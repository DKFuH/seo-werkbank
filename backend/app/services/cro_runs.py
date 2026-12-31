"""Run CRO page checks in a background job and store findings and first-screen screenshots."""
from __future__ import annotations

import asyncio
import logging
import shutil
from pathlib import Path
from urllib.parse import urlsplit

from sqlalchemy import delete, select, update
from sqlalchemy.orm import Session

from ..config import get_settings
from ..crawler.fetcher import Fetcher
from ..crawler.render import playwright_available
from ..crawler.robots import RobotsRules
from ..crawler.viewport_check import VIEWPORTS, ViewportChecker
from ..db import session_scope
from ..integrations.matomo import norm_url
from ..jobs import JobContext, jobs
from ..models import CroPageResult, CroRun, Page, Site, utcnow
from .cro_rules import evaluate
from .page_traffic import page_traffic

log = logging.getLogger("seo.cro")

ACTIVE = ("queued", "running")
KEEP_RUNS = 3
TRAFFIC_DAYS = 90
PAGE_TEXT_CHARS = 8000
VIEWPORT_LABELS = {"mobile": "Handy", "desktop": "Desktop"}

__all__ = ["playwright_available"]  # re-exported so the API and tests share one switch


def site_folder(site_id: int) -> Path:
    return get_settings().data_path / "cro" / str(int(site_id))


def screenshot_path(site_id: int, run_id: int, result_id: int, viewport: str) -> Path:
    if viewport not in VIEWPORTS:
        raise ValueError("unknown viewport")
    return site_folder(site_id) / str(int(run_id)) / f"{int(result_id)}-{viewport}.jpg"


def remove_site_files(site_id: int) -> None:
    shutil.rmtree(site_folder(site_id), ignore_errors=True)


def has_active_run(db: Session, site_id: int) -> bool:
    """Also closes runs whose job ended before it could record that itself (cancelled while queued)."""
    active = False
    for run in db.execute(select(CroRun.id, CroRun.job_id).where(CroRun.site_id == site_id, CroRun.status.in_(ACTIVE))):
        if run.job_id is not None and jobs.is_active(run.job_id):
            active = True
            continue
        # Conditional, so a run that finished in the meantime keeps its real status.
        db.execute(update(CroRun).where(CroRun.id == run.id, CroRun.status.in_(ACTIVE))
                   .values(status="cancelled", finished_at=utcnow()))
        db.commit()
    return active


async def robots_allowed(fetcher: Fetcher, url: str, cache: dict[str, RobotsRules]) -> bool:
    """Same reading of robots.txt as the crawler (``CrawlEngine.robots_for``)."""
    parts = urlsplit(url)
    origin = f"{parts.scheme}://{parts.netloc}"
    if origin not in cache:
        res = await fetcher.fetch_following(f"{origin}/robots.txt", max_body=512 * 1024)
        status = res.status if res.status is not None else 599
        text = res.body.decode("utf-8", "replace") if res.status == 200 else ""
        if "<html" in text[:500].lower():
            status, text = 404, ""  # soft 404 page served for robots.txt
        cache[origin] = RobotsRules(text, status)
    return cache[origin].allowed(url, get_settings().user_agent)


def _finish(run_id: int, status: str, **fields) -> None:
    with session_scope() as db:
        if run := db.get(CroRun, run_id):
            run.status, run.finished_at = status, utcnow()
            for key, value in fields.items():
                setattr(run, key, value)


def _prune(site_id: int) -> None:
    with session_scope() as db:
        kept = db.scalars(select(CroRun.id).where(CroRun.site_id == site_id, CroRun.status == "completed")
                          .order_by(CroRun.id.desc()).limit(KEEP_RUNS)).all()
        if len(kept) < KEEP_RUNS:
            return
        old = db.scalars(select(CroRun.id).where(CroRun.site_id == site_id, CroRun.id < kept[-1])).all()
        db.execute(delete(CroRun).where(CroRun.id.in_(old)))
    for run_id in old:
        shutil.rmtree(site_folder(site_id) / str(run_id), ignore_errors=True)


async def _check_page(checker: ViewportChecker, url: str) -> tuple[dict, dict, dict[str, bytes], str | None]:
    findings, measurements, shots, errors = {}, {}, {}, {}
    for viewport in VIEWPORTS:
        result = await checker.check(url, viewport)
        if result.error or result.measurements is None:
            errors[viewport] = result.error or "Seite konnte nicht geprüft werden"
            continue
        measurements[viewport] = result.measurements
        findings[viewport] = evaluate(result.measurements, viewport)
        if result.screenshot:
            shots[viewport] = result.screenshot
    if len(set(errors.values())) == 1 and len(errors) == len(VIEWPORTS):
        error = next(iter(errors.values()))
    else:
        error = " · ".join(f"{VIEWPORT_LABELS[v]}: {text}" for v, text in errors.items()) or None
    return findings, measurements, shots, error


async def execute_run(run_id: int, owner_id: int, ctx: JobContext) -> dict:
    try:
        return await _execute(run_id, owner_id, ctx)
    except asyncio.CancelledError:
        _finish(run_id, "cancelled")
        raise
    except Exception as exc:
        log.warning("CRO run %s failed: %s", run_id, exc)
        _finish(run_id, "failed", error=str(exc)[:500])
        raise


async def _execute(run_id: int, owner_id: int, ctx: JobContext) -> dict:
    with session_scope() as db:
        run = db.get(CroRun, run_id)
        site = db.scalar(select(Site).where(Site.id == run.site_id, Site.owner_id == owner_id)) if run else None
        if site is None:
            raise ValueError("Website nicht gefunden")
        run.status = "running"
        site_id, site_url, urls, source = site.id, site.url, run.config["urls"], run.config["source"]
        pages = {p.url: (p.title, p.h1, (p.text or "")[:PAGE_TEXT_CHARS]) for p in db.scalars(
            select(Page).where(Page.crawl_id == run.crawl_id, Page.url.in_(urls)))}
    ctx.update(0.02, "Besucherdaten werden geladen", force=True)
    traffic = await page_traffic(owner_id, site_id, site_url, source, TRAFFIC_DAYS)
    folder = site_folder(site_id) / str(run_id)
    shutil.rmtree(folder, ignore_errors=True)
    folder.mkdir(parents=True)
    settings = get_settings()
    robots: dict[str, RobotsRules] = {}
    failed = 0
    checker = ViewportChecker(settings.user_agent, settings.allow_private_networks)
    try:
        try:
            await checker.start()
        except Exception as exc:
            log.warning("browser start failed: %s", exc)
            raise RuntimeError("Der Browser konnte nicht gestartet werden. Playwright und Chromium prüfen.") from None
        async with Fetcher() as fetcher:
            for index, url in enumerate(urls):
                ctx.update(0.05 + 0.9 * index / len(urls), f"Seite {index + 1} von {len(urls)} wird geprüft", force=True)
                if await robots_allowed(fetcher, url, robots):
                    findings, measurements, shots, error = await _check_page(checker, url)
                else:
                    findings, measurements, shots, error = {}, {}, {}, "Durch robots.txt gesperrt"
                failed += error is not None
                title, h1, text = pages.get(url, (None, None, ""))
                visits = traffic.values.get(norm_url(url), 0.0) if traffic.values else None
                with session_scope() as db:
                    row = CroPageResult(run_id=run_id, url=url, title=title, h1=h1, visits=visits, findings=findings,
                                        measurements=measurements, page_text=text, error=error)
                    db.add(row)
                    db.flush()
                    for viewport, image in shots.items():
                        screenshot_path(site_id, run_id, row.id, viewport).write_bytes(image)
    finally:
        await checker.close()
    _finish(run_id, "completed", summary={
        "pages": len(urls), "pages_with_errors": failed, "source": traffic.source, "metric": traffic.metric,
        "days": traffic.days, "warnings": traffic.warnings})
    _prune(site_id)
    return {"run_id": run_id, "pages": len(urls)}
