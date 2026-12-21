"""Playwright Chromium helpers, viewport presets, and DOM/Canvas assertions."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any, Iterable, Optional

if not os.environ.get("PLAYWRIGHT_BROWSERS_PATH") and Path("/opt/ms-playwright").is_dir():
    os.environ["PLAYWRIGHT_BROWSERS_PATH"] = "/opt/ms-playwright"


CHROMIUM_LAUNCH_ARGS = [
    "--no-sandbox",
    "--disable-setuid-sandbox",
    "--disable-dev-shm-usage",
    "--disable-gpu",
]


def launch_chromium(playwright: Any, *, headless: bool = True) -> Any:
    """Launch Chromium with container-safe flags."""
    return playwright.chromium.launch(headless=headless, args=CHROMIUM_LAUNCH_ARGS)


def new_desktop_context(browser: Any) -> Any:
    """Create a Desktop (1280x800, zh-HK) browser context."""
    return browser.new_context(
        viewport={"width": 1280, "height": 800},
        locale="zh-HK",
        service_workers="allow",
    )


def new_mobile_context(browser: Any) -> Any:
    """Create a Mobile (390x844, touch, 2x DPR, zh-HK) browser context."""
    return browser.new_context(
        viewport={"width": 390, "height": 844},
        is_mobile=True,
        has_touch=True,
        device_scale_factor=2,
        locale="zh-HK",
        service_workers="allow",
    )


class PageDiagnostics:
    """Captures console errors, uncaught page errors, and unexpected HTTP >=400 responses."""

    def __init__(self, page: Any) -> None:
        self.console_errors: list[str] = []
        self.page_errors: list[str] = []
        self.http_errors: list[tuple[int, str]] = []
        self._allowed_statuses: set[int] = set()

        page.on("console", self._on_console)
        page.on("pageerror", self._on_pageerror)
        page.on("response", self._on_response)

    def allow_status(self, *statuses: int) -> "PageDiagnostics":
        for code in statuses:
            self._allowed_statuses.add(int(code))
        return self

    def _on_console(self, msg: Any) -> None:
        try:
            if msg.type == "error":
                text = str(msg.text)
                # Ignore browser-logged expected HTTP 402/403 network console messages when allowed
                if self._allowed_statuses and any(
                    f"status of {code}" in text for code in self._allowed_statuses
                ):
                    return
                self.console_errors.append(text)
        except Exception:
            pass

    def _on_pageerror(self, exc: Any) -> None:
        self.page_errors.append(str(exc))

    def _on_response(self, response: Any) -> None:
        try:
            status = int(response.status)
            if status >= 400 and status not in self._allowed_statuses:
                self.http_errors.append((status, str(response.url)))
        except Exception:
            pass

    def assert_clean(self, *, ignore_http_errors: bool = False) -> None:
        issues: list[str] = []
        if self.page_errors:
            issues.append(f"Uncaught page errors: {self.page_errors}")
        if self.console_errors:
            issues.append(f"Console errors: {self.console_errors}")
        if not ignore_http_errors and self.http_errors:
            issues.append(f"Unexpected HTTP >=400 responses: {self.http_errors}")
        if issues:
            raise AssertionError("Page diagnostics failed:\n" + "\n".join(issues))


_CANVAS_STATS_FN = """() => {
    const canvases = Array.from(document.querySelectorAll('canvas')).filter(c => {
        const r = c.getBoundingClientRect();
        return c.width > 100 && c.height > 100 && r.width > 50 && r.height > 50;
    });
    let best = { width: 0, height: 0, nonTransparent: 0, distinctColors: 0, canvasCount: canvases.length };
    for (const c of canvases) {
        const ctx = c.getContext('2d');
        if (!ctx) continue;
        const w = c.width;
        const h = c.height;
        const colors = new Set();
        let nonTransparent = 0;
        const steps = 20;
        for (let ix = 0; ix < steps; ix++) {
            for (let iy = 0; iy < steps; iy++) {
                const x = Math.min(w - 1, Math.floor((ix + 0.5) * w / steps));
                const y = Math.min(h - 1, Math.floor((iy + 0.5) * h / steps));
                const data = ctx.getImageData(x, y, 1, 1).data;
                if (data[3] > 0) {
                    nonTransparent++;
                    const bucket = `${data[0] >> 3},${data[1] >> 3},${data[2] >> 3}`;
                    colors.add(bucket);
                }
            }
        }
        if (
            colors.size > best.distinctColors ||
            (colors.size === best.distinctColors && nonTransparent > best.nonTransparent)
        ) {
            best = {
                width: w,
                height: h,
                nonTransparent,
                distinctColors: colors.size,
                canvasCount: canvases.length,
            };
        }
    }
    return best;
}"""


def assert_canvas_rendered(
    page: Any,
    *,
    min_distinct_colors: int = 3,
    timeout_ms: int = 15000,
) -> dict[str, Any]:
    """Wait for a rendered HTML5 <canvas> and verify it contains non-blank drawn pixels."""
    poll_js = f"""(minColors) => {{
        const getStats = {_CANVAS_STATS_FN};
        const best = getStats();
        if (best.canvasCount > 0 && best.nonTransparent > 50 && best.distinctColors >= minColors) {{
            return best;
        }}
        return null;
    }}"""

    try:
        handle = page.wait_for_function(poll_js, arg=min_distinct_colors, timeout=timeout_ms)
        stats = handle.json_value()
    except Exception as exc:
        if exc.__class__.__name__ != "TimeoutError":
            raise
        stats = page.evaluate(_CANVAS_STATS_FN)
        if stats["canvasCount"] == 0:
            raise AssertionError(
                f"No sized HTML5 <canvas> (>100x100) found within {timeout_ms}ms: {stats}"
            ) from exc
        if stats["nonTransparent"] <= 50:
            raise AssertionError(
                f"Canvas appears blank/transparent after {timeout_ms}ms: {stats}"
            ) from exc
        raise AssertionError(
            f"Canvas has too few distinct colors ({stats['distinctColors']} < {min_distinct_colors}) "
            f"after {timeout_ms}ms: {stats}"
        ) from exc

    if stats["nonTransparent"] <= 50:
        raise AssertionError(f"Canvas appears blank/transparent: {stats}")
    if stats["distinctColors"] < min_distinct_colors:
        raise AssertionError(
            f"Canvas has too few distinct colors ({stats['distinctColors']} < {min_distinct_colors}): {stats}"
        )
    return stats


def assert_no_horizontal_overflow(page: Any, *, tolerance_px: int = 2) -> None:
    """Assert that the page has no horizontal scroll overflow."""
    metrics = page.evaluate(
        """() => ({
            scrollWidth: Math.max(
                document.documentElement.scrollWidth || 0,
                document.body ? (document.body.scrollWidth || 0) : 0
            ),
            clientWidth: document.documentElement.clientWidth || 0,
            innerWidth: window.innerWidth || 0
        })"""
    )
    viewport = getattr(page, "viewport_size", None)
    candidates = [metrics["clientWidth"], metrics["innerWidth"]]
    if isinstance(viewport, dict) and viewport.get("width"):
        candidates.append(int(viewport["width"]))
    positive_candidates = [w for w in candidates if w > 0]
    allowed_width = min(positive_candidates) if positive_candidates else metrics["innerWidth"]
    if metrics["scrollWidth"] > allowed_width + tolerance_px:
        raise AssertionError(
            f"Horizontal overflow detected: scrollWidth={metrics['scrollWidth']}px > "
            f"allowedWidth={allowed_width}px "
            f"(clientWidth={metrics['clientWidth']}px, innerWidth={metrics['innerWidth']}px, "
            f"viewport={viewport}, tolerance={tolerance_px}px)"
        )
