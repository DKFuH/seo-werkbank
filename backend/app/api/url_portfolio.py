"""Persisted URL-portfolio audits combining crawl and measured performance data."""
from __future__ import annotations

from collections import defaultdict
from datetime import timedelta
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.encoders import jsonable_encoder
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from sqlalchemy import delete, func, insert, select
from sqlalchemy.orm import Session

from ..db import get_db, session_scope
from ..jobs import JobContext, jobs
from ..keywords.intent import normalize
from ..models import Backlink, Crawl, GscRow, Page, SeoWorkItem, Site, UrlPortfolioRow, UrlPortfolioRun, User, utcnow
from ..reports.exports import to_csv, to_xlsx
from ..security.auth import current_user, get_site_for
from ..services import query_intents
from ..services.page_traffic import load_analytics
from ..services.url_portfolio import build_url_portfolio
from .deps import download, latest_crawl, page_params
from .rank_gsc import _enrich_intent_page_review
from .search_performance import _preferred_google_source

router = APIRouter(tags=["url-portfolio"])
Benchmark = Literal["site", "directory", "page_type"]


class RunIn(BaseModel):
    crawl_id: int | None = Field(None, ge=1)
    gsc_days: int = Field(90, ge=7, le=480)
    analytics_days: int = Field(180, ge=7, le=365)
    analytics_source: Literal["auto", "none", "matomo", "ga4"] = "auto"


def _run_for(db: Session, user: User, run_id: int) -> UrlPortfolioRun:
    run = db.get(UrlPortfolioRun, run_id)
    if run is None:
        raise HTTPException(404, "URL-Portfolio-Lauf nicht gefunden")
    get_site_for(db, user, run.site_id)
    return run


def _run_out(run: UrlPortfolioRun) -> dict:
    return {
        "id": run.id, "site_id": run.site_id, "crawl_id": run.crawl_id, "job_id": run.job_id,
        "status": run.status, "config": run.config or {}, "summary": run.summary or {},
        "medians": run.medians or {}, "error": run.error,
        "created_at": run.created_at.isoformat(),
        "finished_at": run.finished_at.isoformat() if run.finished_at else None,
    }


def _load_pages(db: Session, crawl_id: int) -> list[dict]:
    return [{
        "page_id": page.id, "url": page.url, "status_code": page.status_code, "is_html": page.is_html,
        "indexable": page.indexable, "canonical": page.canonical, "redirect_to": page.redirect_to,
        "word_count": page.word_count, "inlinks": page.inlinks, "data": page.data or {},
    } for page in db.scalars(select(Page).where(Page.crawl_id == crawl_id).order_by(Page.id))]


def _load_gsc(db: Session, site_id: int, days: int) -> tuple[dict[str, dict], dict]:
    base = [GscRow.site_id == site_id, GscRow.dataset == "query_page", GscRow.page.is_not(None)]
    sources = {name: count for name, count in db.execute(
        select(GscRow.source, func.count()).where(*base).group_by(GscRow.source))}
    source = "api" if sources.get("api") else "csv" if sources.get("csv") else None
    if source is None:
        return {}, {"available": False, "source": None, "days": days}
    scope = [*base, GscRow.source == source]
    end = db.scalar(select(func.max(GscRow.day)).where(*scope))
    start = end - timedelta(days=days - 1) if end else None
    if start:
        scope.append(GscRow.day.between(start, end))
    rows = db.execute(select(GscRow.page, func.sum(GscRow.clicks), func.sum(GscRow.impressions))
                      .where(*scope).group_by(GscRow.page)).all()
    return ({url: {"clicks": float(clicks or 0), "impressions": float(impressions or 0)}
             for url, clicks, impressions in rows},
            {"available": True, "source": source, "days": days,
             "start": start.isoformat() if start else None, "end": end.isoformat() if end else None})


def _load_backlinks(db: Session, site_id: int) -> tuple[dict[str, dict], bool]:
    total = db.scalar(select(func.count()).select_from(Backlink).where(Backlink.site_id == site_id)) or 0
    rows = db.execute(select(Backlink.target_url, Backlink.source_domain, Backlink.status).where(
        Backlink.site_id == site_id, Backlink.target_url.is_not(None))).all()
    grouped: dict[str, dict[str, set[str]]] = defaultdict(lambda: {"live": set(), "unverified": set()})
    for target, domain, status in rows:
        if not target or not domain or status == "lost":
            continue
        grouped[target]["live" if status == "live" else "unverified"].add(domain.lower())
    return ({url: {"live": len(values["live"]), "unverified": len(values["unverified"])}
             for url, values in grouped.items()}, total > 0)


async def _execute_run(run_id: int, owner_id: int, ctx: JobContext) -> dict:
    try:
        with session_scope() as db:
            run = db.get(UrlPortfolioRun, run_id)
            if run is None:
                return {}
            run.status = "running"
            site = db.scalar(select(Site).where(Site.id == run.site_id, Site.owner_id == owner_id))
            if site is None:
                raise ValueError("Website nicht gefunden")
            pages = _load_pages(db, run.crawl_id)
            gsc, gsc_meta = _load_gsc(db, run.site_id, int(run.config["gsc_days"]))
            backlinks, backlink_coverage = _load_backlinks(db, run.site_id)
            site_url = site.url
            config = dict(run.config)
        ctx.update(0.25, "Crawl-, GSC- und Backlinkdaten geladen", force=True)
        analytics, analytics_meta = await load_analytics(owner_id, run.site_id, site_url,
                                                         config["analytics_source"], int(config["analytics_days"]))
        ctx.update(0.55, "URL-Kennzahlen werden bewertet", force=True)
        result = build_url_portfolio(pages, gsc, analytics, backlinks,
                                     backlink_coverage=backlink_coverage)
        payload = []
        for row in result["rows"]:
            payload.append({
                "run_id": run_id, "page_id": row.get("page_id"), "url": row["url"],
                "directory": row["directory"], "page_type": row["page_type"],
                "status_code": row.get("status_code"), "indexable": bool(row.get("indexable")),
                "age_bucket": row["age_bucket"], "content_date": row.get("content_date"),
                "content_date_source": row.get("content_date_source"), "word_count": row["word_count"],
                "inlinks": row["inlinks"], "gsc_clicks": row["gsc_clicks"],
                "gsc_impressions": row["gsc_impressions"], "analytics_sessions": row["analytics_sessions"],
                "backlinks_live": row["backlinks_live"], "backlinks_unverified": row["backlinks_unverified"],
                "interest": row.get("interest"), "scores": row["scores"], "todo_code": row["todo_code"],
                "todo": row["todo"], "todo_rule": row["todo_rule"], "data_complete": row["data_complete"],
            })
        with session_scope() as db:
            db.execute(delete(UrlPortfolioRow).where(UrlPortfolioRow.run_id == run_id))
            for offset in range(0, len(payload), 2000):
                db.execute(insert(UrlPortfolioRow), payload[offset: offset + 2000])
            run = db.get(UrlPortfolioRun, run_id)
            if run:
                run.status = "completed"
                run.summary = {**result["summary"], "mode": result["mode"], "gsc": gsc_meta,
                               "analytics": analytics_meta, "backlink_coverage": backlink_coverage,
                               "cohort_sizes": result["cohort_sizes"]}
                run.medians = result["medians"]
                run.finished_at = utcnow()
        ctx.update(0.95, "Ergebnisse werden gespeichert", force=True)
        return {"run_id": run_id, "rows": len(payload), "mode": result["mode"]}
    except Exception as exc:
        with session_scope() as db:
            run = db.get(UrlPortfolioRun, run_id)
            if run:
                run.status, run.error, run.finished_at = "failed", f"{type(exc).__name__}: {exc}", utcnow()
        raise


@router.post("/sites/{site_id}/url-portfolio/runs", status_code=202)
async def create_run(site_id: int, body: RunIn, user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    site = get_site_for(db, user, site_id)
    crawl = db.get(Crawl, body.crawl_id) if body.crawl_id else latest_crawl(db, site.id)
    if crawl is None or crawl.site_id != site.id or crawl.competitor_id is not None:
        raise HTTPException(404, "Crawl nicht gefunden")
    if crawl.status != "completed":
        raise HTTPException(409, "Nur abgeschlossene Crawls können bewertet werden")
    config = body.model_dump()
    config["crawl_id"] = crawl.id
    run = UrlPortfolioRun(site_id=site.id, crawl_id=crawl.id, status="queued", config=config)
    db.add(run)
    db.commit()
    db.refresh(run)
    run_id, owner_id = run.id, user.id

    async def task(ctx: JobContext):
        return await _execute_run(run_id, owner_id, ctx)

    job_id = jobs.start("url_portfolio", task, owner_id=user.id, site_id=site.id)
    run.job_id = job_id
    db.commit()
    return _run_out(run)


@router.get("/sites/{site_id}/url-portfolio/runs")
def list_runs(site_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)) -> list[dict]:
    site = get_site_for(db, user, site_id)
    rows = db.scalars(select(UrlPortfolioRun).where(UrlPortfolioRun.site_id == site.id)
                      .order_by(UrlPortfolioRun.id.desc()).limit(50)).all()
    return [_run_out(row) for row in rows]


@router.get("/sites/{site_id}/url-portfolio/runs/{run_id}")
def get_run(site_id: int, run_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    get_site_for(db, user, site_id)
    run = _run_for(db, user, run_id)
    if run.site_id != site_id:
        raise HTTPException(404, "URL-Portfolio-Lauf nicht gefunden")
    return _run_out(run)


def _row_out(row: UrlPortfolioRow, benchmark: Benchmark) -> dict:
    return {
        "id": row.id, "page_id": row.page_id, "work_item_id": row.work_item_id, "url": row.url,
        "directory": row.directory, "page_type": row.page_type, "status_code": row.status_code,
        "indexable": row.indexable, "age_bucket": row.age_bucket, "content_date": row.content_date,
        "content_date_source": row.content_date_source, "word_count": row.word_count, "inlinks": row.inlinks,
        "gsc_clicks": row.gsc_clicks, "gsc_impressions": row.gsc_impressions,
        "analytics_sessions": row.analytics_sessions, "backlinks_live": row.backlinks_live,
        "backlinks_unverified": row.backlinks_unverified, "interest": row.interest,
        "score": (row.scores or {}).get(benchmark) or {}, "scores": row.scores or {},
        "todo_code": row.todo_code, "todo": row.todo, "todo_rule": row.todo_rule,
        "data_complete": row.data_complete,
    }


def _filtered_rows(db: Session, run_id: int, q: str | None, todo: str | None, age: str | None,
                   directory: str | None, page_type: str | None, complete: bool | None) -> list[UrlPortfolioRow]:
    stmt = select(UrlPortfolioRow).where(UrlPortfolioRow.run_id == run_id)
    if q:
        stmt = stmt.where(UrlPortfolioRow.url.ilike(f"%{q.strip()}%"))
    if todo:
        stmt = stmt.where(UrlPortfolioRow.todo_code == todo)
    if age:
        stmt = stmt.where(UrlPortfolioRow.age_bucket == age)
    if directory:
        stmt = stmt.where(UrlPortfolioRow.directory == directory)
    if page_type:
        stmt = stmt.where(UrlPortfolioRow.page_type == page_type)
    if complete is not None:
        stmt = stmt.where(UrlPortfolioRow.data_complete.is_(complete))
    return list(db.scalars(stmt))


@router.get("/sites/{site_id}/url-portfolio/runs/{run_id}/rows")
def list_rows(site_id: int, run_id: int, benchmark: Benchmark = "site", q: str | None = Query(None, max_length=200),
              todo: str | None = None, age: str | None = None, directory: str | None = None,
              page_type: str | None = None, complete: bool | None = None, sort: str = "todo_rule",
              order: Literal["asc", "desc"] = "asc", page: int = 1, per_page: int = 50,
              user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    run = _run_for(db, user, run_id)
    if run.site_id != site_id:
        raise HTTPException(404, "URL-Portfolio-Lauf nicht gefunden")
    rows = _filtered_rows(db, run_id, q, todo, age, directory, page_type, complete)
    key_map = {
        "url": lambda row: row.url, "todo_rule": lambda row: row.todo_rule,
        "words": lambda row: row.word_count, "inlinks": lambda row: row.inlinks,
        "clicks": lambda row: row.gsc_clicks, "impressions": lambda row: row.gsc_impressions,
        "sessions": lambda row: row.analytics_sessions if row.analytics_sessions is not None else -1,
        "score": lambda row: ((row.scores or {}).get(benchmark) or {}).get("total") if
        ((row.scores or {}).get(benchmark) or {}).get("total") is not None else -99,
    }
    if sort not in key_map:
        raise HTTPException(422, "Unbekanntes Sortierfeld")
    rows.sort(key=lambda row: (key_map[sort](row), row.id), reverse=order == "desc")
    offset, limit = page_params(page, per_page)
    return {"total": len(rows), "page": max(1, page), "per_page": limit,
            "items": [_row_out(row, benchmark) for row in rows[offset: offset + limit]]}


@router.get("/sites/{site_id}/url-portfolio/runs/{run_id}/export")
def export_rows(site_id: int, run_id: int, format: Literal["csv", "xlsx"] = "csv", benchmark: Benchmark = "site",
                user: User = Depends(current_user), db: Session = Depends(get_db)):
    run = _run_for(db, user, run_id)
    if run.site_id != site_id:
        raise HTTPException(404, "URL-Portfolio-Lauf nicht gefunden")
    rows = []
    for item in db.scalars(select(UrlPortfolioRow).where(UrlPortfolioRow.run_id == run.id).order_by(UrlPortfolioRow.url)):
        out = _row_out(item, benchmark)
        score = out.pop("score")
        out.pop("scores")
        out.update(content_score=score.get("content"), performance_score=score.get("performance"),
                   total_score=score.get("total"), rating=score.get("rating"))
        rows.append(out)
    if format == "xlsx":
        return download(to_xlsx({"URL-Portfolio": rows}), f"url-portfolio-{run.id}.xlsx",
                        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    return download(to_csv(rows), f"url-portfolio-{run.id}.csv", "text/csv; charset=utf-8")


@router.get("/sites/{site_id}/url-portfolio/runs/{run_id}/rows/{row_id}/search-context")
def row_search_context(site_id: int, run_id: int, row_id: int, user: User = Depends(current_user),
                       db: Session = Depends(get_db)) -> dict:
    run = _run_for(db, user, run_id)
    if run.site_id != site_id:
        raise HTTPException(404, "URL-Portfolio-Lauf nicht gefunden")
    row = db.scalar(select(UrlPortfolioRow).where(UrlPortfolioRow.id == row_id, UrlPortfolioRow.run_id == run.id))
    if row is None:
        raise HTTPException(404, "URL-Ergebnis nicht gefunden")
    site = get_site_for(db, user, site_id)
    scope = (GscRow.site_id == site.id, GscRow.dataset == "query_page", GscRow.day.is_not(None),
             GscRow.query.is_not(None), GscRow.query != "", GscRow.page.is_not(None), GscRow.page != "",
             GscRow.impressions > 0, _preferred_google_source())
    end = db.scalar(select(func.max(GscRow.day)).where(*scope))
    if end is None:
        return {"has_data": False, "reason": "Keine datierten GSC-Suchanfrage-URL-Paare vorhanden."}
    start = end - timedelta(days=min(27, end.toordinal() - 1))
    impressions, clicks = func.sum(GscRow.impressions), func.sum(GscRow.clicks)
    records = db.execute(select(GscRow.query, impressions, clicks).where(
        *scope, GscRow.page == row.url, GscRow.day.between(start, end))
        .group_by(GscRow.query).order_by(impressions.desc(), GscRow.query).limit(5)).all()
    if not records:
        return {"has_data": False, "reason": "Keine Suchanfragen für diese URL im aktuellen Datenzeitraum."}
    stored = query_intents.observations(db, site.id)
    items = []
    for query, shown, clicked in records:
        key = normalize(query)
        items.append({"query": query, "best_url": row.url, "impressions": shown, "clicks": clicked,
                      "search_intent": query_intents.effective(key, site, stored.get(key, {})),
                      "other_urls": [], "other_url_count": 0})
    grouped = (select(GscRow.query.label("query"), GscRow.page.label("page"),
                      impressions.label("impressions"), clicks.label("clicks"))
               .where(*scope, GscRow.query.in_([item["query"] for item in items]),
                      GscRow.page != row.url, GscRow.day.between(start, end))
               .group_by(GscRow.query, GscRow.page).subquery())
    ranked = select(grouped, func.row_number().over(
        partition_by=grouped.c.query, order_by=(grouped.c.impressions.desc(), grouped.c.page)).label("position"),
        func.count().over(partition_by=grouped.c.query).label("total")).subquery()
    by_query = {item["query"]: item for item in items}
    reviews = list(items)
    for record in db.execute(select(ranked).where(ranked.c.position <= 3).order_by(ranked.c.query, ranked.c.position)):
        item = by_query[record.query]
        other = {"best_url": record.page, "impressions": record.impressions, "clicks": record.clicks,
                 "search_intent": item["search_intent"]}
        item["other_urls"].append(other)
        item["other_url_count"] = record.total
        reviews.append(other)
    _enrich_intent_page_review(db, site.id, reviews, "all")
    return {"has_data": True, "start_date": start.isoformat(), "end_date": end.isoformat(), "items": items,
            "note": "Bis zu fünf gespeicherte GSC-Suchanfragen und je drei weitere URLs zur exakt gleichen Anfrage; API vor CSV pro Tag. "
                    "Mehrere URLs beweisen keine schädliche Kannibalisierung. "
                    "Aktueller Datenzeitraum und letzter Crawl können vom Portfolio-Snapshot abweichen."}


@router.post("/sites/{site_id}/url-portfolio/runs/{run_id}/rows/{row_id}/work")
def create_work(site_id: int, run_id: int, row_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    run = _run_for(db, user, run_id)
    if run.site_id != site_id:
        raise HTTPException(404, "URL-Portfolio-Lauf nicht gefunden")
    row = db.get(UrlPortfolioRow, row_id)
    if row is None or row.run_id != run.id:
        raise HTTPException(404, "URL-Ergebnis nicht gefunden")
    if row.work_item_id:
        item = db.get(SeoWorkItem, row.work_item_id)
        if item:
            return JSONResponse(jsonable_encoder({"id": item.id, "status": item.status, "target_url": item.target_url,
                                                   "existing": True}), status_code=200)
    score = ((row.scores or {}).get("site") or {}).get("total")
    notes = (f"Herkunft: URL-Portfolio Lauf #{run.id}, Regel {row.todo_rule} ({row.todo_code}).\n"
             f"Empfehlung zur manuellen Prüfung: {row.todo}\n"
             f"Kennzahlen: Wörter {row.word_count}, interne Links {row.inlinks}, GSC-Klicks {row.gsc_clicks:g}, "
             f"Impressionen {row.gsc_impressions:g}, Portfolio-Score {score if score is not None else 'nicht berechnet'}.\n"
             "Keine automatische Löschung, Weiterleitung, Noindex-Änderung oder Veröffentlichung.")
    item = SeoWorkItem(site_id=site_id, kind="content", status="planned",
                       title=("URL prüfen: " + row.todo)[:300], target_url=row.url, notes=notes)
    db.add(item)
    db.flush()
    row.work_item_id = item.id
    db.commit()
    return JSONResponse(jsonable_encoder({"id": item.id, "status": item.status, "target_url": item.target_url,
                                           "existing": False}), status_code=201)


@router.delete("/sites/{site_id}/url-portfolio/runs/{run_id}", status_code=204)
def delete_run(site_id: int, run_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)) -> None:
    run = _run_for(db, user, run_id)
    if run.site_id != site_id:
        raise HTTPException(404, "URL-Portfolio-Lauf nicht gefunden")
    if run.status in ("queued", "running"):
        raise HTTPException(409, "Laufende Bewertung zuerst abwarten")
    db.delete(run)
    db.commit()
