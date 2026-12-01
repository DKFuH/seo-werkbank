"""Verify the application's renderer against a local fixture in the Compose container."""

import asyncio
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread

from app.config import get_settings
from app.crawler.render import Renderer


class FixtureHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        body = b"<html><body><script>document.body.append('rendered-' + (100 + 23))</script></body></html>"
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


async def check_renderer(port: int) -> None:
    assert os.getuid() != 0, "Chromium must run as a non-root user"
    assert os.getenv("SEO_RENDER_SANDBOX") == "true", "The rendering overlay must explicitly set the sandbox"
    assert get_settings().render_sandbox, "The Chromium sandbox must be enabled"
    renderer = Renderer("seo-render-smoke", allow_private=True, timeout_s=10)
    try:
        await renderer.start()
        html = await renderer.render(f"http://127.0.0.1:{port}/")
        assert html and "rendered-123" in html, "The renderer must return the DOM after JavaScript runs"
    finally:
        await renderer.close()


if __name__ == "__main__":
    with ThreadingHTTPServer(("127.0.0.1", 0), FixtureHandler) as server:
        worker = Thread(target=server.serve_forever)
        worker.start()
        try:
            asyncio.run(check_renderer(server.server_port))
        finally:
            server.shutdown()
            worker.join()
