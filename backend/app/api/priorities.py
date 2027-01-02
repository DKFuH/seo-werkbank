"""Explainable project priorities and explicit user decisions."""
from __future__ import annotations

from datetime import date, timedelta
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field, model_validator
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..db import get_db
from ..keywords.intent import normalize
from ..models import Crawl, Issue, Page, PriorityDecision, SeoWorkItem, UrlPortfolioRow, User, utcnow
from ..security.auth import current_user, get_site_for
from ..services import query_intents
from ..services.priority_center import (
    active_work,
    audit_comparability,
    candidate_fingerprint,
    collect_candidates,
    rank_candidates,
    suggested_due_date,
)
from .rank_gsc import _enrich_intent_page_review

router = APIRouter(tags=["priority-center"])


@router.get("/sites/{site_id}/priorities/audit-recheck/{item_id}")
def audit_recheck(site_id: int, item_id: int, user: User = Depends(current_user),
                  db: Session = Depends(get_db)) -> dict:
    site = get_site_for(db, user, site_id)
    item = db.scalar(select(SeoWorkItem).where(SeoWorkItem.id == item_id, SeoWorkItem.site_id == site.id))
    if item is None:
        raise HTTPException(404, "Maßnahme nicht gefunden")
    parts = (item.origin_key or "").split(":", 2)
    if item.origin != "audit" or len(parts) != 3 or parts[0] != "audit" or not parts[1].isdigit():
        raise HTTPException(422, "Nur Maßnahmen aus Audit-Regeln können verglichen werden")
    baseline = db.scalar(select(Crawl).where(Crawl.id == int(parts[1]), Crawl.site_id == site.id,
                                              Crawl.competitor_id.is_(None), Crawl.status == "completed"))
    latest = db.scalar(select(Crawl).where(Crawl.site_id == site.id, Crawl.competitor_id.is_(None),
                                           Crawl.status == "completed", Crawl.finished_at.is_not(None))
                       .order_by(Crawl.finished_at.desc(), Crawl.id.desc()).limit(1))
    if not baseline or not latest or latest.id == baseline.id or not latest.started_at or latest.started_at <= item.created_at:
        return {"available": False, "reason": "Kein später begonnener abgeschlossener eigener Crawl verfügbar."}
    rule = parts[2]
    urls = list(db.scalars(select(Issue.url).where(Issue.crawl_id == baseline.id, Issue.rule_id == rule,
                                                    Issue.page_id.is_not(None)).distinct().order_by(Issue.url).limit(501)))
    truncated = len(urls) > 500
    urls = urls[:500]
    observed: set[str] = set()
    flagged: set[str] = set()
    intermediate = db.scalar(select(Crawl).where(
        Crawl.site_id == site.id, Crawl.competitor_id.is_(None), Crawl.status == "completed",
        Crawl.id != latest.id, Crawl.started_at > item.created_at, Crawl.finished_at <= latest.started_at,
    ).order_by(Crawl.finished_at.desc(), Crawl.id.desc()).limit(1))
    comparison = audit_comparability(baseline, latest)
    if intermediate:
        middle_comparison = audit_comparability(baseline, intermediate)
        if (comparison["config_status"] != "same" or comparison["model_status"] != "same"
                or middle_comparison["config_status"] != "same" or middle_comparison["model_status"] != "same"):
            intermediate = None
    intermediate_observed: set[str] = set()
    intermediate_flagged: set[str] = set()
    evidence_field = {"title_missing": "title", "description_missing": "meta_description", "h1_missing": "h1"}.get(rule)
    evidence: dict[str, str] = {}
    for start in range(0, len(urls), 200):
        chunk = urls[start:start + 200]
        observed.update(db.scalars(select(Page.url).where(Page.crawl_id == latest.id, Page.url.in_(chunk),
                        Page.is_html.is_(True), Page.status_code == 200, Page.error.is_(None),
                        Page.blocked_by_robots.is_(False))))
        flagged.update(db.scalars(select(Issue.url).where(Issue.crawl_id == latest.id, Issue.rule_id == rule,
                       Issue.page_id.is_not(None), Issue.url.in_(chunk))))
        if evidence_field:
            value = getattr(Page, evidence_field)
            rows = db.execute(select(Page.url, Page.is_html, Page.status_code, Page.error, Page.blocked_by_robots,
                                     Page.indexable, Page.data["truncated"].as_boolean(),
                                     (func.length(func.trim(func.coalesce(value, ""))) > 0))
                              .where(Page.crawl_id == latest.id, Page.url.in_(chunk)).limit(1001)).all()
            # A duplicate URL or oversized result cannot establish an unambiguous observation.
            if len(rows) <= 1000:
                for url, html, status, error, blocked, indexable, body_truncated, present in rows:
                    state = "present" if present else "absent"
                    if not (html and status == 200 and error is None and not blocked and indexable and body_truncated is False):
                        state = "unknown"
                    evidence[url] = state if url not in evidence else "unknown"
        if intermediate:
            intermediate_observed.update(db.scalars(select(Page.url).where(
                Page.crawl_id == intermediate.id, Page.url.in_(chunk), Page.is_html.is_(True),
                Page.status_code == 200, Page.error.is_(None), Page.blocked_by_robots.is_(False),
                Page.indexable.is_(True), Page.data["truncated"].as_boolean().is_(False))))
            intermediate_flagged.update(db.scalars(select(Issue.url).where(
                Issue.crawl_id == intermediate.id, Issue.rule_id == rule,
                Issue.page_id.is_not(None), Issue.url.in_(chunk))))
    items = [{"url": url, "status": "reported" if url in flagged else "not_reported" if url in observed else "unknown",
              "direct_observation": evidence.get(url, "unknown") if evidence_field else None,
              "reported_again": url in flagged and url in intermediate_observed and url not in intermediate_flagged}
             for url in urls]
    return {"available": True, "baseline_crawl_id": baseline.id, "crawl_id": latest.id,
            "intermediate_crawl_id": intermediate.id if intermediate else None,
            **comparison, "evidence_field": evidence_field, "sampled": len(items), "truncated": truncated,
            "reported_again": sum(item["reported_again"] for item in items),
            "counts": {status: sum(item["status"] == status for item in items)
                       for status in ("reported", "not_reported", "unknown")}, "items": items[:20]}


class DecisionIn(BaseModel):
    candidate_id: str = Field(min_length=8, max_length=64)
    fingerprint: str = Field(min_length=8, max_length=64)
    action: Literal["accept", "snooze", "dismiss", "restore"]
    snooze_days: Literal[7, 30] | None = None
    reason: str = Field("", max_length=500)
    title: str | None = Field(None, min_length=1, max_length=300)
    priority: int | None = Field(None, ge=1, le=4)
    due_date: date | None = None
    notes: str | None = Field(None, max_length=12000)

    @model_validator(mode="after")
    def valid_action(self):
        if self.action == "snooze" and self.snooze_days is None:
            raise ValueError("Für eine Erinnerung sind 7 oder 30 Tage erforderlich")
        if self.action == "dismiss" and not self.reason.strip():
            raise ValueError("Für 'Nicht relevant' ist eine kurze Begründung erforderlich")
        return self


def _decision_out(row: PriorityDecision) -> dict:
    return {"candidate_id": row.candidate_id, "fingerprint": row.fingerprint, "state": row.state,
            "snoozed_until": row.snoozed_until.isoformat() if row.snoozed_until else None,
            "reason": row.reason, "work_item_id": row.work_item_id}


def _find_candidate(candidates: list[dict], candidate_id: str) -> dict | None:
    return next((candidate for candidate in candidates if candidate["id"] == candidate_id), None)


@router.get("/sites/{site_id}/priorities")
def priorities(site_id: int, include_hidden: bool = Query(False), user: User = Depends(current_user),
               db: Session = Depends(get_db)) -> dict:
    site = get_site_for(db, user, site_id)
    ranked = rank_candidates(collect_candidates(db, site))
    ranking = [item for item in ranked["queue"] if item.get("ranking")]
    if ranking:
        stored = query_intents.observations(db, site.id)
        reviews = []
        for item in ranking:
            key = normalize(item["ranking"]["query"])
            reviews.append({"best_url": item.get("target_url"), "impressions": item["ranking"]["impressions"],
                            "search_intent": query_intents.effective(key, site, stored.get(key, {}))})
        _enrich_intent_page_review(db, site.id, reviews, "all")
        for item, review in zip(ranking, reviews, strict=True):
            item["search_intent"] = review["search_intent"]
            item["intent_page_review"] = review["intent_page_review"]
    decisions = {(row.candidate_id, row.fingerprint): row for row in db.scalars(select(PriorityDecision).where(
        PriorityDecision.site_id == site.id))}
    now = utcnow()
    hidden: list[dict] = []

    def visible(items: list[dict]) -> list[dict]:
        shown = []
        for item in items:
            decision = decisions.get((item["id"], item["fingerprint"]))
            is_hidden = bool(decision and (decision.state in ("accepted", "dismissed")
                                           or decision.state == "snoozed" and decision.snoozed_until
                                           and decision.snoozed_until > now))
            if is_hidden:
                if include_hidden and decision.state != "accepted":
                    hidden.append({**item, **_decision_out(decision)})
            else:
                shown.append(item)
        return shown

    queue = visible(ranked["queue"])
    prerequisites = visible(ranked["prerequisites"])
    work = active_work(db, site.id)
    return {
        "generated_at": now.isoformat(), "recommended": queue[0] if queue else None,
        "queue": queue[:50], "ranking_opportunities": [item for item in queue if item.get("ranking")],
        "prerequisites": prerequisites, "active_work": work,
        "hidden": hidden, "counts": {"queue": len(queue), "prerequisites": len(prerequisites),
                                      "active_work": len(work), "hidden": len(hidden)},
        "method": ranked["method"] | {"note": "Regelbasiert und nachvollziehbar; KI bestimmt keine Prioritäten."},
    }


@router.post("/sites/{site_id}/priorities/decisions")
def decide(site_id: int, body: DecisionIn, user: User = Depends(current_user),
           db: Session = Depends(get_db)) -> dict:
    site = get_site_for(db, user, site_id)
    decision = db.scalar(select(PriorityDecision).where(
        PriorityDecision.site_id == site.id, PriorityDecision.candidate_id == body.candidate_id,
        PriorityDecision.fingerprint == body.fingerprint))
    # A source such as a portfolio row can leave the queue as soon as its work
    # item is linked. Repeated confirmation must still return that same item.
    if body.action == "accept" and decision and decision.state == "accepted" and decision.work_item_id:
        return _decision_out(decision)
    if body.action == "restore" and decision and decision.state == "accepted":
        raise HTTPException(409, "Die bestätigte Maßnahme wird in der Maßnahmenverwaltung bearbeitet")
    candidates = rank_candidates(collect_candidates(db, site))
    candidate = _find_candidate(candidates["queue"] + candidates["prerequisites"], body.candidate_id)
    if candidate is None:
        raise HTTPException(404, "Prioritätsvorschlag nicht mehr vorhanden")
    if candidate["fingerprint"] != body.fingerprint:
        raise HTTPException(409, "Die Datengrundlage hat sich geändert. Prioritäten neu laden.")
    if body.action == "restore":
        if decision is None:
            return {"candidate_id": body.candidate_id, "state": "visible", "work_item_id": None}
        db.delete(decision)
        db.commit()
        return {"candidate_id": body.candidate_id, "state": "visible", "work_item_id": None}

    if body.action == "accept":
        if candidate.get("prerequisite"):
            raise HTTPException(422, "Voraussetzungen werden direkt eingerichtet, nicht als Maßnahme angelegt")
        if decision and decision.state == "accepted" and decision.work_item_id:
            return _decision_out(decision)
        suggested = candidate.get("suggested_work") or {}
        urgency_priority = {"now": 1, "high": 2, "week": 3, "watch": 4}.get(candidate["urgency"], 3)
        base_notes = suggested.get("notes") or candidate["description"]
        notes = body.notes.strip() if body.notes is not None else base_notes
        item = SeoWorkItem(
            site_id=site.id, kind=suggested.get("kind", "technical"), status="planned",
            title=body.title or suggested.get("title") or candidate["title"],
            target_url=candidate.get("target_url"), notes=notes,
            priority=body.priority or urgency_priority,
            due_date=body.due_date or suggested_due_date(candidate["urgency"]),
            priority_reason=candidate["description"], origin=candidate["kind"],
            origin_key=candidate["key"], origin_fingerprint=candidate["fingerprint"],
        )
        db.add(item)
        db.flush()
        if candidate["key"].startswith("portfolio:"):
            row_id = int(candidate["key"].rsplit(":", 1)[1])
            row = db.scalar(select(UrlPortfolioRow).where(UrlPortfolioRow.id == row_id,
                                                          UrlPortfolioRow.work_item_id.is_(None)))
            if row:
                row.work_item_id = item.id
        if decision is None:
            decision = PriorityDecision(site_id=site.id, candidate_id=body.candidate_id,
                                        candidate_key=candidate["key"], fingerprint=body.fingerprint,
                                        state="accepted", work_item_id=item.id)
            db.add(decision)
        else:
            decision.state, decision.work_item_id = "accepted", item.id
            decision.snoozed_until, decision.reason, decision.updated_at = None, "", utcnow()
        db.commit()
        db.refresh(decision)
        return _decision_out(decision)

    state = "snoozed" if body.action == "snooze" else "dismissed"
    until = utcnow() + timedelta(days=body.snooze_days or 0) if state == "snoozed" else None
    if decision is None:
        decision = PriorityDecision(site_id=site.id, candidate_id=body.candidate_id,
                                    candidate_key=candidate["key"], fingerprint=body.fingerprint,
                                    state=state, snoozed_until=until, reason=body.reason.strip())
        db.add(decision)
    else:
        decision.state, decision.snoozed_until = state, until
        decision.reason, decision.updated_at = body.reason.strip(), utcnow()
    db.commit()
    db.refresh(decision)
    return _decision_out(decision)


class RankingExplanationIn(BaseModel):
    candidate_id: str = Field(min_length=8, max_length=64)
    fingerprint: str = Field(min_length=8, max_length=64)


@router.post("/sites/{site_id}/priorities/ranking-explanation")
async def explain_ranking(site_id: int, body: RankingExplanationIn,
                          user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    """Explain one current candidate only when explicitly requested."""
    from ..config import get_settings
    from ..integrations import ai
    from ..services.settings_store import get_setting
    from .integrations import _checked_model

    site = get_site_for(db, user, site_id)
    candidate = _find_candidate(collect_candidates(db, site), body.candidate_id)
    if not candidate or not candidate.get("ranking"):
        raise HTTPException(404, "Ranking-Vorschlag nicht mehr vorhanden")
    if candidate_fingerprint(candidate) != body.fingerprint:
        raise HTTPException(409, "Die Datengrundlage hat sich geändert. Prioritäten neu laden.")
    cfg, profile = ai.task_configuration(get_setting(db, "ai"), "ranking_opportunity")
    if cfg.get("provider", "none") == "none":
        raise HTTPException(400, "Kein KI-Anbieter eingerichtet. Der regelbasierte Vorschlag bleibt verfügbar.")
    await _checked_model(cfg, profile)
    data = {key: candidate.get(key) for key in ("title", "description", "target_url", "ranking", "evidence")}
    prompt = ai.build_prompt("ranking_opportunity", data)
    try:
        async with ai.provider_slot(wait_seconds=get_settings().ai_run_wait_seconds):
            completion = await ai.complete_with_metadata(cfg, prompt)
    except ai.AIBusyError as exc:
        raise HTTPException(429, str(exc)) from exc
    except ai.AIError as exc:
        raise HTTPException(400, str(exc)) from exc
    return {"output": completion.text, "truncated": completion.truncated,
            "provider": cfg.get("provider"), "model": cfg.get("model")}
