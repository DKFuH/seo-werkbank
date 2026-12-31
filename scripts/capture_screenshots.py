r"""Capture every main workspace screen from a running SEO-Werkbank instance.

Usage:

    $env:SEO_TOKEN = "<bearer token>"
    backend\.venv\Scripts\python scripts\capture_screenshots.py

The instance's data is captured as-is. Use only a dedicated demo installation;
see docs/screenshots/README.md for setup and review guidance.
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

# (file name, route, themes); keep this list aligned with the workspace navigation.
SCREENS: list[tuple[str, str, tuple[str, ...]]] = [
    ("dashboard", "/", ("light", "dark")),
    ("priorities", "/priorities", ("light",)),
    ("sites", "/sites", ("light",)),
    ("seo-assistant", "/project-assistant", ("light",)),
    ("ai-results", "/ai-results", ("light",)),
    ("site-audit", "/audit", ("light", "dark")),
    ("crawler", "/crawler", ("light",)),
    ("redirects", "/redirects", ("light",)),
    ("diagnostics", "/diagnostics", ("light",)),
    ("internal-links", "/internal-links", ("light", "dark")),
    ("sitemaps", "/sitemaps", ("light",)),
    ("schema", "/schema", ("light",)),
    ("pagespeed", "/pagespeed", ("light",)),
    ("international", "/international", ("light",)),
    ("local", "/local", ("light",)),
    ("search-console", "/search-console", ("light",)),
    ("search-performance", "/search-performance", ("light",)),
    ("bing", "/bing", ("light",)),
    ("logs", "/logs", ("light",)),
    ("rank-tracking", "/rank-tracking", ("light",)),
    ("keywords", "/keywords", ("light",)),
    ("serp", "/serp", ("light",)),
    ("ai-visibility", "/ai-visibility", ("light",)),
    ("ai-intelligence", "/ai-intelligence", ("light",)),
    ("geo", "/geo", ("light",)),
    ("research-monitoring", "/research-monitoring", ("light",)),
    ("competitors", "/competitors", ("light",)),
    ("competitor-radar", "/competitor-radar", ("light",)),
    ("backlinks", "/backlinks", ("light",)),
    ("research", "/research", ("light",)),
    ("content-optimizer", "/content", ("light",)),
    ("wdf-idf", "/wdf-idf", ("light",)),
    ("content-refresh", "/content-refresh", ("light",)),
    ("url-portfolio", "/url-portfolio", ("light",)),
    ("content-gaps", "/content-gap", ("light",)),
    ("content-intelligence", "/content-intelligence", ("light",)),
    ("content-proposals", "/content-proposals", ("light",)),
    ("content-studio", "/content-studio", ("light",)),
    ("research-quality", "/research-quality", ("light",)),
    ("matomo", "/matomo", ("light",)),
    ("external-analytics", "/external-analytics", ("light",)),
    ("conversion-trust", "/conversion-trust", ("light",)),
    ("opportunity-value", "/opportunity-value", ("light",)),
    ("seo-work", "/seo-work", ("light",)),
    ("seo-evidence", "/seo-evidence", ("light",)),
    ("health", "/health", ("light",)),
    ("monitoring", "/monitoring", ("light",)),
    ("reports", "/reports", ("light",)),
    ("settings", "/settings", ("light",)),
    ("maintenance", "/maintenance", ("light",)),
    ("help", "/help", ("light",)),
]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="http://localhost:8000")
    ap.add_argument("--out", default="docs/screenshots")
    ap.add_argument("--width", type=int, default=1600)
    ap.add_argument("--height", type=int, default=1000)
    ap.add_argument("--extra", action="append", default=[], help="name=route, e.g. issue=/audit/issues/broken_internal_link")
    ap.add_argument("--only", action="append", default=[], help="capture only these screen names")
    args = ap.parse_args()

    token = os.environ.get("SEO_TOKEN")
    if not token:
        print("Set SEO_TOKEN to a bearer token for the instance.", file=sys.stderr)
        return 2

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    screens = list(SCREENS)
    for item in args.extra:
        name, _, route = item.partition("=")
        screens.append((name, route, ("light",)))

    with sync_playwright() as p:
        browser = p.chromium.launch()
        try:
            for theme in ("light", "dark"):
                ctx = browser.new_context(
                    viewport={"width": args.width, "height": args.height},
                    device_scale_factor=1.25,
                    color_scheme=theme,
                )
                ctx.add_init_script(
                    f"localStorage.setItem('seotk.token', {token!r}); localStorage.setItem('seotk.theme', {theme!r});"
                )
                page = ctx.new_page()
                try:
                    for name, route, themes in screens:
                        if theme not in themes or (args.only and name not in args.only):
                            continue
                        page.goto(args.base + route, wait_until="domcontentloaded")
                        page.locator("main").wait_for(state="visible", timeout=20_000)
                        page.wait_for_timeout(1200)
                        if page.url.split("#", 1)[0].rstrip("/") != (args.base + route).rstrip("/"):
                            raise RuntimeError(f"{route} redirected to {page.url}; refusing to save a misleading capture")
                        target = out / (f"{name}.png" if theme == "light" else f"{name}-dark.png")
                        page.screenshot(path=str(target))
                        print("saved", target)

                        if name == "internal-links":
                            page.get_by_role("tab", name="Linkgraph").click()
                            page.wait_for_timeout(1200)
                            graph = out / ("link-graph.png" if theme == "light" else "link-graph-dark.png")
                            page.screenshot(path=str(graph))
                            print("saved", graph)
                finally:
                    ctx.close()
        finally:
            browser.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
