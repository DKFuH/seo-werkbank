"""Browser measurements for the CRO page check. Skipped when Chromium for Playwright is not installed."""
from __future__ import annotations

import asyncio
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

pytest.importorskip("playwright")

CTA = '<a href="/termin" style="display:inline-block;padding:10px">Termin buchen</a>'
PAGES = {
    "/context": """<nav><a href="/contact">Contact</a></nav>
      <a href="/contact?from=page" style="display:inline-block;width:90px;height:20px">Is this right for me?</a>
      <button class="btn-primary" style="width:100px;height:44px">Explore</button>
      <button disabled class="btn-primary">Disabled action</button>
      <div id="cc-main"><button class="btn-primary">Accept all cookies</button></div>""",
    "/dynamic": """<button class="btn-primary">Termin buchen</button>
       <div style="height:2500px"></div>
       <script>setTimeout(() => {fetch('/mutate', {method:'POST'}).catch(()=>{});
         const cover = document.createElement('div'); cover.style.cssText='position:fixed;inset:0;background:white;z-index:99';
         document.body.appendChild(cover); }, 5000);</script>""",
    "/below": f"<h1>Angebot</h1><div style='height:1200px'>Text</div>{CTA}",
    "/overlay": f"{CTA}<div style='position:fixed;inset:0;background:#fff'>Cookies <button>Alle akzeptieren</button></div>",
    "/clipped": f"<div style='height:0;overflow:hidden'>{CTA}</div><p>Text</p>",
    "/form": """<form action="/send" method="post"><input type="hidden" name="t" required>
        <label>Name <input name="n" required></label><input name="mail" placeholder="E-Mail" required>
        <input name="trap" style="display:none" required><label for="m">Text</label><textarea id="m"></textarea>
        <button>Anfrage senden</button></form><p>Telefon 0651 1234567, Stand 01.02.2026</p>""",
    "/assets": f"{CTA}<img src='/pic.png'><script src='/matomo.js'></script>",
    "/consent-cta": f"{CTA}<div style='position:fixed;inset:0;background:#fff'><button>Jetzt zustimmen</button></div>",
    "/gone": "<p>weg</p><script>setInterval(() => fetch('/poll'), 100)</script>",
    "/matomo-page": f"{CTA}<img src='/matomo.php?idsite=1'><script src='/js/container_x.js'></script>",
    "/surrogate": "<button id='b'></button><script>b.textContent = 'Termin buchen \\ud83d'</script>",
    "/script-redirect": "<script>location.href='/form'</script>",
}


class _Handler(BaseHTTPRequestHandler):
    def _answer(self):
        self.server.seen.append((self.command, self.path))
        if self.path == "/moved":
            self.send_response(302)
            self.send_header("Location", "/form")
            self.end_headers()
            return
        body = PAGES.get(self.path)
        self.send_response(200 if body and self.path != "/gone" else 404)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.end_headers()
        self.wfile.write(("<!doctype html><html lang='de'><meta name='viewport' content='width=device-width'><body>"
                          + (body or "fehlt")).encode())

    do_GET = do_POST = _answer

    def log_message(self, *args):
        pass


@pytest.fixture(scope="module")
def web():
    server = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
    server.seen = []
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield server
    server.shutdown()


def _check(web, path, viewport="mobile", allow_private=True, dynamic_wait_seconds=0):
    from app.crawler.viewport_check import ViewportChecker

    async def go():
        checker = ViewportChecker("test-agent", allow_private)
        try:
            await checker.start()
        except Exception as exc:  # noqa: BLE001
            if "Executable doesn't exist" in str(exc) or "playwright install" in str(exc):
                pytest.skip("Chromium for Playwright is not installed (run: playwright install chromium)")
            raise
        try:
            return await checker.check(f"http://127.0.0.1:{web.server_port}{path}", viewport, dynamic_wait_seconds)
        finally:
            await checker.close()

    web.seen.clear()
    return asyncio.run(go())


def test_mobile_cta_below_fold(web):
    result = _check(web, "/below")
    assert result.error is None
    assert [(c["label"], c["in_first_view"]) for c in result.measurements["ctas"]] == [("Termin buchen", False)]
    assert result.measurements["first_view_text"].startswith("Angebot")
    assert result.screenshot.startswith(b"\xff\xd8")


def test_cookie_overlay_marks_cta_covered(web):
    cta, = _check(web, "/overlay", "desktop").measurements["ctas"]
    assert cta["in_first_view"] is True and cta["covered"] is True


def test_collapsed_menu_link_is_not_visible(web):
    cta, = _check(web, "/clipped").measurements["ctas"]
    assert cta["in_first_view"] is False


def test_form_counts_visible_required_and_unlabeled_fields(web):
    m = _check(web, "/form").measurements
    assert m["forms"] == [{"required_visible": 2, "unlabeled": 1}]  # a placeholder is no label
    assert m["phone"] == {"visible_numbers": 1, "tel_links": 0}  # the date is no phone number


def test_images_load_but_trackers_are_blocked(web):
    _check(web, "/assets")
    paths = [path for _, path in web.seen]
    assert "/pic.png" in paths and "/matomo.js" not in paths


@pytest.mark.parametrize("path", ["/moved", "/script-redirect", "/missing"])
def test_redirect_or_error_page_has_no_screenshot(web, path):
    result = _check(web, path)
    assert result.screenshot is None and result.measurements is None and result.error


def test_check_never_submits_or_clicks(web):
    _check(web, "/form")
    assert {method for method, _ in web.seen} == {"GET"}
    assert "/termin" not in [path for _, path in web.seen]


def test_private_hosts_are_refused(web):
    result = _check(web, "/form", allow_private=False)
    assert result.error and not web.seen


def test_crawl_renderer_still_blocks_images(web):
    from app.crawler.render import Renderer

    async def go():
        renderer = Renderer("test-agent", True)
        await renderer.start()
        try:
            await renderer.render(f"http://127.0.0.1:{web.server_port}/assets")
        finally:
            await renderer.close()

    web.seen.clear()
    asyncio.run(go())
    paths = [path for _, path in web.seen]
    assert "/assets" in paths and "/matomo.js" in paths and "/pic.png" not in paths


def test_consent_button_does_not_hide_covered_cta(web):
    ctas = _check(web, "/consent-cta").measurements["ctas"]
    assert [(c["label"], c["covered"]) for c in ctas] == [("Termin buchen", True)]


def test_error_page_that_never_goes_idle_is_an_error(web, monkeypatch):
    from app.crawler.viewport_check import ViewportChecker

    original = ViewportChecker.__init__
    monkeypatch.setattr(ViewportChecker, "__init__", lambda self, ua, private: original(self, ua, private, timeout_s=2))
    result = _check(web, "/gone")
    assert result.measurements is None and "404" in result.error


def test_matomo_tracking_and_tag_manager_are_blocked(web):
    _check(web, "/matomo-page")
    assert [path for _, path in web.seen if "matomo.php" in path or "container_" in path] == []


def test_broken_characters_can_be_stored(web):
    cta, = _check(web, "/surrogate").measurements["ctas"]
    assert cta["label"].encode("utf-8")


def test_contextual_ctas_and_mobile_geometry(web):
    from app.services.cro_rules import evaluate
    result = _check(web, "/context")
    assert result.error is None
    cta, primary = result.measurements["ctas"]
    assert cta["recognition"] == "action_target" and cta["height"] == 20
    assert primary["recognition"] == "primary_marker" and primary["primary"] is True
    assert cta["touch_target"] is True
    findings = {f["code"]: f for f in evaluate(result.measurements, "mobile")}
    assert findings["cta_touch_target_small"]["status"] == "issue"
    assert findings["cta_touch_target_small"]["evidence"]["targets"][0]["height"] == 20


def test_dynamic_state_and_mutating_requests_blocked(web):
    result = _check(web, "/dynamic", dynamic_wait_seconds=10)
    assert result.error is None
    assert result.measurements["ctas"][0]["covered"] is False
    assert result.measurements["dynamic_states"]["delayed"]["ctas"][0]["covered"] is True
    assert "scrolled" in result.measurements["dynamic_states"]
    assert all(method != "POST" for method, _ in web.seen)
