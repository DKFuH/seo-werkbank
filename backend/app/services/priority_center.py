"""Deterministic, explainable prioritisation across project evidence."""
from __future__ import annotations

import hashlib
import json
from datetime import timedelta
from typing import Any

from sqlalchemy import case, func, select
from sqlalchemy.orm import Session

from ..audit.rules import RULES
from ..models import (
    Alert,
    Crawl,
    CroPageResult,
    CroRun,
    GscRow,
    Issue,
    Monitor,
    SeoWorkItem,
    Site,
    UptimeIncident,
    UrlPortfolioRow,
    UrlPortfolioRun,
    utcnow,
)
from . import business_value, rank_portfolio
from .audit_distribution import AUDIT_URL_SAMPLE_LIMIT, audit_directory_evidence
from .cro_context import focus_matches

URGENCY_ORDER = {"now": 0, "high": 1, "week": 2, "watch": 3, "setup": 4}
CONFIDENCE_ORDER = {"measured": 0, "derived": 1, "manual": 2, "missing": 3}
EFFORT_ORDER = {"small": 0, "medium": 1, "large": 2}


def candidate_fingerprint(candidate: dict[str, Any]) -> str:
    """Hash material source evidence, excluding presentation copy."""
    evidence = candidate.get("evidence") or []
    # Audit groups retain the old fingerprint for the same immutable crawl/rule
    # and finding count. Added distribution details are presentation context,
    # so accepted/snoozed/dismissed decisions must not reappear after upgrading.
    if candidate.get("kind") == "audit" and candidate.get("key", "").startswith("audit:"):
        values = {entry.get("label"): entry.get("value") for entry in evidence}
        if "Befunde" in values and "Schweregrad" in values:
            evidence = [{"label": "Betroffene URLs", "value": values["Befunde"]},
                        {"label": "Schweregrad", "value": values["Schweregrad"]}]
    material = {
        "key": candidate.get("key"),
        "urgency": candidate.get("urgency"),
        "impact": candidate.get("impact"),
        "business_weight": candidate.get("business_weight"),
        "confidence": candidate.get("confidence"),
        "effort": candidate.get("effort"),
        "observed_at": (candidate.get("source") or {}).get("observed_at"),
        "evidence": evidence,
        "target_url": candidate.get("target_url"),
        **({"ranking": candidate["ranking"], "ranking_description": candidate.get("description")} if candidate.get("ranking") else {}),
    }
    raw = json.dumps(material, ensure_ascii=False, sort_keys=True, default=str, separators=(",", ":"))
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:24]


def _sort_key(candidate: dict[str, Any]) -> tuple:
    return (
        URGENCY_ORDER.get(candidate.get("urgency"), 9),
        -float(candidate.get("business_weight") or 1),
        CONFIDENCE_ORDER.get(candidate.get("confidence"), 9),
        -int(candidate.get("impact") or 0),
        EFFORT_ORDER.get(candidate.get("effort"), 9),
        candidate.get("key") or "",
    )


def rank_candidates(candidates: list[dict[str, Any]]) -> dict[str, Any]:
    """Separate setup needs and order actionable evidence without a composite score."""
    enriched = [{**item, "fingerprint": candidate_fingerprint(item)} for item in candidates]
    prerequisites = sorted((item for item in enriched if item.get("prerequisite")), key=_sort_key)
    queue = sorted((item for item in enriched if not item.get("prerequisite")), key=_sort_key)
    return {
        "recommended": queue[0] if queue else None,
        "queue": queue,
        "prerequisites": prerequisites,
        "method": {
            "uses_composite_score": False,
            "order": ["urgency", "business_weight", "confidence", "impact", "effort", "stable_key"],
        },
    }


def candidate_id(key: str) -> str:
    return hashlib.sha256(key.encode("utf-8")).hexdigest()[:20]


def _candidate(key: str, **values: Any) -> dict[str, Any]:
    item = {"key": key, "id": candidate_id(key), "prerequisite": False, **values}
    return item


def _setup(key: str, title: str, description: str, href: str, *, optional: bool = False) -> dict[str, Any]:
    return _candidate(
        f"setup:{key}", prerequisite=True, kind="setup", title=title, description=description,
        urgency="setup", impact=0 if optional else 1, business_weight=1.0, confidence="missing", effort="small",
        source={"label": "Projektvoraussetzung", "href": href, "observed_at": None},
        evidence=[{"label": "Status", "value": "fehlt"}], suggested_work=None,
        action={"label": "Jetzt einrichten", "href": href}, optional=optional,
    )


def _impact(value: float) -> int:
    return 3 if value >= 1000 else 2 if value >= 100 else 1


def _cro_candidates(db: Session, site: Site) -> list[dict[str, Any]]:
    """One suggestion per page with at least one finding in the latest completed CRO check."""
    run = db.scalar(select(CroRun).where(CroRun.site_id == site.id, CroRun.status == "completed")
                    .order_by(CroRun.id.desc()).limit(1))
    if run is None:
        return []
    found = []
    focus = (run.summary or {}).get("device_focus", "neutral")
    rows = db.scalars(select(CroPageResult).where(CroPageResult.run_id == run.id)
                      .order_by(func.coalesce(CroPageResult.visits, 0).desc(), CroPageResult.id)).all()
    # Optional device preference orders the bounded result set before the 15-item cut.
    # This is an editorial preference, not inferred traffic or a business-score proxy.
    rows = sorted(rows, key=lambda row: not focus_matches(row.findings, focus))
    for row in rows:
        views: dict[str, list[str]] = {}
        for viewport, label in (("mobile", "Handy"), ("desktop", "Desktop")):
            for finding in row.findings.get(viewport, []):
                if finding["status"] == "issue":
                    views.setdefault(finding["title"], []).append(label)
        if not views:
            continue
        summary = ", ".join(views)
        found.append(_candidate(
            f"cro:{hashlib.sha256(row.url.encode('utf-8')).hexdigest()[:16]}", kind="cro",
            title=f"Seite für Besucher verbessern: {row.title or row.url}"[:255],
            description=f"{summary}. Faustregeln aus dem Seitencheck vom {run.finished_at:%d.%m.%Y}, keine Conversion-Messung.",
            urgency="watch" if focus in ("mobile", "desktop") and not focus_matches(row.findings, focus) else "week",
            impact=_impact(row.visits or 0), business_weight=1.0, confidence="derived", effort="medium",
            # The date and visit count stay out of source and evidence: they would revive dismissed suggestions.
            source={"label": "Conversion & Trust", "href": "/conversion-trust", "observed_at": None},
            evidence=[{"label": " und ".join(labels), "value": title} for title, labels in views.items()]
                     + ([{"label": "Projekt-Gerätefokus (manuell)", "value": "Handy" if focus == "mobile" else "Desktop"}]
                        if focus in ("mobile", "desktop") else []),
            target_url=row.url,
            suggested_work={"kind": "content", "title": f"CRO prüfen: {row.title or row.url}"[:255],
                            "notes": f"Herkunft: CRO-Seitencheck, {row.url}. {summary}."},
        ))
        if len(found) >= 15:
            break
    return found


def collect_candidates(db: Session, site: Site) -> list[dict[str, Any]]:
    """Collect a bounded set of high-signal candidates from saved project evidence."""
    candidates: list[dict[str, Any]] = []
    crawl = db.scalar(select(Crawl).where(Crawl.site_id == site.id, Crawl.competitor_id.is_(None), Crawl.status == "completed")
                      .order_by(Crawl.finished_at.desc(), Crawl.id.desc()).limit(1))
    if crawl is None:
        candidates.append(_setup("crawl", "Ersten Website-Crawl durchführen",
                                 "Ohne Crawl können technische Befunde und Seiten nicht priorisiert werden.", "/crawler"))
    paired_gsc = db.scalar(select(func.count()).select_from(GscRow).where(
        GscRow.site_id == site.id, GscRow.dataset == "query_page",
        GscRow.query.is_not(None), GscRow.page.is_not(None))) or 0
    if not paired_gsc:
        candidates.append(_setup("gsc", "Search-Console-Daten bereitstellen",
                                 "Query-URL-Paare werden für Sichtbarkeits- und Content-Prioritäten benötigt.",
                                 "/search-console"))
    portfolio = db.scalar(select(UrlPortfolioRun).where(
        UrlPortfolioRun.site_id == site.id, UrlPortfolioRun.status == "completed")
        .order_by(UrlPortfolioRun.finished_at.desc(), UrlPortfolioRun.id.desc()).limit(1))
    if portfolio is None:
        candidates.append(_setup("portfolio", "URL-Portfolio berechnen",
                                 "Der Portfolio-Lauf verbindet Crawl-, GSC-, Analytics- und Backlinksignale.",
                                 "/url-portfolio", optional=True))
    monitors = db.scalar(select(func.count()).select_from(Monitor).where(
        Monitor.site_id == site.id, Monitor.enabled.is_(True))) or 0
    if not monitors:
        candidates.append(_setup("monitoring", "Monitoring aktivieren",
                                 "Wiederkehrende Ausfälle und Veränderungen werden sonst nicht automatisch erkannt.",
                                 "/monitoring", optional=True))
    profile = business_value.clean_profile(site.business_profile)
    if not any(profile.values()):
        candidates.append(_setup("business-profile", "Geschäftsbegriffe hinterlegen",
                                 "Eigene Leistungen, Orte und Marken machen die Chancenreihenfolge geschäftsnäher.",
                                 "/content-gap", optional=True))

    alerts = list(db.scalars(select(Alert).where(
        Alert.site_id == site.id, Alert.severity.in_(("critical", "high")))
        .order_by(Alert.created_at.desc(), Alert.id.desc()).limit(100)))
    alert_cutoff = utcnow() - timedelta(days=30)
    for alert in alerts:
        if alert.title.startswith("[Behoben]"):
            continue
        incident_id = (alert.data or {}).get("incident_id")
        if incident_id:
            if db.scalar(select(UptimeIncident.id).where(UptimeIncident.id == incident_id,
                                                         UptimeIncident.resolved_at.is_(None))) is None:
                continue
        elif alert.created_at < alert_cutoff:
            continue
        urgency = "now" if alert.severity == "critical" else "high"
        candidates.append(_candidate(
            f"alert:{alert.id}", kind="monitoring", title=alert.title,
            description=alert.message or "Aktuelle Monitoring-Meldung prüfen.", urgency=urgency,
            impact=3 if alert.severity == "critical" else 2, business_weight=1.0,
            confidence="measured", effort="medium",
            source={"label": "Monitoring", "href": "/monitoring?tab=alerts",
                    "observed_at": alert.created_at.isoformat()},
            evidence=[{"label": "Schweregrad", "value": alert.severity}],
            target_url=(alert.data or {}).get("url"),
            suggested_work={"kind": "technical", "title": alert.title,
                            "notes": f"Herkunft: Monitoring-Meldung #{alert.id}.\n{alert.message}"},
        ))

    if crawl is not None:
        rows = db.execute(select(
            Issue.rule_id, Issue.severity, func.count(),
            func.count(func.distinct(case((Issue.page_id.is_not(None), Issue.url), else_=None))),
            func.count(Issue.page_id),
        ).where(Issue.crawl_id == crawl.id, Issue.severity.in_(("critical", "high")))
            .group_by(Issue.rule_id, Issue.severity)).all()
        for rule_id, severity, count, affected_urls, page_findings in rows:
            rule = RULES.get(rule_id)
            if rule is None:
                continue
            evidence = [{"label": "Befunde", "value": count},
                        {"label": "Betroffene URLs", "value": affected_urls},
                        {"label": "Schweregrad", "value": severity}]
            if count > page_findings:
                evidence.append({"label": "Websiteweite Befunde", "value": count - page_findings})
            if affected_urls > 1:
                urls = list(db.scalars(select(Issue.url).where(
                    Issue.crawl_id == crawl.id, Issue.rule_id == rule_id, Issue.severity == severity,
                    Issue.page_id.is_not(None),
                ).distinct().order_by(Issue.url).limit(AUDIT_URL_SAMPLE_LIMIT)))
                evidence.extend(audit_directory_evidence(urls, affected_urls))
            candidates.append(_candidate(
                f"audit:{crawl.id}:{rule_id}", kind="audit", title=rule.title,
                description=rule.fix, urgency="now" if severity == "critical" else "high",
                impact=_impact(count), business_weight=1.0, confidence="measured",
                effort="medium", source={"label": "Website-Audit", "href": f"/audit/issues/{rule_id}",
                                         "observed_at": crawl.finished_at.isoformat() if crawl.finished_at else None},
                evidence=evidence,
                suggested_work={"kind": "technical", "title": rule.title,
                                "notes": f"Herkunft: Website-Audit Crawl #{crawl.id}.\n{rule.fix}"},
            ))

    if portfolio is not None:
        ignored = ("keep_strong", "wait_new")
        rows = list(db.scalars(select(UrlPortfolioRow).where(
            UrlPortfolioRow.run_id == portfolio.id, UrlPortfolioRow.work_item_id.is_(None),
            UrlPortfolioRow.todo_code.not_in(ignored))
            .order_by(UrlPortfolioRow.todo_rule, UrlPortfolioRow.id).limit(15)))
        for row in rows:
            urgency = "high" if row.todo_rule <= 13 else "week" if row.todo_rule <= 24 else "watch"
            candidates.append(_candidate(
                f"portfolio:{portfolio.id}:{row.id}", kind="portfolio", title=row.todo,
                description=f"URL im Portfolio prüfen: {row.url}", urgency=urgency,
                impact=_impact(row.gsc_impressions), business_weight=1.0,
                confidence="derived", effort="medium",
                source={"label": "URL-Portfolio", "href": "/url-portfolio",
                        "observed_at": portfolio.finished_at.isoformat() if portfolio.finished_at else None},
                evidence=[{"label": "Regel", "value": row.todo_rule},
                          {"label": "GSC-Impressionen", "value": round(row.gsc_impressions)},
                          {"label": "GSC-Klicks", "value": round(row.gsc_clicks)}],
                target_url=row.url,
                suggested_work={"kind": "content", "title": row.todo,
                                "notes": f"Herkunft: URL-Portfolio Lauf #{portfolio.id}, Regel {row.todo_rule} ({row.todo_code})."},
            ))

    tracked = rank_portfolio.portfolio(db, site.id, days=28, device=None, label=None, q=None)
    if tracked.get("has_data"):
        observed_at = (tracked.get("period") or {}).get("end")
        for row in tracked.get("rows", []):
            movement = row.get("movement")
            if row.get("priority") != 1 or not (row.get("url_mismatch") or movement is not None and movement < -0.5):
                continue
            target = row.get("target_url") or row.get("best_url")
            candidates.append(_candidate(
                f"rank:{row['id']}:{observed_at}", kind="visibility",
                title=f"P1-Keyword prüfen: {row['keyword']}",
                description="Rankingverlust oder abweichende Ranking-URL bei einem priorisierten Keyword.",
                urgency="high" if movement is not None and movement < -2 else "week",
                impact=_impact(row.get("impressions") or 0), business_weight=1.5,
                confidence="measured", effort="medium",
                source={"label": "Ranktracker", "href": f"/rank-tracking/keywords/{row['id']}",
                        "observed_at": observed_at},
                evidence=[{"label": "Bewegung", "value": movement},
                          {"label": "Impressionen", "value": row.get("impressions") or 0},
                          {"label": "Ziel-URL abweichend", "value": bool(row.get("url_mismatch"))}],
                target_url=target,
                suggested_work={"kind": "content", "title": f"Ranking prüfen: {row['keyword']}",
                                "notes": "Herkunft: Ranktracker; P1-Keyword mit Verlust oder abweichender Ranking-URL."},
            ))

    # Use measured query/URL pairs and the same period/source rules as Content Refresh.
    from ..api.content_refresh import content_refresh_for_site
    from .content_refresh import page_key

    refresh = content_refresh_for_site(db, site, limit=100)
    ranking = []
    seen_queries: set[str] = set()
    seen_pairs: set[tuple[str, str | None]] = set()
    for page in refresh.get("pages", []):
        for row in page["queries"]:
            query_key = row["query"].casefold().strip()
            observed_at = refresh.get("end_date")
            target = page["url"]
            pair = (query_key, page_key(target))
            if pair in seen_pairs:
                continue
            seen_pairs.add(pair)
            # Keep the existing key for the first URL; distinguish additional measured URLs.
            suffix = f":{hashlib.sha256(target.encode('utf-8')).hexdigest()[:12]}" if query_key in seen_queries else ""
            seen_queries.add(query_key)
            action = row["editorial_action"] + "."
            details = [action]
            if page.get("crawl_found") and row.get("review_terms"):
                details.append("Überschriften auf passende Formulierungen prüfen; der Wortabgleich belegt keine Inhaltslücke.")
            if not page.get("crawl_found"):
                details.append("Für diese URL liegt kein auswertbarer Crawl-Inhalt vor.")
            audit_rule = None
            if crawl:
                issue = db.scalar(select(Issue).where(Issue.crawl_id == crawl.id, Issue.url == target,
                    Issue.severity.in_(("critical", "high"))).order_by(Issue.severity, Issue.id).limit(1))
                if issue and (rule := RULES.get(issue.rule_id)):
                    audit_rule = issue.rule_id
                    details.append(f"Audit-Befund prüfen: {rule.title}. {rule.fix}")
            business = row["business"]
            evidence = [{"label": "Impressionen", "value": row["impressions"]},
                        {"label": "Position", "value": row["position"]},
                        {"label": "Klicks", "value": row["clicks"]},
                        {"label": "Geschäftsgewicht", "value": business["weight"]}]
            ranking.append(_candidate(
                f"gsc-opportunity:{row['query']}:{observed_at}{suffix}", kind="content",
                title=f"Suchchance prüfen: {row['query']}", description=" ".join(details),
                urgency="week", impact=_impact(row["impressions"]), business_weight=business["weight"],
                confidence="derived", effort="medium",
                source={"label": "Content-Refresh", "href": "/content-refresh", "observed_at": observed_at},
                evidence=evidence, target_url=target,
                ranking={"query": row["query"], "position": row["position"], "impressions": row["impressions"],
                         "clicks": row["clicks"], "start_date": refresh.get("start_date"),
                         "end_date": observed_at, "source": refresh.get("source"),
                         "crawl_found": page.get("crawl_found", False), "audit_rule": audit_rule,
                         "notes": refresh.get("notes", []) + ["Auswahl: bis zu 100 Seiten, 10 Suchanfragen je Seite und 15 Ranking-Chancen."]},
                suggested_work={"kind": "content", "title": f"Suchchance prüfen: {row['query']}",
                                "notes": f"Herkunft: Content-Refresh, {target}. " + " ".join(details)},
            ))
            if len(ranking) >= 15:
                break
        if len(ranking) >= 15:
            break
    # Merge a tracked loss into the matching refresh task without losing its urgency.
    pairs = {(item["ranking"]["query"].casefold().strip(), page_key(item["target_url"])): item for item in ranking}
    remaining = []
    for item in candidates:
        pair = (item["title"].removeprefix("P1-Keyword prüfen: ").casefold().strip(), page_key(item.get("target_url")))
        match = pairs.get(pair) if item["key"].startswith("rank:") else None
        if match:
            if URGENCY_ORDER[item["urgency"]] < URGENCY_ORDER[match["urgency"]]:
                match["urgency"] = item["urgency"]
            match["business_weight"] = max(match["business_weight"], item["business_weight"])
            match["description"] += " Zusätzlich meldet der Ranktracker: " + item["description"]
            match["evidence"].extend(item["evidence"])
            match["suggested_work"]["notes"] += " " + item["suggested_work"]["notes"]
        else:
            remaining.append(item)
    candidates = remaining
    return (candidates[:65] + ranking)[:80] + _cro_candidates(db, site)


def audit_comparability(a: Crawl, b: Crawl) -> dict:
    configs = (a.config, b.config)
    config_status = ("unknown" if any(not isinstance(c, dict) or not c for c in configs) else
                     "same" if configs[0] == configs[1] else "different")
    versions = ((a.stats or {}).get("score_version"), (b.stats or {}).get("score_version"))
    model_status = ("unknown" if any(type(v) is not int or v < 1 for v in versions) else
                    "same" if versions[0] == versions[1] else "different")
    return {"same_config": config_status == "same", "config_status": config_status, "model_status": model_status}


def active_work(db: Session, site_id: int) -> list[dict[str, Any]]:
    done = ("published", "measured", "received", "verified", "lost", "completed", "actioned", "dismissed")
    rows = list(db.scalars(select(SeoWorkItem).where(SeoWorkItem.site_id == site_id,
                                                SeoWorkItem.status.not_in(done))
                      .order_by(SeoWorkItem.priority, SeoWorkItem.due_date, SeoWorkItem.updated_at.desc()).limit(50)))
    latest = db.scalar(select(Crawl).where(Crawl.site_id == site_id, Crawl.competitor_id.is_(None),
                                           Crawl.status == "completed", Crawl.finished_at.is_not(None))
                       .order_by(Crawl.finished_at.desc(), Crawl.id.desc()).limit(1))
    origins = {}
    for row in rows:
        parts = (row.origin_key or "").split(":", 2)
        if row.origin == "audit" and len(parts) == 3 and parts[0] == "audit" and parts[1].isdigit():
            origins[row.id] = (int(parts[1]), parts[2])
    crawls = {c.id: c for c in db.scalars(select(Crawl).where(
        Crawl.site_id == site_id, Crawl.competitor_id.is_(None), Crawl.status == "completed",
        Crawl.id.in_({crawl_id for crawl_id, _ in origins.values()})))} if origins else {}
    ids = set(crawls) | ({latest.id} if latest else set())
    counts = {(crawl_id, rule): count for crawl_id, rule, count in db.execute(
        select(Issue.crawl_id, Issue.rule_id, func.count()).where(
            Issue.crawl_id.in_(ids), Issue.rule_id.in_({rule for _, rule in origins.values()}))
        .group_by(Issue.crawl_id, Issue.rule_id))} if ids else {}

    def recheck(row: SeoWorkItem) -> dict | None:
        origin = origins.get(row.id)
        baseline = crawls.get(origin[0]) if origin else None
        if not baseline or not latest or latest.id == baseline.id or not latest.started_at or latest.started_at <= row.created_at:
            return None
        rule = origin[1]
        return {"baseline_crawl_id": baseline.id, "crawl_id": latest.id,
                "baseline_count": counts.get((baseline.id, rule), 0), "count": counts.get((latest.id, rule), 0),
                **audit_comparability(baseline, latest)}

    return [{"id": row.id, "title": row.title, "kind": row.kind, "status": row.status,
             "priority": row.priority, "due_date": row.due_date.isoformat() if row.due_date else None,
             "priority_reason": row.priority_reason, "target_url": row.target_url,
             "estimated_minutes": row.estimated_minutes, "dependency_notes": row.dependency_notes,
             "audit_recheck": recheck(row)} for row in rows]


def suggested_due_date(urgency: str):
    days = {"now": 0, "high": 1, "week": 7, "watch": 30}.get(urgency, 30)
    return (utcnow() + timedelta(days=days)).date()
