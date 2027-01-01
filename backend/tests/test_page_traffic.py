"""Visits per page from whichever analytics source an installation has."""
from __future__ import annotations

import asyncio
from datetime import date

import httpx
import pytest

from app.db import session_scope
from app.integrations import matomo as mt
from app.models import GscRow, Site
from app.services import page_traffic as pt

SITE_URL = "https://shop.example.org/"
MATOMO = {"url": "https://stats.example.org", "token_auth": "t"}
GA4 = {"property_id": "123", "client_email": "a@example.org", "private_key": "k"}


@pytest.fixture
def site(client, auth):
    row = client.post("/api/sites", headers=auth, json={"name": "Traffic", "url": SITE_URL}).json()
    with session_scope() as db:
        owner = db.get(Site, row["id"]).owner_id
    yield owner, row["id"]
    client.delete(f"/api/sites/{row['id']}", headers=auth)


@pytest.fixture
def sources(monkeypatch):
    """Configure providers and record which ones were called."""
    calls: list[str] = []

    def configure(matomo=None, ga4=None):
        monkeypatch.setattr(pt, "get_setting", lambda db, key: MATOMO if matomo is not None else {})
        monkeypatch.setattr(pt.ext, "config", lambda *a: GA4 if ga4 is not None else {})

        async def sites(settings):
            calls.append("matomo")
            if isinstance(matomo, Exception):
                raise matomo
            return [{"idsite": 1, "main_url": SITE_URL}]

        async def overview(settings, id_site, days):
            return {"pages": [{"url": u, "entries": n} for u, n in matomo.items()]}

        async def landing(settings, *, site_url, days):
            calls.append("ga4")
            if isinstance(ga4, Exception):
                raise ga4
            return ga4

        monkeypatch.setattr(pt.mt, "sites", sites)
        monkeypatch.setattr(pt.mt, "match_site", lambda found, url: 1)
        monkeypatch.setattr(pt.mt, "overview", overview)
        monkeypatch.setattr(pt.ext, "ga4_landing_pages", landing)
        return calls

    return configure


def _traffic(site, source="auto"):
    return asyncio.run(pt.page_traffic(site[0], site[1], SITE_URL, source))


def _add_gsc(site_id):
    with session_scope() as db:
        for day, clicks in ((date(2026, 12, 1), 7), (date(2026, 11, 30), 2), (date(2026, 1, 1), 100)):
            db.add(GscRow(site_id=site_id, dataset="query_page", day=day, query="q", page=SITE_URL + "a",
                          clicks=clicks, impressions=50, source="api"))


def test_auto_prefers_matomo(site, sources):
    calls = sources(matomo={SITE_URL + "a": 5}, ga4={SITE_URL + "a": 9})
    result = _traffic(site)
    assert (result.source, result.metric, result.days) == ("matomo", "Einstiege", 90)
    assert result.values == {"shop.example.org/a": 5}
    assert calls == ["matomo"]


def test_auto_uses_ga4_without_matomo(site, sources):
    sources(ga4={SITE_URL + "a": 9})
    result = _traffic(site)
    assert (result.source, result.metric, result.warnings) == ("ga4", "Sitzungen", [])


def test_auto_falls_through_when_matomo_fails(site, sources):
    sources(matomo=mt.MatomoError("nicht erreichbar"), ga4={SITE_URL + "a": 9})
    result = _traffic(site)
    assert result.source == "ga4"
    assert len(result.warnings) == 1 and "nicht erreichbar" in result.warnings[0]


def test_network_error_falls_through_to_gsc(site, sources):
    sources(ga4=httpx.ConnectError("offline"))
    _add_gsc(site[1])
    result = _traffic(site)
    assert (result.source, len(result.warnings)) == ("gsc", 1)


def test_auto_uses_gsc_then_none(site, sources):
    sources()
    empty = _traffic(site)
    assert (empty.source, empty.metric, empty.values) == ("none", "", {})
    _add_gsc(site[1])
    result = _traffic(site)
    assert (result.source, result.metric) == ("gsc", "Klicks")
    assert result.values == {"shop.example.org/a": 9}  # only the last 90 days


def test_fixed_source_is_not_replaced(site, sources):
    calls = sources(matomo=mt.MatomoError("nicht erreichbar"), ga4={SITE_URL + "a": 9})
    result = _traffic(site, "matomo")
    assert (result.source, result.values, len(result.warnings)) == ("matomo", {}, 1)
    assert calls == ["matomo"]


def test_query_and_slash_variants_are_summed(site, sources):
    sources(matomo={SITE_URL + "a": 1, SITE_URL + "a/": 2, SITE_URL + "a?utm_source=x": 3})
    assert _traffic(site).values == {"shop.example.org/a": 6}


def test_hanging_provider_is_given_up_after_the_timeout(site, sources, monkeypatch):
    sources(matomo={}, ga4={SITE_URL + "a": 9})

    async def hang(settings):
        await asyncio.sleep(30)

    monkeypatch.setattr(pt.mt, "sites", hang)
    result = asyncio.run(pt.page_traffic(site[0], site[1], SITE_URL, "auto", timeout_s=0.1))
    assert result.source == "ga4" and "Zeitüberschreitung" in result.warnings[0]


def test_explicit_none_does_not_read_providers_or_search_console(site, monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError("Traffic provider must not be used in none mode")
    monkeypatch.setattr(pt, "_provider_settings", forbidden)
    monkeypatch.setattr(pt, "_gsc_clicks", forbidden)
    monkeypatch.setattr(pt, "load_analytics", forbidden)
    result = _traffic(site, "none")
    assert (result.source, result.metric, result.values, result.warnings) == ("none", "", {}, [])
