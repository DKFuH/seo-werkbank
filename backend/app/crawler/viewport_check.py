"""Measure what a visitor sees on a phone and a desktop. Read-only: nothing is clicked or submitted."""
from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass
from typing import Any, Literal
from urllib.parse import urlsplit

from ..integrations.matomo import norm_url
from ..services.cro_rules import action_cta, _touch_dimension
from ..services.tracking_audit import TRACKER_DOMAINS
from .render import Renderer

log = logging.getLogger("seo.viewport")

Viewport = Literal["mobile", "desktop"]
VIEWPORTS: dict[str, dict[str, Any]] = {
    "mobile": {"viewport": {"width": 390, "height": 844}, "is_mobile": True, "has_touch": True, "device_scale_factor": 2},
    "desktop": {"viewport": {"width": 1440, "height": 900}},
}
TRACKERS = tuple(pattern for patterns in TRACKER_DOMAINS.values() for pattern in patterns) + (
    "matomo.php", "piwik.php", "/js/container_")  # Matomo's endpoint and its tag manager
CHECK_TIMEOUT_S = 60

_MEASURE = r"""() => {
  const vw = innerWidth, vh = innerHeight;
  const parent = (el) => el.parentElement || (el.getRootNode() && el.getRootNode().host) || null;
  const visible = (el) => {
    const r = el.getBoundingClientRect();
    return r.width > 0 && r.height > 0 && el.checkVisibility({opacityProperty: true, visibilityProperty: true});
  };
  const inView = (x, y) => x >= 0 && x < vw && y >= 0 && y < vh;
  const clipped = (el, x, y) => {
    for (let p = parent(el); p && p !== document.body && p !== document.documentElement; p = parent(p)) {
      if (getComputedStyle(p).overflow === "visible") continue;
      const r = p.getBoundingClientRect();
      if (x < r.left || x > r.right || y < r.top || y > r.bottom) return true;
    }
    return false;
  };
  // Nearest fixed or sticky ancestor: cookie banners, chat widgets, sticky headers.
  const overlay = (el) => {
    for (let p = el; p; p = parent(p)) {
      if (["fixed", "sticky"].includes(getComputedStyle(p).position) || p.tagName === "DIALOG") return p;
    }
    return null;
  };
  const topmost = (x, y) => {
    let hit = document.elementFromPoint(x, y);
    while (hit && hit.shadowRoot) {
      const inner = hit.shadowRoot.elementFromPoint(x, y);
      if (!inner || inner === hit) break;
      hit = inner;
    }
    return hit;
  };
  const actions = [], banners = new Set();
  for (const el of document.querySelectorAll("a[href], button, input[type=submit], input[type=button], [role=button]")) {
    if (actions.length >= 1000) break;
    if (!visible(el) || el.disabled || el.getAttribute("aria-disabled") === "true") continue;
    const label = (el.innerText || el.value || el.getAttribute("aria-label") || "").replace(/\s+/g, " ").trim();
    if (!label) continue;
    const r = el.getBoundingClientRect(), x = r.left + r.width / 2, y = r.top + r.height / 2;
    const seen = inView(x, y) && !clipped(el, x, y);
    let covered = false;
    if (seen) {
      const hit = topmost(x, y), over = hit && overlay(hit);
      covered = !!over && !el.contains(hit) && !hit.contains(el) && !over.contains(el);
      if (covered) {
        const o = over.getBoundingClientRect();
        if (o.width * o.height >= vw * vh / 4) banners.add(over);
      }
    }
    const primary = el.matches('[data-cta-primary]:not([data-cta-primary="false"]), [data-cta="primary"], .btn-primary, .button-primary, .cta-primary, .primary-cta');
    const navigation = !!el.closest('nav, [role="navigation"], header, footer');
    const consent = !!el.closest('#cc-main, [data-cookieconsent], [data-consent-banner]');
    const display = getComputedStyle(el).display;
    const touchTarget = el.matches('button, input, [role="button"]') || primary || display !== "inline";
    actions.push({label, target: el.href || "button:" + label, in_first_view: seen, covered,
      primary, navigation, consent, touch_target: touchTarget, width: r.width, height: r.height, el});
  }
  // Buttons of a large banner that covers the page ("Jetzt zustimmen") are not the page's own calls to action.
  const own = actions.filter((a) => ![...banners].some((b) => b.contains(a.el))).map(({el, ...rest}) => rest);
  const fields = (form) => [...form.querySelectorAll("input, select, textarea")].filter((el) =>
    !["hidden", "submit", "button", "reset", "image"].includes(el.type) && el.checkVisibility({visibilityProperty: true})
    && el.getClientRects().length > 0);
  const forms = [...document.forms].map((form) => {
    const all = fields(form), required = new Set();
    all.forEach((el, i) => {
      if (el.required || el.getAttribute("aria-required") === "true") required.add(el.type === "radio" && el.name ? "radio:" + el.name : i);
    });
    const named = (el) => (el.labels && el.labels.length) || ["aria-label", "aria-labelledby", "title"].some((a) => (el.getAttribute(a) || "").trim());
    return {fields: all.length, required_visible: required.size, unlabeled: all.filter((el) => !named(el)).length};
  }).filter((form) => form.fields > 0);
  const text = document.body ? document.body.innerText : "";
  const alts = [...document.images].map((img) => img.alt || "").join(" ");
  const parts = [], walker = document.createTreeWalker(document.body || document, NodeFilter.SHOW_TEXT);
  let size = 0;
  for (let node = walker.nextNode(); node && size < 3000; node = walker.nextNode()) {
    const value = node.nodeValue.replace(/\s+/g, " ").trim(), el = node.parentElement;
    if (!value || !el || !visible(el) || overlay(el)) continue;
    const r = el.getBoundingClientRect();
    if (r.top < vh && r.bottom > 0 && r.left < vw && r.right > 0) { parts.push(value); size += value.length + 1; }
  }
  const phones = (text.match(/(?:\+\d{1,3}|\b0\d)[\d ()\/.\u2013-]{5,18}\d/g) || []).filter((n) => {
    const digits = n.replace(/\D/g, "").length;
    return digits >= 7 && digits <= 15 && !/^\d{1,2}\.\d{1,2}\.\d{2,4}/.test(n);
  });
  return {
    actions: own, forms, first_view_text: parts.join(" "),
    phone: {visible_numbers: phones.length, tel_links: [...document.querySelectorAll('a[href^="tel:"]')].filter(visible).length},
    trust: {
      reviews: /bewertung|rezension|kundenstimme|testimonial|\breviews?\b|trustpilot|provenexpert/i.test(text + " " + alts),
      contact_person: /ansprechpartner|ihre? berater|unser team|lernen sie uns kennen|\bour team\b/i.test(text),
      references: /referenz|kundenprojekt|unsere projekte|case stud/i.test(text),
    },
  };
}"""


@dataclass
class ViewportResult:
    measurements: dict | None = None
    screenshot: bytes | None = None
    error: str | None = None


def _text(value: object, limit: int) -> str:
    """Pages can contain half surrogate pairs, which neither JSON responses nor the database accept."""
    return str(value)[:limit].encode("utf-8", "replace").decode()


def _clean(raw: dict) -> dict:
    """The page's own scripts could tamper with the result, so types and sizes are enforced here."""
    ctas = []
    for a in raw["actions"][:1000]:
        recognition = action_cta(a)
        if recognition is None:
            continue
        ctas.append({"label": _text(a["label"], 120), "target": _text(a["target"], 500),
                     "in_first_view": bool(a["in_first_view"]), "covered": bool(a["covered"]),
                     "primary": a.get("primary") is True, "touch_target": a.get("touch_target") is True,
                     "width": _touch_dimension(a.get("width")), "height": _touch_dimension(a.get("height")),
                     "recognition": recognition})
        if len(ctas) >= 100:
            break
    return {
        "ctas": ctas,
        "forms": [{key: int(form[key]) for key in ("required_visible", "unlabeled")} for form in raw["forms"][:20]],
        "phone": {key: int(raw["phone"][key]) for key in ("visible_numbers", "tel_links")},
        "trust": {key: bool(raw["trust"][key]) for key in ("reviews", "contact_person", "references")},
        "first_view_text": _text(raw["first_view_text"], 3000),
    }


class ViewportChecker(Renderer):
    BLOCKED_TYPES = ("media",)

    async def start(self) -> None:
        await self._launch()  # every check gets its own fresh context

    def _skip(self, req) -> bool:
        # No form submissions or other mutating browser requests, even if a page
        # script attempts them on load, timers or scroll. GET can still have
        # application-defined side effects; no blanket promise is possible.
        if req.method not in ("GET", "HEAD") or super()._skip(req):
            return True
        parts = urlsplit(req.url)
        # The check must not count as a visit in the site's own analytics.
        return req.resource_type != "document" and any(t in f"{parts.netloc}{parts.path}" for t in TRACKERS)

    async def check(self, url: str, viewport: Viewport, dynamic_wait_seconds: int = 0) -> ViewportResult:
        dynamic_wait_seconds = dynamic_wait_seconds if dynamic_wait_seconds in (10, 45) else 0
        try:
            return await asyncio.wait_for(self._check_page(url, viewport, dynamic_wait_seconds),
                                          CHECK_TIMEOUT_S + (dynamic_wait_seconds + 16 if dynamic_wait_seconds else 0))
        except TimeoutError:
            return ViewportResult(error="Zeitüberschreitung beim Laden der Seite")
        except Exception as exc:  # noqa: BLE001 - one broken page must not end the run
            log.warning("viewport check failed for %s: %s", url, exc)
            return ViewportResult(error="Seite konnte nicht geprüft werden")

    async def _check_page(self, url: str, viewport: Viewport, dynamic_wait_seconds: int = 0) -> ViewportResult:
        context = await self._new_context(**VIEWPORTS[viewport])
        try:
            page = await context.new_page()
            statuses: list[int] = []
            # goto() returns no response when a busy page times out, so the status is recorded as it arrives.
            page.on("response", lambda r: statuses.append(r.status)
                    if r.request.is_navigation_request() and r.frame == page.main_frame else None)
            try:
                await page.goto(url, wait_until="networkidle", timeout=self.timeout_ms)
            except Exception as exc:  # noqa: BLE001 - a busy page may never go idle; what loaded is still measured
                log.info("viewport navigation incomplete for %s: %s", url, exc)
            if await self._safe_content(page) is None:
                return ViewportResult(error="Seite nicht geladen oder weitergeleitet")
            if statuses and statuses[-1] >= 400:
                return ViewportResult(error=f"Seite antwortet mit HTTP {statuses[-1]}")
            if norm_url(page.url) != norm_url(url):
                return ViewportResult(error="Seite leitet auf eine andere Adresse weiter")
            measurements = _clean(await page.evaluate(_MEASURE))
            shot = await page.screenshot(type="jpeg", quality=70, full_page=False)
            if dynamic_wait_seconds:
                measurements["dynamic_states"] = await self._dynamic_states(page, url, dynamic_wait_seconds)
            return ViewportResult(measurements, shot)
        finally:
            await context.close()


    async def _dynamic_states(self, page, url: str, wait: int) -> dict:
        """Bounded, opt-in observation in the same context. The first shot remains unchanged."""
        async def sample():
            if norm_url(page.url) != norm_url(url) or await self._safe_content(page) is None:
                return None
            # Only CTA observations are used by the follow-up rules; don't keep
            # extra page texts or form metadata for these optional samples.
            return {"ctas": _clean(await page.evaluate(_MEASURE))["ctas"]}

        states = {}
        await asyncio.sleep(wait)
        try:
            states["delayed"] = await asyncio.wait_for(sample(), 4)
            if states["delayed"] is None:
                return states
            # Scroll only within this document, no pointer, clicks, focus changes or
            # form inputs. Measure actual resulting viewport; infinite scroll may
            # extend the page, so this is a single 50%-of-current-height sample.
            moved = await asyncio.wait_for(page.evaluate("""() => {
                const max = document.documentElement.scrollHeight - innerHeight;
                if (max <= 0) return false;
                scrollTo({top: Math.round(max * .5), behavior: 'instant'});
                return scrollY > 0;
            }"""), 3)
            if moved:
                await asyncio.sleep(1)
                states["scrolled"] = await asyncio.wait_for(sample(), 4)
        except Exception as exc:  # noqa: BLE001 - optional state must not discard the initial measurement
            log.info("CRO dynamic state unavailable for %s: %s", url, exc)
        return states
