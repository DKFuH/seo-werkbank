"""CRO check runs: page selection, execution, storage and access."""
from __future__ import annotations

import asyncio

import pytest

from app.api import cro
from app.config import get_settings
from app.crawler.viewport_check import ViewportResult
from app.db import session_scope
from app.jobs import mark_interrupted_jobs
from app.models import Crawl, CroPageResult, CroRun, Keyword, Page, Site
from app.services import cro_runs
from app.services.page_traffic import Traffic
from tests.conftest import wait_for_job

BASE = "https://cro.example.org"
MEASURED = {"ctas": [], "forms": [], "phone": {"visible_numbers": 0, "tel_links": 0},
            "trust": {"reviews": True, "contact_person": False, "references": False}, "first_view_text": "Hallo"}


class FakeChecker:
    seen: list[tuple[str, str]] = []
    delay = 0.0

    def __init__(self, *args, **kwargs):
        pass

    async def start(self):
        pass

    async def close(self):
        pass

    async def check(self, url, viewport, dynamic_wait_seconds=0):
        self.seen.append((url, viewport))
        await asyncio.sleep(self.delay)
        if url.endswith("/broken"):
            return ViewportResult(error="Seite antwortet mit HTTP 500")
        measured = dict(MEASURED)
        if dynamic_wait_seconds:
            measured["dynamic_states"] = {"delayed": {"ctas": [{"label": "Buchen", "target": "/book", "in_first_view": True, "covered": True, "primary": True}]}}
        return ViewportResult(measured, b"\xff\xd8" + viewport.encode())


@pytest.fixture
def env(client, auth, monkeypatch):
    FakeChecker.seen, FakeChecker.delay = [], 0.0
    monkeypatch.setattr(cro_runs, "ViewportChecker", FakeChecker)
    monkeypatch.setattr(cro, "_traffic_cache", {}, raising=False)
    monkeypatch.setattr(cro_runs, "playwright_available", lambda: True)

    async def allowed(fetcher, url, cache):
        return not url.endswith("/robots-blocked")

    monkeypatch.setattr(cro_runs, "robots_allowed", allowed)
    site = client.post("/api/sites", headers=auth, json={"name": "CRO", "url": BASE + "/"}).json()["id"]
    with session_scope() as db:
        crawl = Crawl(site_id=site, status="completed", start_url=BASE + "/")
        db.add(crawl)
        db.flush()
        for i, name in enumerate(("a", "b", "broken", "robots-blocked", *(f"p{n}" for n in range(30)))):
            db.add(Page(crawl_id=crawl.id, url=f"{BASE}/{name}", is_html=True, indexable=True, status_code=200,
                        title=name, h1=name, inlinks=100 - i, text="x" * 9000))
        db.add(Page(crawl_id=crawl.id, url=f"{BASE}/noindex", is_html=True, indexable=False, status_code=200))
    yield site
    FakeChecker.delay = 0.0
    client.delete(f"/api/sites/{site}", headers=auth)


def _start(client, auth, site, *names, source="auto"):
    return client.post(f"/api/sites/{site}/cro/runs", headers=auth,
                       json={"urls": [f"{BASE}/{n}" for n in names], "source": source})


def _run(client, auth, site, *names):
    r = _start(client, auth, site, *names)
    assert r.status_code == 202, r.text
    wait_for_job(client, auth, r.json()["job_id"])
    return client.get(f"/api/sites/{site}/cro/runs/{r.json()['id']}", headers=auth).json()


def _folder(site, run_id):
    return get_settings().data_path / "cro" / str(site) / str(run_id)


def test_candidates_fall_back_to_inlinks_without_analytics(client, auth, env):
    data = client.get(f"/api/sites/{env}/cro/candidates", headers=auth).json()
    assert (data["source"], data["days"], data["browser_available"]) == ("none", 90, True)
    assert [i["url"] for i in data["items"][:2]] == [f"{BASE}/a", f"{BASE}/b"]
    assert data["items"][0]["visits"] is None
    assert f"{BASE}/noindex" not in [i["url"] for i in data["items"]]


def test_candidates_are_ordered_by_visits(client, auth, env, monkeypatch):
    async def traffic(*args, **kwargs):
        return Traffic({"cro.example.org/b": 50.0}, "ga4", "Sitzungen", 90, ["Matomo: aus"])

    monkeypatch.setattr(cro_runs, "page_traffic", traffic)
    data = client.get(f"/api/sites/{env}/cro/candidates", headers=auth).json()
    assert (data["metric"], data["warnings"]) == ("Sitzungen", ["Matomo: aus"])
    assert [(i["url"], i["visits"]) for i in data["items"][:2]] == [(f"{BASE}/b", 50.0), (f"{BASE}/a", 0.0)]


def test_run_requires_browser(client, auth, env, monkeypatch):
    monkeypatch.setattr(cro_runs, "playwright_available", lambda: False)
    assert _start(client, auth, env, "a").status_code == 409


def test_run_requires_completed_crawl(client, auth, env):
    site = client.post("/api/sites", headers=auth, json={"name": "Leer", "url": "https://empty.example.org/"}).json()["id"]
    assert client.get(f"/api/sites/{site}/cro/candidates", headers=auth).json()["crawl_id"] is None
    assert _start(client, auth, site, "a").status_code == 409
    client.delete(f"/api/sites/{site}", headers=auth)


def test_rejects_foreign_urls_and_more_than_25(client, auth, env):
    path = f"/api/sites/{env}/cro/runs"
    for urls in (["https://other.example.com/"], [f"{BASE}/noindex"], [], [f"{BASE}/p{n}" for n in range(26)]):
        assert client.post(path, headers=auth, json={"urls": urls}).status_code == 422


def test_one_failing_page_does_not_stop_run(client, auth, env):
    run = _run(client, auth, env, "broken", "a")
    assert run["status"] == "completed"
    items = {i["url"].rsplit("/", 1)[1]: i for i in run["items"]}
    assert items["broken"]["error"] and not items["broken"]["findings"]
    good = items["a"]
    assert good["error"] is None and set(good["findings"]) == {"mobile", "desktop"}
    assert {f["code"]: f["status"] for f in good["findings"]["mobile"]}["cta_missing"] == "issue"
    shot = client.get(f"/api/sites/{env}/cro/results/{good['id']}/screenshot/mobile", headers=auth)
    assert (shot.status_code, shot.headers["content-type"], shot.content) == (200, "image/jpeg", b"\xff\xd8mobile")
    assert "private" in shot.headers["cache-control"]
    assert client.get(f"/api/sites/{env}/cro/results/{good['id']}/screenshot/tablet", headers=auth).status_code == 422
    with session_scope() as db:
        assert len(db.get(CroPageResult, good["id"]).page_text) == 8000


def test_robots_blocked_page_is_not_opened(client, auth, env):
    item, = _run(client, auth, env, "robots-blocked")["items"]
    assert item["error"] == "Durch robots.txt gesperrt" and FakeChecker.seen == []


def test_second_active_run_is_rejected_and_site_is_kept(client, auth, env):
    FakeChecker.delay = 1.0
    first = _start(client, auth, env, "a").json()
    assert _start(client, auth, env, "b").status_code == 409
    assert client.delete(f"/api/sites/{env}", headers=auth).status_code == 409
    client.post(f"/api/jobs/{first['job_id']}/cancel", headers=auth, json={})
    wait_for_job(client, auth, first["job_id"])
    assert client.get(f"/api/sites/{env}/cro/runs/{first['id']}", headers=auth).json()["status"] == "cancelled"
    FakeChecker.delay = 0.0
    assert _run(client, auth, env, "b")["status"] == "completed"


def test_run_cancelled_while_queued_does_not_block_the_next_one(client, auth, env):
    with session_scope() as db:
        crawl_id = db.query(Crawl).filter(Crawl.site_id == env).one().id
        db.add(CroRun(site_id=env, crawl_id=crawl_id, status="queued", job_id=None))
    assert _run(client, auth, env, "a")["status"] == "completed"


def test_only_three_runs_are_kept(client, auth, env):
    ids = [_run(client, auth, env, "a")["id"] for _ in range(4)]
    listed = client.get(f"/api/sites/{env}/cro/runs", headers=auth).json()
    assert [r["id"] for r in listed] == ids[:0:-1]
    assert not _folder(env, ids[0]).exists() and _folder(env, ids[3]).exists()


def test_restart_marks_run_failed(client, auth, env):
    with session_scope() as db:
        crawl_id = db.query(Crawl).filter(Crawl.site_id == env).one().id
        run = CroRun(site_id=env, crawl_id=crawl_id, status="running")
        db.add(run)
        db.flush()
        run_id = run.id
    mark_interrupted_jobs()
    assert client.get(f"/api/sites/{env}/cro/runs/{run_id}", headers=auth).json()["status"] == "failed"


def test_results_survive_a_deleted_crawl(client, auth, env):
    run = _run(client, auth, env, "a")
    with session_scope() as db:
        db.delete(db.get(Crawl, run["crawl_id"]))
    again = client.get(f"/api/sites/{env}/cro/runs/{run['id']}", headers=auth).json()
    assert len(again["items"]) == 1 and again["crawl_id"] is None


def test_deleting_site_removes_screenshots(client, auth, env):
    run = _run(client, auth, env, "a")
    assert _folder(env, run["id"]).exists()
    assert client.delete(f"/api/sites/{env}", headers=auth).status_code == 204
    assert not _folder(env, run["id"]).parent.exists()
    with session_scope() as db:
        assert db.get(Site, env) is None and db.get(CroRun, run["id"]) is None


def test_other_account_gets_404(client, auth, env):
    run = _run(client, auth, env, "a")
    other = {"email": "cro-other@example.org", "password": "another-long-password-1"}
    token = client.post("/api/auth/register", json=other).json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}
    for path in ("cro/candidates", "cro/runs", f"cro/runs/{run['id']}",
                 f"cro/results/{run['items'][0]['id']}/screenshot/mobile"):
        assert client.get(f"/api/sites/{env}/{path}", headers=headers).status_code == 404
    own = client.post("/api/sites", headers=headers, json={"name": "X", "url": "https://x.example.org/"}).json()["id"]
    assert client.get(f"/api/sites/{own}/cro/runs/{run['id']}", headers=headers).status_code == 404
    assert client.get(f"/api/sites/{own}/cro/results/{run['items'][0]['id']}/screenshot/mobile", headers=headers).status_code == 404
    client.delete(f"/api/sites/{own}", headers=headers)


def test_search_does_not_ask_the_analytics_provider_again(client, auth, env, monkeypatch):
    calls = []

    async def traffic(*args, **kwargs):
        calls.append(args)
        return Traffic({}, "none", "", 90, ["Matomo: nicht erreichbar"])

    monkeypatch.setattr(cro_runs, "page_traffic", traffic)
    for query in ("", "p1", "p2"):
        data = client.get(f"/api/sites/{env}/cro/candidates", headers=auth, params={"q": query}).json()
        assert data["warnings"] == ["Matomo: nicht erreichbar"]
    client.get(f"/api/sites/{env}/cro/candidates", headers=auth, params={"source": "gsc"})
    assert [c[3] for c in calls] == ["auto", "gsc"]


def test_run_options_keyword_mapping_and_comparison(client, auth, env):
    url = f"{BASE}/a"
    with session_scope() as db:
        db.add(Keyword(site_id=env, keyword="buy product", target_url=url, intent="transactional"))
    path = f"/api/sites/{env}/cro/runs"
    rejected = client.post(path, headers=auth, json={"urls": [url], "page_intents": {f"{BASE}/b": "commercial"}})
    assert rejected.status_code == 422
    result = client.post(path, headers=auth, json={"urls": [url], "source": "none",
                         "device_focus": "mobile", "dynamic_wait_seconds": 10})
    assert result.status_code == 202
    wait_for_job(client, auth, result.json()["job_id"])
    first = client.get(f"{path}/{result.json()['id']}", headers=auth).json()
    assert first["summary"]["device_focus"] == "mobile"
    assert first["summary"]["dynamic_wait_seconds"] == 10
    findings = {f["code"]: f for f in first["items"][0]["findings"]["mobile"]}
    assert findings["cta_intent_alignment"]["evidence"]["intent"] == "transactional"
    assert findings["cta_overlay_delayed"]["status"] == "issue"
    assert findings["cta_overlay_scrolled"]["status"] == "unknown"
    second = client.post(path, headers=auth, json={"urls": [url], "source": "none", "page_intents": {url: "commercial"}})
    assert second.status_code == 202
    wait_for_job(client, auth, second.json()["job_id"])
    data = client.get(f"{path}/{second.json()['id']}", headers=auth).json()
    assert data["comparison_run_id"] == first["id"]
    assert data["items"][0]["comparison"]["comparable"] > 0
    assert data["items"][0]["comparison"]["resolved"] == 0  # missing dynamic checks are not resolved
    f = next(f for f in data["items"][0]["findings"]["mobile"] if f["code"] == "cta_intent_alignment")
    assert (f["evidence"]["intent"], f["evidence"]["source"]) == ("commercial", "manual")
