"""Measured visits per page from Matomo, GA4 or Search Console, whichever is configured."""
from __future__ import annotations

import asyncio
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import timedelta
from typing import Literal

import httpx
from sqlalchemy import func, select

from ..db import session_scope
from ..integrations import matomo as mt
from ..models import GscRow
from . import external_intelligence as ext
from .settings_store import get_setting

TrafficSource = Literal["auto", "matomo", "ga4", "gsc", "none"]
METRICS = {"matomo": "Einstiege", "ga4": "Sitzungen", "gsc": "Klicks", "none": ""}


@dataclass
class Traffic:
    values: dict[str, float]  # keyed by matomo.norm_url
    source: str
    metric: str
    days: int
    warnings: list[str] = field(default_factory=list)


def _provider_settings(owner_id: int, site_id: int) -> tuple[dict, dict, bool, bool]:
    with session_scope() as db:
        matomo_settings = get_setting(db, "matomo")
        ga4_settings = ext.config(db, "ga4", owner_id, site_id)
    matomo_ready = bool(matomo_settings.get("url") and matomo_settings.get("token_auth"))
    ga4_ready = all(ga4_settings.get(key) for key in ("property_id", "client_email", "private_key"))
    return matomo_settings, ga4_settings, matomo_ready, ga4_ready


async def load_analytics(owner_id: int, site_id: int, site_url: str, source: str, days: int) -> tuple[dict[str, float] | None, dict]:
    matomo_settings, ga4_settings, matomo_ready, ga4_ready = _provider_settings(owner_id, site_id)
    selected = source
    if source == "auto":
        selected = "matomo" if matomo_ready else "ga4" if ga4_ready else "none"
    if selected == "none":
        return None, {"source": "none", "available": False, "days": days}
    try:
        if selected == "matomo":
            if not matomo_ready:
                raise ValueError("Matomo ist nicht konfiguriert")
            matomo_site = mt.match_site(await mt.sites(matomo_settings), site_url)
            if matomo_site is None:
                raise ValueError("Keine Matomo-Website mit gleicher Domain gefunden")
            data = await mt.overview(matomo_settings, matomo_site, days)
            values = {row["url"]: float(row.get("entries") or 0) for row in data.get("pages", [])}
        else:
            if not ga4_ready:
                raise ValueError("GA4 ist nicht konfiguriert")
            values = await ext.ga4_landing_pages(ga4_settings, site_url=site_url, days=days)
        return values, {"source": selected, "available": True, "days": days, "rows": len(values)}
    except (ValueError, mt.MatomoError, ext.ProviderError) as exc:
        return None, {"source": selected, "available": False, "days": days, "warning": str(exc)}


def _gsc_clicks(site_id: int, days: int) -> dict[str, float]:
    base = [GscRow.site_id == site_id, GscRow.dataset == "query_page", GscRow.page.is_not(None)]
    with session_scope() as db:
        available = set(db.scalars(select(GscRow.source).where(*base).distinct()))
        if not available:
            return {}
        scope = [*base, GscRow.source == ("api" if "api" in available else "csv")]
        if end := db.scalar(select(func.max(GscRow.day)).where(*scope)):
            scope.append(GscRow.day.between(end - timedelta(days=days - 1), end))
        return {url: float(clicks or 0) for url, clicks in db.execute(
            select(GscRow.page, func.sum(GscRow.clicks)).where(*scope).group_by(GscRow.page))}


async def page_traffic(owner_id: int, site_id: int, site_url: str, source: TrafficSource, days: int = 90,
                       timeout_s: float | None = None) -> Traffic:
    """Only ``auto`` moves on to the next source; an explicitly chosen one is never replaced."""
    if source == "none":
        return Traffic({}, "none", "", days)
    if source == "auto":
        _, _, matomo_ready, ga4_ready = _provider_settings(owner_id, site_id)
        order = [name for name, ready in (("matomo", matomo_ready), ("ga4", ga4_ready), ("gsc", True)) if ready]
    else:
        order = [source]
    labels = {"matomo": "Matomo", "ga4": "GA4", "gsc": "Search Console"}
    warnings: list[str] = []
    for name in order:
        if name == "gsc":
            raw, problem = _gsc_clicks(site_id, days), None
        else:
            try:
                raw, meta = await asyncio.wait_for(load_analytics(owner_id, site_id, site_url, name, days), timeout_s)
                problem = meta.get("warning")
            except TimeoutError:
                raw, problem = None, "Zeitüberschreitung"
            except httpx.HTTPError as exc:
                raw, problem = None, f"nicht erreichbar ({type(exc).__name__})"
        if raw:
            values: dict[str, float] = defaultdict(float)
            for url, count in raw.items():
                values[mt.norm_url(url)] += count
            return Traffic(dict(values), name, METRICS[name], days, warnings)
        if problem or name != "gsc" or source == "gsc":
            warnings.append(f"{labels[name]}: {problem or 'keine Daten im Zeitraum'}")
    final = "none" if source == "auto" else source
    return Traffic({}, final, METRICS[final], days, warnings)
