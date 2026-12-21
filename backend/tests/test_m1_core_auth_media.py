"""Milestone M1 unit & integration tests: Core, SQLite Schema/Seed, Auth/Devices, Media Pipeline."""

from __future__ import annotations

import concurrent.futures
import http.cookiejar
import json
import socket
import sqlite3
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

import uvicorn
from PIL import Image, ImageChops, ImageDraw

from backend.app.auth.service import hash_session_token, verify_password
from backend.app.config import Settings
from backend.app.db.connection import db_session
from backend.app.db.schema import SCHEMA_TABLES, init_db
from backend.app.db.seed import DEMO_USER_EMAIL, DEMO_USER_PASSWORD, seed_database
from backend.app.main import create_app
from backend.app.media.generator import (
    COVER_SIZE,
    SINGLE_PAGE_SIZE,
    SPREAD_PAGE_SIZE,
    bootstrap_sample_library,
    render_manga_page,
)
from backend.app.media.scramble import (
    generate_tile_permutation,
    scramble_image,
    unscramble_image,
)
from backend.app.media.watermark import apply_watermark


def _find_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


class _LiveServerMixin:
    """Spins up an isolated FastAPI + uvicorn server on an ephemeral localhost port."""

    tmpdir: tempfile.TemporaryDirectory[str]
    db_path: Path
    media_dir: Path
    base_url: str
    server: uvicorn.Server
    thread: threading.Thread

    def start_server(self) -> None:
        self.tmpdir = tempfile.TemporaryDirectory(prefix="mangahk_m1_test_")
        root = Path(self.tmpdir.name)
        self.db_path = root / "test_mangahk.db"
        self.media_dir = root / "private_media"
        self.media_dir.mkdir(parents=True, exist_ok=True)
        port = _find_free_port()
        settings = Settings(
            host="127.0.0.1",
            port=port,
            db_path=self.db_path,
            media_dir=self.media_dir,
            frontend_dir=root / "nonexistent_frontend",
            secret_key="test-secret-key-m1",
            max_devices=3,
            cookie_secure=False,
        )
        app = create_app(settings)
        config = uvicorn.Config(app, host="127.0.0.1", port=port, log_level="error")
        self.server = uvicorn.Server(config)
        self.thread = threading.Thread(target=self.server.run, daemon=True)
        self.thread.start()

        deadline = time.monotonic() + 5.0
        while not self.server.started:
            if time.monotonic() > deadline:
                raise RuntimeError("Timed out waiting for uvicorn test server to start")
            time.sleep(0.02)
        self.base_url = f"http://127.0.0.1:{port}"

    def stop_server(self) -> None:
        self.server.should_exit = True
        self.thread.join(timeout=5.0)
        self.tmpdir.cleanup()

    def request_json(
        self,
        method: str,
        path: str,
        body: dict[str, Any] | None = None,
        *,
        headers: dict[str, str] | None = None,
        opener: urllib.request.OpenerDirector | None = None,
    ) -> tuple[int, dict[str, Any], dict[str, str]]:
        url = f"{self.base_url}{path}"
        req_headers = {"Accept": "application/json"}
        if headers:
            req_headers.update(headers)
        data: bytes | None = None
        if body is not None:
            data = json.dumps(body).encode("utf-8")
            req_headers["Content-Type"] = "application/json"

        req = urllib.request.Request(url, data=data, headers=req_headers, method=method)
        client = opener or urllib.request.build_opener()
        try:
            with client.open(req, timeout=10) as resp:
                raw = resp.read().decode("utf-8")
                parsed = json.loads(raw) if raw else {}
                return resp.status, parsed, dict(resp.headers.items())
        except urllib.error.HTTPError as exc:
            raw = exc.read().decode("utf-8")
            parsed = json.loads(raw) if raw else {}
            return exc.code, parsed, dict(exc.headers.items())


class TestM1DatabaseSchemaAndSeed(unittest.TestCase):
    def setUp(self) -> None:
        self.tmpdir = tempfile.TemporaryDirectory(prefix="mangahk_db_test_")
        self.db_path = Path(self.tmpdir.name) / "schema_test.db"

    def tearDown(self) -> None:
        self.tmpdir.cleanup()

    def test_schema_creates_all_20_tables_with_wal_and_fk(self) -> None:
        init_db(self.db_path)
        with db_session(self.db_path) as conn:
            tables = {
                row["name"]
                for row in conn.execute(
                    "SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%'"
                ).fetchall()
            }
            self.assertEqual(tables, set(SCHEMA_TABLES))
            self.assertEqual(len(SCHEMA_TABLES), 20)

            journal_mode = conn.execute("PRAGMA journal_mode;").fetchone()[0]
            fk_enabled = conn.execute("PRAGMA foreign_keys;").fetchone()[0]
            self.assertEqual(str(journal_mode).lower(), "wal")
            self.assertEqual(int(fk_enabled), 1)

    def test_idempotent_seed_and_coiao_class_iii_rejection(self) -> None:
        seed_database(self.db_path)
        seed_database(self.db_path)  # Must be idempotent

        with db_session(self.db_path) as conn:
            pub_rows = conn.execute("SELECT * FROM publishers").fetchall()
            self.assertGreaterEqual(len(pub_rows), 3)
            for pub in pub_rows:
                self.assertEqual(pub["territory"], "HK,MO")
                self.assertTrue(pub["license_prefix"].startswith("MHK-"))

            series_rows = conn.execute("SELECT * FROM series").fetchall()
            self.assertEqual(len(series_rows), 4)
            coiao_classes = {r["coiao_class"] for r in series_rows}
            self.assertEqual(coiao_classes, {"CLASS_I", "CLASS_15", "CLASS_II_18"})

            vol_count = conn.execute("SELECT COUNT(*) FROM volumes").fetchone()[0]
            ch_count = conn.execute("SELECT COUNT(*) FROM chapters").fetchone()[0]
            self.assertEqual(vol_count, 8)
            self.assertEqual(ch_count, 20)

            # Verify free preview (Ch 1-2), back-catalog (Ch 3-4), and new release (Ch 5)
            free_chs = conn.execute("SELECT COUNT(*) FROM chapters WHERE is_free_preview = 1").fetchone()[0]
            bc_chs = conn.execute("SELECT COUNT(*) FROM chapters WHERE is_back_catalog = 1").fetchone()[0]
            new_chs = conn.execute(
                "SELECT COUNT(*) FROM chapters WHERE is_free_preview = 0 AND is_back_catalog = 0"
            ).fetchone()[0]
            self.assertEqual(free_chs, 8)
            self.assertEqual(bc_chs, 8)
            self.assertEqual(new_chs, 4)

            # Verify demo user & wallet
            demo = conn.execute("SELECT * FROM users WHERE email = ?", (DEMO_USER_EMAIL,)).fetchone()
            self.assertIsNotNone(demo)
            assert demo is not None
            self.assertNotEqual(demo["password_hash"], DEMO_USER_PASSWORD)
            self.assertTrue(demo["password_hash"].startswith("pbkdf2_sha256$"))
            self.assertTrue(verify_password(DEMO_USER_PASSWORD, demo["password_hash"]))
            wallet = conn.execute("SELECT balance_coins FROM coin_wallets WHERE user_id = ?", (demo["id"],)).fetchone()
            self.assertIsNotNone(wallet)
            assert wallet is not None
            self.assertEqual(int(wallet["balance_coins"]), 300)

            # Verify COIAO Class III is strictly rejected by SQLite CHECK constraint
            pub_id = pub_rows[0]["id"]
            with self.assertRaises(sqlite3.IntegrityError):
                conn.execute(
                    """
                    INSERT INTO series (
                        slug, publisher_id, title_zh_hk, title_en, title_ja,
                        author_zh_hk, author_en, author_ja, synopsis_zh_hk, synopsis_en,
                        demographic, status, coiao_class, cover_path, cover_safe_path,
                        license_id, copyright_notice, created_at, updated_at
                    ) VALUES (
                        'illegal-class-iii', ?, '非法', 'Illegal', '違法',
                        'A', 'A', 'A', 'S', 'S',
                        'SEINEN', 'ONGOING', 'CLASS_III', 'c.png', 'cs.png',
                        'MHK-BAD-1', 'c', '2026-01-01T00:00:00Z', '2026-01-01T00:00:00Z'
                    )
                    """,
                    (pub_id,),
                )


class TestM1AuthDevicesAndHealth(unittest.TestCase, _LiveServerMixin):
    def setUp(self) -> None:
        self.start_server()
        seed_database(self.db_path)

    def tearDown(self) -> None:
        self.stop_server()

    def test_health_endpoint_and_unknown_api_404(self) -> None:
        status_code, data, headers = self.request_json("GET", "/api/health")
        self.assertEqual(status_code, 200)
        self.assertEqual(data["status"], "ok")
        self.assertEqual(data["brand"], "漫港 MangaHK")
        self.assertTrue(data["db_ready"])
        self.assertIn("auth", data["mounted_modules"])
        self.assertEqual(headers.get("x-content-type-options"), "nosniff")

        status_404, data_404, _ = self.request_json("GET", "/api/does-not-exist")
        self.assertEqual(status_404, 404)
        self.assertEqual(data_404["detail"]["code"], "NOT_FOUND")

    def test_register_cookie_bearer_logout_and_password_hashing(self) -> None:
        jar = http.cookiejar.CookieJar()
        cookie_opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))

        status_code, reg, headers = self.request_json(
            "POST",
            "/api/auth/register",
            {
                "email": "Reader.HK@example.com",
                "password": "StrongPassword2026!",
                "display_name": "港漫讀者",
                "device_name": "iPhone 16 Pro",
            },
            opener=cookie_opener,
        )
        self.assertEqual(status_code, 201)
        self.assertEqual(reg["user"]["email"], "reader.hk@example.com")
        self.assertTrue(reg["token"])
        self.assertEqual(reg["device"]["device_name"], "iPhone 16 Pro")
        set_cookie = headers.get("set-cookie", "")
        self.assertIn("mangahk_session=", set_cookie)
        self.assertIn("HttpOnly", set_cookie)

        # Verify password & token are hashed in SQLite (never plaintext)
        with db_session(self.db_path) as conn:
            urow = conn.execute("SELECT password_hash FROM users WHERE email = ?", ("reader.hk@example.com",)).fetchone()
            assert urow is not None
            self.assertNotEqual(urow["password_hash"], "StrongPassword2026!")
            self.assertTrue(urow["password_hash"].startswith("pbkdf2_sha256$"))

            srow = conn.execute("SELECT token_hash FROM user_sessions").fetchone()
            assert srow is not None
            self.assertNotEqual(srow["token_hash"], reg["token"])
            self.assertEqual(srow["token_hash"], hash_session_token(reg["token"]))

        # Duplicate email rejected with 409
        dup_status, dup_body, _ = self.request_json(
            "POST",
            "/api/auth/register",
            {
                "email": "reader.hk@example.com",
                "password": "AnotherPassword99!",
                "display_name": "Duplicate",
            },
        )
        self.assertEqual(dup_status, 409)
        self.assertEqual(dup_body["detail"]["code"], "EMAIL_EXISTS")

        # /api/auth/me works via HttpOnly cookie
        me_status, me_cookie, _ = self.request_json("GET", "/api/auth/me", opener=cookie_opener)
        self.assertEqual(me_status, 200)
        self.assertEqual(me_cookie["user"]["email"], "reader.hk@example.com")
        self.assertEqual(me_cookie["wallet_balance_coins"], 0)
        self.assertIsNone(me_cookie["subscription"])
        self.assertTrue(me_cookie["rental_ticket_available"])
        self.assertEqual(len(me_cookie["devices"]), 1)

        # /api/auth/me also works via Authorization: Bearer <token>
        me_bearer_status, me_bearer, _ = self.request_json(
            "GET",
            "/api/auth/me",
            headers={"Authorization": f"Bearer {reg['token']}"},
        )
        self.assertEqual(me_bearer_status, 200)
        self.assertEqual(me_bearer["user"]["id"], reg["user"]["id"])

        # Logout revokes session
        out_status, out_body, _ = self.request_json("POST", "/api/auth/logout", opener=cookie_opener)
        self.assertEqual(out_status, 200)
        self.assertTrue(out_body["ok"])

        after_status, _, _ = self.request_json(
            "GET",
            "/api/auth/me",
            headers={"Authorization": f"Bearer {reg['token']}"},
        )
        self.assertEqual(after_status, 401)

    def test_max_3_device_limit_reuse_and_revocation(self) -> None:
        # Bad password fails
        bad_status, bad_body, _ = self.request_json(
            "POST",
            "/api/auth/login",
            {"email": DEMO_USER_EMAIL, "password": "WrongPassword!", "device_name": "Bad"},
        )
        self.assertEqual(bad_status, 401)
        self.assertEqual(bad_body["detail"]["code"], "INVALID_CREDENTIALS")

        # Login on 3 distinct devices
        sessions: dict[str, dict[str, Any]] = {}
        for dev_name in ("Device 1", "Device 2", "Device 3"):
            st, body, _ = self.request_json(
                "POST",
                "/api/auth/login",
                {"email": DEMO_USER_EMAIL, "password": DEMO_USER_PASSWORD, "device_name": dev_name},
            )
            self.assertEqual(st, 200)
            sessions[dev_name] = body

        # Reusing Device 1 succeeds without consuming a new slot
        reuse_st, reuse_body, _ = self.request_json(
            "POST",
            "/api/auth/login",
            {"email": DEMO_USER_EMAIL, "password": DEMO_USER_PASSWORD, "device_name": "Device 1"},
        )
        self.assertEqual(reuse_st, 200)
        self.assertEqual(reuse_body["device"]["id"], sessions["Device 1"]["device"]["id"])

        # 4th active device rejected with 403 DEVICE_LIMIT_EXCEEDED
        fourth_st, fourth_body, _ = self.request_json(
            "POST",
            "/api/auth/login",
            {"email": DEMO_USER_EMAIL, "password": DEMO_USER_PASSWORD, "device_name": "Device 4"},
        )
        self.assertEqual(fourth_st, 403)
        self.assertEqual(fourth_body["detail"]["code"], "DEVICE_LIMIT_EXCEEDED")

        # List active devices
        dev1_auth = {"Authorization": f"Bearer {reuse_body['token']}"}
        list_st, list_body, _ = self.request_json("GET", "/api/auth/devices", headers=dev1_auth)
        self.assertEqual(list_st, 200)
        self.assertEqual(list_body["active_count"], 3)
        self.assertEqual(list_body["max_devices"], 3)

        # Revoke Device 2 -> invalidates Device 2's token & frees a slot
        dev2_id = sessions["Device 2"]["device"]["id"]
        dev2_token = sessions["Device 2"]["token"]
        rev_st, rev_body, _ = self.request_json("DELETE", f"/api/auth/devices/{dev2_id}", headers=dev1_auth)
        self.assertEqual(rev_st, 200)
        self.assertTrue(rev_body["ok"])
        self.assertEqual(rev_body["revoked_device_id"], dev2_id)

        # Device 2 token is immediately rejected
        dev2_me_st, _, _ = self.request_json(
            "GET",
            "/api/auth/me",
            headers={"Authorization": f"Bearer {dev2_token}"},
        )
        self.assertEqual(dev2_me_st, 401)

        # Now Device 4 can log in cleanly!
        fourth_ok_st, fourth_ok_body, _ = self.request_json(
            "POST",
            "/api/auth/login",
            {"email": DEMO_USER_EMAIL, "password": DEMO_USER_PASSWORD, "device_name": "Device 4"},
        )
        self.assertEqual(fourth_ok_st, 200)
        self.assertEqual(fourth_ok_body["device"]["device_name"], "Device 4")

    def test_concurrent_login_enforces_three_device_limit(self) -> None:
        email = "concurrent.limit@example.hk"
        password = "RaceTestPassword2026!"

        # Register Device 1 and log in Device 2 -> 2 active devices
        reg_st, reg_body, _ = self.request_json(
            "POST",
            "/api/auth/register",
            {
                "email": email,
                "password": password,
                "display_name": "並發測試讀者",
                "device_name": "RaceDev-1",
            },
        )
        self.assertEqual(reg_st, 201)

        dev2_st, _, _ = self.request_json(
            "POST",
            "/api/auth/login",
            {"email": email, "password": password, "device_name": "RaceDev-2"},
        )
        self.assertEqual(dev2_st, 200)

        # Fire 6 concurrent logins for 6 distinct new devices competing for the 3rd slot
        num_threads = 6
        barrier = threading.Barrier(num_threads)

        def _attempt_login(idx: int) -> tuple[int, dict[str, Any]]:
            barrier.wait(timeout=5.0)
            st, body, _ = self.request_json(
                "POST",
                "/api/auth/login",
                {"email": email, "password": password, "device_name": f"RaceDev-{idx + 3}"},
            )
            return st, body

        with concurrent.futures.ThreadPoolExecutor(max_workers=num_threads) as pool:
            results = list(pool.map(_attempt_login, range(num_threads)))

        statuses = [st for st, _ in results]
        ok_results = [(st, body) for st, body in results if st == 200]
        rejected_results = [(st, body) for st, body in results if st == 403]

        self.assertEqual(len(ok_results), 1, f"Expected exactly 1 login to succeed, got statuses={statuses}")
        self.assertEqual(len(rejected_results), 5, f"Expected 5 logins rejected with 403, got statuses={statuses}")
        for _, body in rejected_results:
            self.assertEqual(body["detail"]["code"], "DEVICE_LIMIT_EXCEEDED")

        # Verify active_count is strictly 3
        auth_headers = {"Authorization": f"Bearer {reg_body['token']}"}
        list_st, list_body, _ = self.request_json("GET", "/api/auth/devices", headers=auth_headers)
        self.assertEqual(list_st, 200)
        self.assertEqual(list_body["active_count"], 3)
        self.assertEqual(list_body["max_devices"], 3)

    def test_coiao_verify_adult_endpoint(self) -> None:
        st, login_body, _ = self.request_json(
            "POST",
            "/api/auth/login",
            {"email": DEMO_USER_EMAIL, "password": DEMO_USER_PASSWORD, "device_name": "COIAO Test Device"},
        )
        self.assertEqual(st, 200)
        auth_headers = {"Authorization": f"Bearer {login_body['token']}"}
        self.assertFalse(login_body["user"]["is_adult_verified"])

        # Reject incomplete confirmations
        for bad_payload in (
            {"confirm_age_18": True, "coiao_warning_accepted": False},
            {"confirm_age_18": False, "coiao_warning_accepted": True},
            {"confirm_age_18": False, "coiao_warning_accepted": False},
        ):
            bad_st, bad_body, _ = self.request_json(
                "POST", "/api/auth/verify-adult", bad_payload, headers=auth_headers
            )
            self.assertEqual(bad_st, 400)
            self.assertEqual(bad_body["detail"]["code"], "COIAO_CONFIRMATION_REQUIRED")

        # Accept valid confirmation
        ok_st, ok_body, _ = self.request_json(
            "POST",
            "/api/auth/verify-adult",
            {"confirm_age_18": True, "coiao_warning_accepted": True},
            headers=auth_headers,
        )
        self.assertEqual(ok_st, 200)
        self.assertTrue(ok_body["user"]["is_adult_verified"])
        self.assertTrue(ok_body["user"]["coiao_warning_accepted"])
        self.assertIsNotNone(ok_body["user"]["adult_verified_at"])

    def test_private_media_never_served_statically(self) -> None:
        bootstrap_sample_library(db_path=self.db_path, media_dir=self.media_dir, pages_per_chapter=2)
        for path in (
            "/covers/neon-kowloon-blade.png",
            "/pages/neon-kowloon-blade/ch_001/p_001.png",
            "/private_media/covers/neon-kowloon-blade.png",
            "/data/private_media/covers/neon-kowloon-blade.png",
        ):
            st, _, _ = self.request_json("GET", path)
            self.assertEqual(st, 404, f"Private media path {path} must never be served statically")


class TestM1MediaScrambleAndWatermark(unittest.TestCase):
    def test_mulberry32_cross_language_vectors(self) -> None:
        expected_vectors = {
            0: [14, 9, 11, 3, 10, 15, 6, 1, 13, 5, 4, 0, 8, 12, 7, 2],
            1: [10, 5, 2, 6, 13, 12, 1, 0, 9, 4, 8, 14, 7, 11, 15, 3],
            42: [9, 7, 2, 14, 5, 3, 4, 15, 8, 13, 1, 6, 11, 0, 10, 12],
            48291: [2, 4, 13, 12, 10, 8, 5, 1, 6, 14, 3, 15, 7, 0, 9, 11],
            999999: [8, 15, 9, 13, 3, 1, 10, 5, 12, 2, 0, 4, 11, 6, 14, 7],
            0xDEADBEEF: [1, 4, 13, 6, 12, 5, 3, 9, 7, 11, 15, 14, 0, 8, 2, 10],
        }
        for seed, expected in expected_vectors.items():
            self.assertEqual(generate_tile_permutation(seed, 4), expected)

    def test_scrambler_exact_reversibility_standard_and_odd_dimensions(self) -> None:
        for width, height, seed in (
            (896, 1280, 48291),
            (1792, 1280, 999999),
            (333, 517, 42),
            (101, 73, 0xDEADBEEF),
            (3, 3, 7),
        ):
            img = Image.new("RGB", (width, height))
            draw = ImageDraw.Draw(img)
            # Distinct spatial color gradient + diagonal lines so tile swaps are unmistakable
            for y in range(0, height, max(1, height // 16)):
                draw.rectangle((0, y, width, min(height, y + max(1, height // 16))), fill=((y * 7) % 256, (y * 13) % 256, 180))
            draw.line((0, 0, width - 1, height - 1), fill=(255, 255, 255), width=max(1, min(width, height) // 20))
            draw.rectangle((width // 5, height // 5, width // 2, height // 2), fill=(220, 40, 90))

            scrambled = scramble_image(img, seed=seed, grid=4)
            unscrambled = unscramble_image(scrambled, seed=seed, grid=4)

            self.assertEqual(scrambled.size, img.size)
            self.assertEqual(unscrambled.size, img.size)
            self.assertEqual(unscrambled.tobytes(), img.tobytes())
            if width >= 4 and height >= 4:
                self.assertNotEqual(scrambled.tobytes(), img.tobytes())

    def test_forensic_watermark_subtle_deterministic_and_mode_preserving(self) -> None:
        base_rgb = Image.new("RGB", (896, 1280), (242, 242, 246))
        wm_text = "MangaHK · U#12 · 2026-12-16"

        wm1 = apply_watermark(base_rgb, wm_text)
        wm2 = apply_watermark(base_rgb, wm_text)
        self.assertEqual(wm1.size, base_rgb.size)
        self.assertEqual(wm1.mode, "RGB")
        self.assertEqual(wm1.tobytes(), wm2.tobytes())

        diff = ImageChops.difference(base_rgb, wm1)
        diff_bytes = diff.tobytes()
        mean_abs_diff = sum(diff_bytes) / len(diff_bytes)
        self.assertGreater(mean_abs_diff, 0.05)
        self.assertLess(mean_abs_diff, 15.0)

        # RGBA preservation + empty text no-op
        base_rgba = Image.new("RGBA", (400, 300), (255, 255, 255, 255))
        wm_rgba = apply_watermark(base_rgba, wm_text)
        self.assertEqual(wm_rgba.mode, "RGBA")
        self.assertEqual(apply_watermark(base_rgb, "   ").tobytes(), base_rgb.tobytes())

    def test_procedural_generator_determinism_pngs_and_spreads(self) -> None:
        # Determinism check on rendered manga page
        p1 = render_manga_page(
            slug="neon-kowloon-blade",
            series_title_zh_hk="霓虹九龍刃",
            chapter_number=1,
            chapter_title_zh_hk="第一話：維港霓虹下的拔刀",
            page_number=1,
            is_spread=False,
        )
        p2 = render_manga_page(
            slug="neon-kowloon-blade",
            series_title_zh_hk="霓虹九龍刃",
            chapter_number=1,
            chapter_title_zh_hk="第一話：維港霓虹下的拔刀",
            page_number=1,
            is_spread=False,
        )
        self.assertEqual(p1.size, SINGLE_PAGE_SIZE)
        self.assertEqual(p1.tobytes(), p2.tobytes())

        with tempfile.TemporaryDirectory(prefix="mangahk_media_test_") as tmp:
            root = Path(tmp)
            db_path = root / "media_test.db"
            media_dir = root / "private_media"
            result = bootstrap_sample_library(
                db_path=db_path,
                media_dir=media_dir,
                force=True,
                pages_per_chapter=6,
            )
            self.assertEqual(result["media"]["series"], 4)
            self.assertEqual(result["media"]["covers_generated"], 4)
            self.assertEqual(result["media"]["pages_generated"], 120)
            self.assertGreaterEqual(result["media"]["spreads_total"], 4)

            with db_session(db_path) as conn:
                # Verify all 4 covers & safe covers exist and have valid PNG dimensions
                for srow in conn.execute("SELECT slug, cover_path, cover_safe_path FROM series").fetchall():
                    cpath = media_dir / srow["cover_path"]
                    spath = media_dir / srow["cover_safe_path"]
                    self.assertTrue(cpath.is_file(), f"Missing cover {cpath}")
                    self.assertTrue(spath.is_file(), f"Missing safe cover {spath}")
                    with Image.open(cpath) as img:
                        self.assertEqual(img.format, "PNG")
                        self.assertEqual(img.size, COVER_SIZE)

                # Verify pages table integrity, PNG format, divisibility by 4, and spreads
                page_rows = conn.execute("SELECT * FROM pages").fetchall()
                self.assertEqual(len(page_rows), 120)
                spread_rows = [r for r in page_rows if int(r["is_spread"]) == 1]
                self.assertGreaterEqual(len(spread_rows), 4)

                # Spot-check first page of every chapter + all spread pages
                checked = [r for r in page_rows if int(r["page_number"]) == 1 or int(r["is_spread"]) == 1]
                for prow in checked:
                    fpath = media_dir / prow["file_path"]
                    self.assertTrue(fpath.is_file(), f"Missing page PNG {fpath}")
                    expected_size = SPREAD_PAGE_SIZE if int(prow["is_spread"]) == 1 else SINGLE_PAGE_SIZE
                    self.assertEqual((int(prow["width"]), int(prow["height"])), expected_size)
                    self.assertEqual(int(prow["width"]) % 4, 0)
                    self.assertEqual(int(prow["height"]) % 4, 0)
                    with Image.open(fpath) as img:
                        self.assertEqual(img.format, "PNG")
                        self.assertEqual(img.size, expected_size)


if __name__ == "__main__":
    unittest.main()
