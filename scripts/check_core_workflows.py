"""Functional browser smoke on an isolated SEO-Werkbank demo instance.

This intentionally starts a loopback-only fixture website. Production private-network
protection must not be disabled for this script. Run only on a disposable instance.
Requires Playwright Chromium and httpx. The demo credentials come from CI environment.
"""
from __future__ import annotations

import asyncio
import os
import re
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit

import httpx
from playwright.async_api import async_playwright, expect

BASE = os.environ.get("SEO_DEMO_URL", "http://127.0.0.1:8000").rstrip("/")
EMAIL = os.environ.get("SEO_DEMO_EMAIL")
PASSWORD = os.environ.get("SEO_DEMO_PASSWORD")

PAGES = {
    "/": ("Core E2E Home", '<a href="/guide/a">Guide</a> <a href="/product/b">Product</a> <a href="/missing">Broken link</a>'),
    "/guide/a": ("Core E2E Guide", "<p>Kitchen storage is useful for organizing everyday utensils.</p>"),
    "/product/b": ("Kitchen storage", "<p>Product specifications and material details.</p>"),
}


class FixtureHandler(BaseHTTPRequestHandler):
    def do_GET(self):  # noqa: N802 - standard HTTP server callback
        path = urlsplit(self.path).path
        if path == "/robots.txt":
            payload, mime, status = b"User-agent: *\nAllow: /\n", "text/plain", 200
        elif path in PAGES:
            title, body = PAGES[path]
            payload = (f'<!DOCTYPE html><html lang="en"><head><title>{title}</title>'
                       '<meta name="viewport" content="width=device-width, initial-scale=1">'
                       '</head><body><main>'
                       f"<h1>{title}</h1>{body}</main></body></html>").encode()
            mime, status = "text/html; charset=utf-8", 200
        else:
            payload, mime, status = b"Not found", "text/plain", 404
        self.send_response(status)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def log_message(self, *_args):
        pass


async def checked_json(client: httpx.AsyncClient, method: str, path: str, **kwargs):
    response = await client.request(method, BASE + "/api" + path, **kwargs)
    response.raise_for_status()
    return response.json()


async def wait_job(client: httpx.AsyncClient, job_id: int) -> None:
    deadline = time.monotonic() + 90
    while time.monotonic() < deadline:
        job = await checked_json(client, "GET", f"/jobs/{job_id}")
        if job["status"] == "completed":
            return
        if job["status"] in ("failed", "cancelled"):
            raise AssertionError(f"Fixture crawl {job['status']}: {job.get('error')}")
        await asyncio.sleep(.5)
    raise AssertionError("Fixture crawl timed out")


async def exercise(fixture_url: str):
    async with httpx.AsyncClient(timeout=20, trust_env=False) as client:
        login = await checked_json(client, "POST", "/auth/login", json={"email": EMAIL, "password": PASSWORD})
        client.headers.update({"Authorization": "Bearer " + login["access_token"]})
        site = await checked_json(client, "POST", "/sites", json={
            "name": "Core E2E fixture", "url": fixture_url + "/",
            "crawl_config": {"delay_ms": 0, "max_urls": 20, "retries": 0,
                             "use_sitemaps": False, "check_external_links": False,
                             "check_resources": False, "check_images": False},
        })
        site_id = site["id"]
        try:
            async with async_playwright() as p:
                browser = await p.chromium.launch(headless=True)
                context = await browser.new_context(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True)
                try:
                    page = await context.new_page()
                    errors = []
                    page.on("pageerror", lambda error: errors.append(str(error)))
                    await context.add_init_script(f"localStorage.setItem('seotk.site', '{site_id}')")
                    await page.goto(BASE, wait_until="domcontentloaded")
                    await page.locator('input[type="email"]').fill(EMAIL)
                    await page.locator('input[type="password"]').fill(PASSWORD)
                    await page.get_by_role("button", name="Anmelden").click()
                    await page.wait_for_function("() => !!localStorage.getItem('seotk.token')", timeout=20000)
                    await page.goto(BASE + "/crawler", wait_until="domcontentloaded")
                    async with page.expect_response(lambda r: r.request.method == "POST"
                                                    and r.url.endswith(f"/api/sites/{site_id}/crawls")) as pending:
                        await page.get_by_role("button", name="Crawl starten").click()
                    response = await pending.value
                    assert response.status == 202
                    crawl = await response.json()
                    await wait_job(client, crawl["job_id"])
                    crawl_id = crawl["id"]
                    rows = await checked_json(client, "GET", f"/crawls/{crawl_id}/pages")
                    by_url = {row["url"]: row for row in rows["items"]}
                    assert by_url[fixture_url + "/missing"]["status_code"] == 404
                    assert by_url[fixture_url + "/guide/a"]["status_code"] == 200
                    await page.goto(BASE + "/crawler", wait_until="domcontentloaded")
                    await page.get_by_role("tab", name=re.compile(r"^Seiten")).click()
                    await expect(page.get_by_text("Core E2E Guide", exact=True)).to_be_visible(timeout=20000)
                    await page.get_by_text("Core E2E Guide", exact=True).click()
                    await expect(page.get_by_role("heading", name="Core E2E Guide", exact=True)).to_be_visible(timeout=20000)
                    page_type = page.get_by_label("Seitentyp manuell festlegen")
                    async with page.expect_response(lambda r: r.request.method == "PUT" and r.url.endswith("/page-type")) as pending:
                        await page_type.select_option("service")
                    response = await pending.value
                    assert response.ok, await response.text()
                    await expect(page_type).to_have_value("service")
                    await page.reload(wait_until="domcontentloaded")
                    await expect(page_type).to_have_value("service", timeout=20000)
                    async with page.expect_response(lambda r: r.request.method == "PUT" and r.url.endswith("/page-type")) as pending:
                        await page_type.select_option("")
                    response = await pending.value
                    assert response.ok, await response.text()
                    await expect(page_type).to_have_value("")
                    await page.goto(BASE + "/audit", wait_until="domcontentloaded")
                    await expect(page.get_by_role("heading", name="Website-Audit", exact=True)).to_be_visible()
                    await expect(page.get_by_text("Defekte Seite (4xx)", exact=True).first).to_be_visible(timeout=20000)
                    await page.goto(BASE + "/internal-links", wait_until="domcontentloaded")
                    await page.get_by_role("tab", name="Linkchancen").click()
                    await expect(page.get_by_role("heading", name="Linkchancen", exact=True)).to_be_visible()
                    await page.goto(BASE + "/priorities", wait_until="domcontentloaded")
                    await page.get_by_role("button", name="Als Maßnahme").first.click(timeout=20000)
                    dialog = page.get_by_role("dialog", name="Maßnahme bestätigen")
                    async with page.expect_response(lambda r: r.request.method == "POST"
                                                    and r.url.endswith(f"/api/sites/{site_id}/priorities/decisions")) as pending:
                        await dialog.get_by_role("button", name="Bestätigen und anlegen").click()
                    response = await pending.value
                    assert response.ok, await response.text()
                    decision = await response.json()
                    assert decision["work_item_id"]
                    await expect(page.get_by_role("heading", name="In Arbeit", exact=True)).to_be_visible(timeout=20000)
                    priorities = await checked_json(client, "GET", f"/sites/{site_id}/priorities")
                    assert any(item["id"] == decision["work_item_id"] for item in priorities["active_work"])
                    assert not errors, errors
                    print("PASS: mobile browser login, crawl, URL report, page type override, 404 audit, internal links and saved priority action")
                finally:
                    await context.close()
                    await browser.close()
        finally:
            response = await client.delete(BASE + f"/api/sites/{site_id}")
            response.raise_for_status()


def main():
    if urlsplit(BASE).hostname not in ("127.0.0.1", "localhost") or not EMAIL or not PASSWORD:
        raise SystemExit("Use an isolated local demo installation and set demo credentials.")
    if os.environ.get("SEO_ALLOW_PRIVATE_NETWORKS", "").lower() != "true":
        raise SystemExit("The isolated CI fixture needs explicit loopback access.")
    server = ThreadingHTTPServer(("127.0.0.1", 0), FixtureHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        asyncio.run(exercise(f"http://127.0.0.1:{server.server_port}"))
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


if __name__ == "__main__":
    main()
