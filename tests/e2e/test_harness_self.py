"""Self-tests for the 漫港 MangaHK E2E harness, HTTP client, Playwright browser helpers, and CLI runner.

Runnable immediately without `backend/` existing yet by spinning up isolated temporary
mock servers under /tmp (cleaned up automatically).
"""

from __future__ import annotations

import http.server
import json
import os
import shutil
import socketserver
import tempfile
import threading
import unittest
from pathlib import Path

from playwright.sync_api import sync_playwright

from tests.e2e.browser import (
    PageDiagnostics,
    assert_canvas_rendered,
    assert_no_horizontal_overflow,
    launch_chromium,
    new_desktop_context,
    new_mobile_context,
)
from tests.e2e.harness import HarnessStartupError, ManagedServer, find_free_port
from tests.e2e.http_client import ApiClient
from tests.e2e.run_e2e import build_parser, resolve_tiers, run_cli


MOCK_CANVAS_HTML = """<!doctype html>
<html lang="zh-HK">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>漫港 MangaHK Harness Smoke</title>
  <style>
    body { margin: 0; font-family: sans-serif; background: #111; color: #fff; overflow-x: hidden; }
    canvas { display: block; margin: 12px auto; max-width: 100%; }
  </style>
</head>
<body>
  <h1>漫港 MangaHK</h1>
  <canvas id="manga-canvas" width="320" height="440"></canvas>
  <script>
    const c = document.getElementById('manga-canvas');
    const ctx = c.getContext('2d');
    ctx.fillStyle = '#ffffff';
    ctx.fillRect(0, 0, 320, 440);
    ctx.fillStyle = '#1d4ed8';
    ctx.fillRect(20, 20, 120, 180);
    ctx.fillStyle = '#dc2626';
    ctx.fillRect(160, 20, 140, 180);
    ctx.fillStyle = '#16a34a';
    ctx.fillRect(20, 220, 280, 190);
    ctx.fillStyle = '#000000';
    ctx.fillText('MangaHK · U#1', 30, 430);
  </script>
</body>
</html>
"""


MOCK_OVERFLOW_HTML = """<!doctype html>
<html lang="zh-HK">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>Overflow Test</title>
  <style>
    body { margin: 0; font-family: sans-serif; }
    .wide { width: 600px; height: 100px; background: #dc2626; }
  </style>
</head>
<body>
  <div class="wide">600px wide element overflowing 390px mobile viewport</div>
</body>
</html>
"""

MOCK_BLANK_CANVAS_HTML = """<!doctype html>
<html lang="zh-HK">
<head><meta charset="utf-8" /><title>Blank Canvas</title></head>
<body><canvas id="c" width="320" height="440"></canvas></body>
</html>
"""

MOCK_SOLID_CANVAS_HTML = """<!doctype html>
<html lang="zh-HK">
<head><meta charset="utf-8" /><title>Solid Canvas</title></head>
<body>
  <canvas id="c" width="320" height="440"></canvas>
  <script>
    const ctx = document.getElementById('c').getContext('2d');
    ctx.fillStyle = '#ffffff';
    ctx.fillRect(0, 0, 320, 440);
  </script>
</body>
</html>
"""

MOCK_ASYNC_CANVAS_HTML = """<!doctype html>
<html lang="zh-HK">
<head><meta charset="utf-8" /><title>Async Canvas</title></head>
<body>
  <canvas id="c" width="320" height="440"></canvas>
  <script>
    setTimeout(() => {
      const ctx = document.getElementById('c').getContext('2d');
      ctx.fillStyle = '#ffffff';
      ctx.fillRect(0, 0, 320, 440);
      ctx.fillStyle = '#1d4ed8';
      ctx.fillRect(20, 20, 120, 180);
      ctx.fillStyle = '#dc2626';
      ctx.fillRect(160, 20, 140, 180);
      ctx.fillStyle = '#16a34a';
      ctx.fillRect(20, 220, 280, 190);
    }, 250);
  </script>
</body>
</html>
"""


class _MockHealthHandler(http.server.BaseHTTPRequestHandler):
    _HTML_ROUTES = {
        "/": MOCK_CANVAS_HTML,
        "/overflow": MOCK_OVERFLOW_HTML,
        "/blank-canvas": MOCK_BLANK_CANVAS_HTML,
        "/solid-canvas": MOCK_SOLID_CANVAS_HTML,
        "/async-canvas": MOCK_ASYNC_CANVAS_HTML,
    }

    def do_GET(self) -> None:  # noqa: N802
        if self.path == "/api/health":
            payload = json.dumps({"status": "ok", "brand": "漫港 MangaHK"}).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)
        elif self.path in self._HTML_ROUTES:
            payload = self._HTML_ROUTES[self.path].encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)
        else:
            self.send_response(404)
            self.end_headers()

    def log_message(self, format: str, *args) -> None:  # noqa: A002
        pass


def _write_fake_repo(
    root: Path,
    *,
    with_seed: bool = True,
    ignore_sigterm: bool = False,
    crash_immediately: bool = False,
) -> None:
    (root / "backend" / "app").mkdir(parents=True, exist_ok=True)
    (root / "backend" / "__init__.py").write_text("", encoding="utf-8")
    (root / "backend" / "app" / "__init__.py").write_text("", encoding="utf-8")

    if with_seed:
        (root / "backend" / "scripts").mkdir(parents=True, exist_ok=True)
        (root / "backend" / "scripts" / "generate_sample_manga.py").write_text(
            """import os
from pathlib import Path
Path(os.environ["MANGAHK_DB_PATH"]).write_text("seeded-db", encoding="utf-8")
media_dir = Path(os.environ["MANGAHK_MEDIA_DIR"])
media_dir.mkdir(parents=True, exist_ok=True)
(media_dir / "seed_marker.txt").write_text(os.environ["MANGAHK_SECRET_KEY"], encoding="utf-8")
""",
            encoding="utf-8",
        )

    if crash_immediately:
        server_code = """import sys
print("FATAL: simulated immediate server crash", file=sys.stderr, flush=True)
sys.exit(42)
"""
    else:
        sigterm_block = (
            "signal.signal(signal.SIGTERM, signal.SIG_IGN)\n"
            if ignore_sigterm
            else ""
        )
        server_code = f"""import http.server, json, os, signal, socketserver
from pathlib import Path

{sigterm_block}
HOST = os.environ.get("MANGAHK_HOST", "127.0.0.1")
PORT = int(os.environ.get("MANGAHK_PORT", "8000"))

class Handler(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path == "/api/health":
            seeded = Path(os.environ["MANGAHK_DB_PATH"]).exists()
            payload = json.dumps({{
                "status": "ok",
                "brand": "漫港 MangaHK",
                "seeded": seeded,
                "secret": os.environ.get("MANGAHK_SECRET_KEY"),
            }}).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)
        else:
            self.send_response(404)
            self.end_headers()
    def log_message(self, fmt, *args):
        pass

class ReusableTCPServer(socketserver.TCPServer):
    allow_reuse_address = True

with ReusableTCPServer((HOST, PORT), Handler) as httpd:
    httpd.serve_forever()
"""
    (root / "backend" / "app" / "server.py").write_text(server_code, encoding="utf-8")


class _PassSampleTest(unittest.TestCase):
    def test_ok(self) -> None:
        self.assertTrue(True)


class _FailSampleTest(unittest.TestCase):
    def test_fail(self) -> None:
        self.fail("intentional failure")


class TestHarnessSelf(unittest.TestCase):
    def test_01_external_base_url_mode(self) -> None:
        port = find_free_port()
        server = socketserver.TCPServer(("127.0.0.1", port), _MockHealthHandler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            url = f"http://127.0.0.1:{port}"
            with ManagedServer(base_url=url, startup_timeout=5.0) as handle:
                self.assertFalse(handle.managed)
                self.assertEqual(handle.base_url, url)
                resp = ApiClient(handle.base_url, auth_mode="none").get("/api/health")
                self.assertEqual(resp.status_code, 200)
                self.assertEqual(resp.json()["status"], "ok")
        finally:
            server.shutdown()
            server.server_close()

    def test_02_managed_lifecycle_with_seed_and_cleanup(self) -> None:
        fake_repo = Path(tempfile.mkdtemp(prefix="mangahk_fakerepo_"))
        self.addCleanup(shutil.rmtree, fake_repo, True)
        _write_fake_repo(fake_repo, with_seed=True)

        tmp_dir_ref: Path | None = None
        with ManagedServer(repo_root=fake_repo, startup_timeout=10.0) as handle:
            tmp_dir_ref = handle.tmp_dir
            self.assertTrue(handle.managed)
            self.assertIsNotNone(handle.tmp_dir)
            self.assertTrue(handle.db_path.exists())
            self.assertTrue((handle.media_dir / "seed_marker.txt").exists())

            resp = ApiClient(handle.base_url, auth_mode="none").get("/api/health")
            self.assertEqual(resp.status_code, 200)
            data = resp.json()
            self.assertTrue(data["seeded"])
            self.assertEqual(data["secret"], "mangahk-e2e-isolated-secret-key")

        self.assertIsNotNone(tmp_dir_ref)
        self.assertFalse(tmp_dir_ref.exists(), "Temp dir should be cleaned up on exit")

    def test_03_managed_graceful_missing_seed_mode(self) -> None:
        fake_repo = Path(tempfile.mkdtemp(prefix="mangahk_noseed_"))
        self.addCleanup(shutil.rmtree, fake_repo, True)
        _write_fake_repo(fake_repo, with_seed=False)

        with ManagedServer(repo_root=fake_repo, startup_timeout=10.0) as handle:
            resp = ApiClient(handle.base_url, auth_mode="none").get("/api/health")
            self.assertEqual(resp.status_code, 200)
            self.assertFalse(resp.json()["seeded"])

    def test_04_sigkill_escalation_when_sigterm_ignored(self) -> None:
        fake_repo = Path(tempfile.mkdtemp(prefix="mangahk_sigkill_"))
        self.addCleanup(shutil.rmtree, fake_repo, True)
        _write_fake_repo(fake_repo, with_seed=False, ignore_sigterm=True)

        pid_ref: int | None = None
        with ManagedServer(repo_root=fake_repo, startup_timeout=10.0) as handle:
            pid_ref = handle.pid
            self.assertIsNotNone(pid_ref)

        # Verify process is actually terminated after SIGKILL fallback
        with self.assertRaises(ProcessLookupError):
            os.kill(pid_ref, 0)

    def test_05_fail_fast_startup_error_captures_stderr(self) -> None:
        fake_repo = Path(tempfile.mkdtemp(prefix="mangahk_crash_"))
        self.addCleanup(shutil.rmtree, fake_repo, True)
        _write_fake_repo(fake_repo, with_seed=False, crash_immediately=True)

        with self.assertRaises(HarnessStartupError) as ctx:
            with ManagedServer(repo_root=fake_repo, startup_timeout=10.0):
                pass
        self.assertIn("simulated immediate server crash", str(ctx.exception))

    def test_06_playwright_chromium_desktop_and_mobile_canvas_smoke(self) -> None:
        port = find_free_port()
        server = socketserver.TCPServer(("127.0.0.1", port), _MockHealthHandler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            url = f"http://127.0.0.1:{port}"
            with sync_playwright() as pw:
                browser = launch_chromium(pw)
                try:
                    for factory in (new_desktop_context, new_mobile_context):
                        ctx = factory(browser)
                        try:
                            page = ctx.new_page()
                            diag = PageDiagnostics(page)
                            page.goto(url, wait_until="networkidle")
                            stats = assert_canvas_rendered(page, min_distinct_colors=3)
                            self.assertGreaterEqual(stats["distinctColors"], 3)
                            assert_no_horizontal_overflow(page)
                            diag.assert_clean()
                        finally:
                            ctx.close()
                finally:
                    browser.close()
        finally:
            server.shutdown()
            server.server_close()

    def test_07_run_e2e_cli_parsing_and_exit_codes(self) -> None:
        parser = build_parser()
        args_default = parser.parse_args([])
        self.assertEqual(resolve_tiers(args_default), [1, 2, 3, 4])

        args_multi = parser.parse_args(["--tier", "2", "--tier", "4", "-v", "-x"])
        self.assertEqual(resolve_tiers(args_multi), [2, 4])
        self.assertTrue(args_multi.verbose)
        self.assertTrue(args_multi.failfast)

        # Exit code 2 on startup error (unreachable external URL with short timeout)
        bad_port = find_free_port()
        rc2 = run_cli(
            ["--tier", "1", "--base-url", f"http://127.0.0.1:{bad_port}", "--startup-timeout", "0.5"]
        )
        self.assertEqual(rc2, 2)

        # Exit codes 0 and 1 against live mock server
        port = find_free_port()
        server = socketserver.TCPServer(("127.0.0.1", port), _MockHealthHandler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            url = f"http://127.0.0.1:{port}"
            rc0 = run_cli(
                ["--tier", "1", "--base-url", url],
                tier_modules={1: ("Mock Pass", f"{__name__}._PassSampleTest")},
            )
            self.assertEqual(rc0, 0)

            rc1 = run_cli(
                ["--tier", "1", "--base-url", url],
                tier_modules={1: ("Mock Fail", f"{__name__}._FailSampleTest")},
            )
            self.assertEqual(rc1, 1)
        finally:
            server.shutdown()
            server.server_close()

    def test_08_mobile_horizontal_overflow_detected(self) -> None:
        port = find_free_port()
        server = socketserver.TCPServer(("127.0.0.1", port), _MockHealthHandler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            base = f"http://127.0.0.1:{port}"
            with sync_playwright() as pw:
                browser = launch_chromium(pw)
                try:
                    ctx = new_mobile_context(browser)
                    try:
                        page = ctx.new_page()
                        # Responsive page passes at Mobile 390x844
                        page.goto(f"{base}/", wait_until="networkidle")
                        assert_no_horizontal_overflow(page)

                        # 600px overflowing element MUST fail at Mobile 390x844
                        page.goto(f"{base}/overflow", wait_until="networkidle")
                        with self.assertRaises(AssertionError) as err:
                            assert_no_horizontal_overflow(page)
                        self.assertIn("Horizontal overflow detected", str(err.exception))
                    finally:
                        ctx.close()
                finally:
                    browser.close()
        finally:
            server.shutdown()
            server.server_close()

    def test_09_canvas_blank_solid_fail_and_async_passes(self) -> None:
        port = find_free_port()
        server = socketserver.TCPServer(("127.0.0.1", port), _MockHealthHandler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            base = f"http://127.0.0.1:{port}"
            with sync_playwright() as pw:
                browser = launch_chromium(pw)
                try:
                    ctx = new_desktop_context(browser)
                    try:
                        page = ctx.new_page()
                        # Blank transparent canvas fails with AssertionError
                        page.goto(f"{base}/blank-canvas", wait_until="networkidle")
                        with self.assertRaises(AssertionError) as err_blank:
                            assert_canvas_rendered(page, min_distinct_colors=3, timeout_ms=1000)
                        self.assertIn("blank", str(err_blank.exception).lower())

                        # Solid single-color canvas fails with AssertionError
                        page.goto(f"{base}/solid-canvas", wait_until="networkidle")
                        with self.assertRaises(AssertionError) as err_solid:
                            assert_canvas_rendered(page, min_distinct_colors=3, timeout_ms=1000)
                        self.assertIn("distinct colors", str(err_solid.exception).lower())

                        # Async canvas sized immediately and painted after 250ms passes via polling
                        page.goto(f"{base}/async-canvas", wait_until="networkidle")
                        stats = assert_canvas_rendered(page, min_distinct_colors=3, timeout_ms=3000)
                        self.assertGreaterEqual(stats["distinctColors"], 3)
                        self.assertGreater(stats["nonTransparent"], 50)
                    finally:
                        ctx.close()
                finally:
                    browser.close()
        finally:
            server.shutdown()
            server.server_close()


def load_tests(loader: unittest.TestLoader, tests: unittest.TestSuite, pattern: str | None) -> unittest.TestSuite:
    return loader.loadTestsFromTestCase(TestHarnessSelf)


if __name__ == "__main__":
    unittest.main()
