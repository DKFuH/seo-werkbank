"""Deterministic per-URL portfolio scoring.

The public interface is :func:`build_url_portfolio`.  Database and provider
adapters prepare plain dictionaries; this module only normalises, scores and
returns facts plus review prompts.  It never mutates a website.
"""
from __future__ import annotations

from collections import defaultdict
from datetime import UTC, datetime
from statistics import median
from urllib.parse import urlsplit, urlunsplit


def portfolio_url_key(url: str | None) -> str | None:
    """Return a conservative comparable URL key for first-party datasets."""
    try:
        value = urlsplit((url or "").strip())
        if value.scheme.lower() not in ("http", "https") or not value.hostname or value.username or value.password:
            return None
        host = value.hostname.lower().removeprefix("www.")
        port = value.port
    except ValueError:
        return None
    if port and (value.scheme.lower(), port) not in (("http", 80), ("https", 443)):
        host += f":{port}"
    path = value.path or "/"
    if path != "/":
        path = path.rstrip("/")
    # HTTP/HTTPS and www/non-www variants are measurement aliases for the
    # registered project. Query strings remain distinct content candidates.
    return urlunsplit(("https", host, path, value.query, ""))


def _positive(values: list[float | int | None]) -> list[float]:
    return [float(v) for v in values if v is not None and float(v) > 0]


def _median(values: list[float | int | None]) -> float:
    found = _positive(values)
    return float(median(found)) if found else 0.0


def _q1(values: list[float | int | None]) -> float:
    found = sorted(_positive(values))
    if not found:
        return 0.0
    if len(found) == 1:
        return found[0]
    pos = (len(found) - 1) * 0.25
    lo, hi = int(pos), min(int(pos) + 1, len(found) - 1)
    fraction = pos - lo
    return found[lo] + (found[hi] - found[lo]) * fraction


def _compare(value: float | int | None, benchmark: float) -> int:
    number = float(value or 0)
    if number > benchmark:
        return 1
    if number < benchmark:
        return -1
    return 0


def _directory(url: str) -> str:
    parts = [part for part in urlsplit(url).path.split("/") if part]
    return "/" + parts[0] + "/" if parts else "/"


def _jsonld_types(data: dict) -> set[str]:
    found: set[str] = set()
    for node in data.get("jsonld") or []:
        if not isinstance(node, dict):
            continue
        values = node.get("@type")
        values = values if isinstance(values, list) else [values]
        found.update(str(value) for value in values if value)
    return found


def _page_type(page: dict) -> str:
    types = _jsonld_types(page.get("data") or {})
    if types & {"Article", "BlogPosting", "NewsArticle", "TechArticle"}:
        return "article"
    if "Product" in types:
        return "product"
    if types & {"CollectionPage", "ItemList"}:
        return "listing"
    path = urlsplit(page["url"]).path.lower().rstrip("/")
    if path in {"/impressum", "/datenschutz", "/agb", "/kontakt", "/cookies", "/warenkorb", "/checkout", "/login", "/konto"}:
        return "utility"
    return "page"


def _parse_date(value: object) -> datetime | None:
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(str(value).strip().replace("Z", "+00:00"))
    except ValueError:
        try:
            parsed = datetime.strptime(str(value).strip()[:10], "%Y-%m-%d")
        except ValueError:
            return None
    return parsed.replace(tzinfo=UTC) if parsed.tzinfo is None else parsed.astimezone(UTC)


def _content_date(page: dict) -> tuple[datetime | None, str | None]:
    explicit = _parse_date(page.get("content_date"))
    if explicit:
        return explicit, str(page.get("content_date_source") or "stored")
    data = page.get("data") or {}
    chosen = data.get("content_date") or {}
    if isinstance(chosen, dict):
        parsed = _parse_date(chosen.get("value"))
        if parsed:
            return parsed, str(chosen.get("source") or "crawler")
    candidates: list[tuple[datetime, str]] = []
    for node in data.get("jsonld") or []:
        if isinstance(node, dict):
            for name in ("dateModified", "datePublished"):
                parsed = _parse_date(node.get(name))
                if parsed:
                    candidates.append((parsed, f"jsonld:{name}"))
    og = data.get("og") or {}
    for name in ("article:modified_time", "article:published_time"):
        parsed = _parse_date(og.get(name))
        if parsed:
            candidates.append((parsed, f"og:{name}"))
    return max(candidates, default=(None, None), key=lambda item: item[0] or datetime.min.replace(tzinfo=UTC))


def _age(page: dict, now: datetime) -> tuple[str, int | None, str | None, str | None]:
    value, source = _content_date(page)
    if value is None:
        return "evergreen_or_unknown", None, None, None
    days = max(0, (now - value).days)
    bucket = "old" if days > 365 else "middle" if days >= 100 else "new"
    return bucket, days, value.date().isoformat(), source


def _medians(rows: list[dict], analytics_available: bool) -> dict:
    return {
        "word_count": _median([row["word_count"] for row in rows]),
        "inlinks": _median([row["inlinks"] for row in rows]),
        "gsc_clicks": _median([row["gsc_clicks"] for row in rows]),
        "analytics_sessions": _median([row["analytics_sessions"] for row in rows]) if analytics_available else 0.0,
        "gsc_impressions": _median([row["gsc_impressions"] for row in rows]),
        "impressions_q1": _q1([row["gsc_impressions"] for row in rows]),
    }


def _scores(row: dict, benchmarks: dict, analytics_available: bool) -> dict:
    content = (_compare(row["word_count"], benchmarks["word_count"]) + _compare(row["inlinks"], benchmarks["inlinks"])) / 2
    if not analytics_available:
        return {"content": content, "performance": None, "total": None, "rating": None}
    performance = (_compare(row["gsc_clicks"], benchmarks["gsc_clicks"]) +
                   _compare(row["analytics_sessions"], benchmarks["analytics_sessions"])) / 2
    total = content + performance
    rating = "Sehr gut" if total == 2 else "Gut" if total >= 1 else "Mittelmäßig" if total >= 0 else "Schwach" if total >= -1 else "Schlecht"
    return {"content": content, "performance": performance, "total": total, "rating": rating}


def _interest(row: dict, benchmark: dict) -> str:
    if row["gsc_clicks"] >= benchmark["gsc_clicks"] > 0:
        return "Traffic vorhanden"
    if row["gsc_impressions"] >= benchmark["gsc_impressions"] > 0:
        return "Interesse vorhanden"
    if row["gsc_impressions"] >= benchmark["impressions_q1"] > 0:
        return "Geringes Interesse"
    return "Kaum oder kein Interesse"


def _todo(row: dict, site_score: dict, benchmark: dict, *, analytics_available: bool, backlink_coverage: bool) -> tuple[str, str, int]:
    status = row["status_code"] or 0
    path = urlsplit(row["url"]).path.lower().rstrip("/")
    query = urlsplit(row["url"]).query
    total = site_score["total"]
    live = row["backlinks_live"]
    unverified = row["backlinks_unverified"]
    has_backlink = live + unverified > 0

    if 300 <= status < 400 or row.get("redirect_to"):
        return "fix_redirect_links", "Interne Links auf die Ziel-URL umstellen", 1
    if 400 <= status < 500:
        return "fix_4xx", "Fehlerseite prüfen und interne Links entfernen oder umstellen", 2
    if status >= 500:
        return "fix_5xx", "Serverfehler beheben", 3
    if row["is_html"] and not row["indexable"]:
        return "review_noindex", "Noindex prüfen und nur bei Absicht beibehalten", 4
    if row.get("canonical") and portfolio_url_key(row["canonical"]) != portfolio_url_key(row["url"]):
        return "review_canonical", "Canonical-Ziel und interne Links prüfen", 5
    if path in {"/impressum", "/datenschutz", "/agb", "/kontakt", "/cookies", "/warenkorb", "/checkout", "/login", "/konto"}:
        return "no_action_utility", "Funktionsseite: kein inhaltlicher Handlungsbedarf", 6
    if any(part in path for part in ("/seite/", "/page/")) or any(token in query.lower() for token in ("p=", "page=")):
        return "no_action_pagination", "Paginierung prüfen; gewöhnlich kein inhaltlicher Handlungsbedarf", 7
    if query:
        return "review_parameter", "Canonical und interne Links der Parameter-URL prüfen", 8
    if row["age_bucket"] == "new":
        if row["gsc_impressions"] == 0:
            return "check_indexing_new", "Indexierung prüfen und neuem Inhalt Zeit geben", 9
        return "wait_new", "Neuem Inhalt Zeit geben und später erneut bewerten", 10

    low_interest = row["gsc_impressions"] < benchmark["gsc_impressions"] or row["gsc_impressions"] == 0
    no_traffic = row["gsc_clicks"] == 0 and (row["analytics_sessions"] or 0) == 0
    if not backlink_coverage and (low_interest or no_traffic):
        return "manual_missing_backlinks", "Manuell prüfen: Backlink-Daten fehlen", 11

    if analytics_available and total is not None and total < -1 and low_interest:
        if has_backlink:
            return "review_redirect", "Zusammenlegung oder Weiterleitung prüfen; Backlink erhalten", 13
        return "review_delete", "Löschen oder Zusammenlegen nach manueller Qualitätsprüfung prüfen", 11
    if analytics_available and total is not None and total >= 1:
        if row["age_bucket"] == "old":
            return "refresh_old_strong", "Starken, älteren Inhalt auf Aktualität prüfen", 17
        return "keep_strong", "Beibehalten", 16
    if row["gsc_clicks"] >= benchmark["gsc_clicks"] > 0:
        return ("refresh_traffic" if row["age_bucket"] == "old" else "improve_traffic",
                "Inhalt aktualisieren: organischer Traffic vorhanden" if row["age_bucket"] == "old" else "Inhalt und Suchintention überarbeiten: Traffic vorhanden", 18)
    if row["gsc_impressions"] >= benchmark["gsc_impressions"] > 0:
        return ("refresh_interest" if row["age_bucket"] == "old" else "improve_interest",
                "Inhalt aktualisieren: Suchinteresse vorhanden" if row["age_bucket"] == "old" else "Inhalt und Snippet überarbeiten: Interesse vorhanden", 21)
    if no_traffic and not has_backlink and backlink_coverage:
        return "review_delete_low_interest", "Zusammenlegen oder Löschen manuell prüfen: kein messbarer Traffic", 24
    if site_score["content"] < 0:
        return "improve_weak_content", "Inhalt und interne Verlinkung überprüfen", 27
    return "manual_review", "Manuelle Prüfung notwendig", 28


def build_url_portfolio(
    pages: list[dict],
    gsc: dict[str, dict] | None = None,
    analytics: dict[str, float] | None = None,
    backlinks: dict[str, dict] | None = None,
    *,
    backlink_coverage: bool = False,
    now: datetime | None = None,
    min_cohort: int = 10,
) -> dict:
    """Score all crawl URLs and return a reproducible portfolio result."""
    now = now or datetime.now(UTC)
    now = now.replace(tzinfo=UTC) if now.tzinfo is None else now.astimezone(UTC)
    analytics_available = analytics is not None
    gsc_by_key = {portfolio_url_key(url): values for url, values in (gsc or {}).items() if portfolio_url_key(url)}
    analytics_by_key = {portfolio_url_key(url): value for url, value in (analytics or {}).items() if portfolio_url_key(url)}
    backlinks_by_key = {portfolio_url_key(url): value for url, value in (backlinks or {}).items() if portfolio_url_key(url)}

    rows: list[dict] = []
    for page in pages:
        key = portfolio_url_key(page.get("url"))
        if not key:
            continue
        performance = gsc_by_key.get(key) or {}
        link_data = backlinks_by_key.get(key) or {}
        age_bucket, age_days, content_date, date_source = _age(page, now)
        rows.append({
            **page,
            "page_id": page.get("page_id") or page.get("id"),
            "directory": _directory(page["url"]),
            "page_type": _page_type(page),
            "age_bucket": age_bucket,
            "age_days": age_days,
            "content_date": content_date,
            "content_date_source": date_source,
            "word_count": int(page.get("word_count") or 0),
            "inlinks": int(page.get("inlinks") or 0),
            "gsc_clicks": float(performance.get("clicks") or 0),
            "gsc_impressions": float(performance.get("impressions") or 0),
            "analytics_sessions": float(analytics_by_key.get(key) or 0) if analytics_available else None,
            "backlinks_live": int(link_data.get("live") or 0),
            "backlinks_unverified": int(link_data.get("unverified") or 0),
        })

    eligible = [row for row in rows if row.get("is_html") and row.get("indexable")]
    site_medians = _medians(eligible, analytics_available)
    grouped: dict[str, dict[str, list[dict]]] = {"directory": defaultdict(list), "page_type": defaultdict(list)}
    for row in eligible:
        grouped["directory"][row["directory"]].append(row)
        grouped["page_type"][row["page_type"]].append(row)

    cohort_medians: dict[str, dict[str, dict]] = {"directory": {}, "page_type": {}}
    cohort_sizes: dict[str, dict[str, int]] = {"directory": {}, "page_type": {}}
    for kind in ("directory", "page_type"):
        for name, members in grouped[kind].items():
            cohort_sizes[kind][name] = len(members)
            cohort_medians[kind][name] = _medians(members, analytics_available) if len(members) >= min_cohort else site_medians

    counts: dict[str, int] = defaultdict(int)
    for row in rows:
        site_score = _scores(row, site_medians, analytics_available) if row.get("is_html") and row.get("indexable") else {
            "content": None, "performance": None, "total": None, "rating": None}
        scores = {"site": site_score}
        for kind in ("directory", "page_type"):
            scores[kind] = _scores(row, cohort_medians[kind].get(row[kind], site_medians), analytics_available) if row.get("is_html") and row.get("indexable") else site_score
        row["scores"] = scores
        row["interest"] = _interest(row, site_medians) if row.get("is_html") and row.get("indexable") else None
        code, label, rule = _todo(row, site_score, site_medians, analytics_available=analytics_available,
                                  backlink_coverage=backlink_coverage)
        row["todo_code"], row["todo"], row["todo_rule"] = code, label, rule
        row["data_complete"] = bool(gsc_by_key) and backlink_coverage and (not analytics_available or key in analytics_by_key)
        counts[code] += 1

    return {
        "mode": "full" if analytics_available else "organic_only",
        "medians": {"site": site_medians, **cohort_medians},
        "cohort_sizes": cohort_sizes,
        "rows": rows,
        "summary": {"urls": len(rows), "indexable": len(eligible), "todos": dict(counts)},
    }
