"""Tier 1 — Feature Coverage E2E Tests (Happy-Path API Contracts across Areas A–E).

Opaque-box tests: interact strictly via public HTTP endpoints defined in PROJECT.md.
Never import backend.* modules.
"""

from __future__ import annotations

import unittest
import uuid

from tests.e2e.fixtures import (
    CatalogDiscovery,
    CommerceDiscovery,
    discover_catalog,
    discover_commerce,
    register_fresh_user,
)
from tests.e2e.harness import get_active_base_url
from tests.e2e.http_client import (
    ApiClient,
    assert_valid_image,
    extract_error_text,
    extract_field,
    extract_list,
)


class _Tier1Base(unittest.TestCase):
    base_url: str
    catalog: CatalogDiscovery
    commerce: CommerceDiscovery

    @classmethod
    def setUpClass(cls) -> None:
        cls.base_url = get_active_base_url()
        cls.catalog = discover_catalog(cls.base_url)
        cls.commerce = discover_commerce(cls.base_url)

    def _top_up_coins(self, client: ApiClient, pack: dict | None = None, method: str = "fps") -> dict:
        target_pack = pack or self.commerce.largest_coin_pack or self.commerce.cheapest_coin_pack
        self.assertIsNotNone(target_pack, "No coin packs discovered from /api/commerce/packages")
        resp = client.post(
            "/api/commerce/checkout",
            json_body={
                "item_type": "COIN_PACK",
                "item_id": target_pack["id"],
                "payment_method": method,
                "idempotency_key": f"t1-{uuid.uuid4().hex}",
            },
        )
        self.assertEqual(resp.status_code, 200, f"Coin checkout failed: {extract_error_text(resp)}")
        data = resp.json()
        self.assertIsInstance(data, dict)
        self.assertTrue(data.get("fulfilled"), f"Expected fulfilled=True: {data}")
        return data


# =============================================================================
# Area A: System Health, Authentication, Sessions, Devices & COIAO Verification
# =============================================================================


class TestTier1AreaAAuthAndDevices(_Tier1Base):
    def test_a01_health_endpoint(self) -> None:
        client = ApiClient(self.base_url, auth_mode="none")
        resp = client.get("/api/health")
        self.assertEqual(resp.status_code, 200, extract_error_text(resp))
        data = resp.json()
        self.assertIsInstance(data, dict)
        self.assertEqual(str(data.get("status", "")).lower(), "ok")
        brand = str(data.get("brand", ""))
        self.assertTrue(
            "漫港" in brand or "mangahk" in brand.lower(),
            f"Expected MangaHK brand in /api/health, got: {data}",
        )

    def test_a02_register_sets_token_and_httponly_cookie_and_both_auth_modes(self) -> None:
        uid = uuid.uuid4().hex[:10]
        creds = {
            "email": f"e2e_{uid}@mangahk.test",
            "password": "MangaHK!Pass2026",
            "display_name": f"Reader_{uid[:5]}",
            "device_name": "Web-Safari-HK",
        }
        cookie_client = ApiClient(self.base_url, auth_mode="cookie")
        resp = cookie_client.post("/api/auth/register", json_body=creds)
        self.assertIn(resp.status_code, (200, 201), extract_error_text(resp))
        data = resp.json()
        self.assertIsInstance(data, dict)
        token = extract_field(data, "token", "access_token")
        self.assertTrue(token, f"Missing token in register response: {data}")
        self.assertIsInstance(data.get("user"), dict)
        self.assertIsInstance(data.get("device"), dict)

        set_cookies = resp.headers_all("Set-Cookie")
        self.assertTrue(
            any("mangahk_session" in c and "httponly" in c.lower() for c in set_cookies),
            f"Expected HttpOnly mangahk_session Set-Cookie, got: {set_cookies}",
        )

        # Cookie-only /me
        me_cookie = cookie_client.get("/api/auth/me")
        self.assertEqual(me_cookie.status_code, 200, extract_error_text(me_cookie))
        self.assertEqual(me_cookie.json()["user"]["email"], creds["email"])

        # Bearer-only /me
        bearer_client = ApiClient(self.base_url, auth_mode="bearer")
        bearer_client.set_bearer(str(token))
        me_bearer = bearer_client.get("/api/auth/me")
        self.assertEqual(me_bearer.status_code, 200, extract_error_text(me_bearer))
        self.assertEqual(me_bearer.json()["user"]["email"], creds["email"])

    def test_a03_login_and_me_profile_contract(self) -> None:
        _, _, creds = register_fresh_user(self.base_url, device_name="Desktop-1")
        login_client = ApiClient(self.base_url, auth_mode="bearer")
        resp = login_client.post(
            "/api/auth/login",
            json_body={
                "email": creds["email"],
                "password": creds["password"],
                "device_name": "Desktop-1",
            },
        )
        self.assertEqual(resp.status_code, 200, extract_error_text(resp))
        payload = resp.json()
        token = extract_field(payload, "token", "access_token")
        self.assertTrue(token)
        login_client.set_bearer(str(token))

        me = login_client.get("/api/auth/me")
        self.assertEqual(me.status_code, 200, extract_error_text(me))
        body = me.json()
        self.assertIsInstance(body, dict)
        for key in ("user", "devices", "wallet_balance_coins", "subscription", "rental_ticket_available"):
            self.assertIn(key, body, f"Missing {key!r} in /api/auth/me response: {body}")
        self.assertEqual(body["user"]["email"], creds["email"])
        self.assertEqual(body["wallet_balance_coins"], 0)
        self.assertTrue(body["rental_ticket_available"])

    def test_a04_logout_revokes_session(self) -> None:
        client, _, _ = register_fresh_user(self.base_url)
        out = client.post("/api/auth/logout")
        self.assertEqual(out.status_code, 200, extract_error_text(out))
        self.assertTrue(out.json().get("ok"))

        me_after = client.get("/api/auth/me")
        self.assertEqual(me_after.status_code, 401, f"Expected 401 after logout, got {me_after.status_code}")

    def test_a05_device_list_and_revoke_frees_slot(self) -> None:
        c1, _, creds = register_fresh_user(self.base_url, device_name="iPhone-15-Pro")
        for dev in ("iPad-Air", "MacBook-Chrome"):
            r = ApiClient(self.base_url, auth_mode="none").post(
                "/api/auth/login",
                json_body={"email": creds["email"], "password": creds["password"], "device_name": dev},
            )
            self.assertEqual(r.status_code, 200, extract_error_text(r))

        devs_resp = c1.get("/api/auth/devices")
        self.assertEqual(devs_resp.status_code, 200, extract_error_text(devs_resp))
        devices = extract_list(devs_resp.json(), "devices", "items")
        self.assertEqual(len(devices), 3, f"Expected 3 active devices, got: {devices}")

        target = next(
            (d for d in devices if extract_field(d, "device_name", "name") == "iPad-Air"),
            devices[-1],
        )
        target_id = extract_field(target, "id", "device_id")
        self.assertIsNotNone(target_id)

        del_resp = c1.delete(f"/api/auth/devices/{target_id}")
        self.assertEqual(del_resp.status_code, 200, extract_error_text(del_resp))

        r4 = ApiClient(self.base_url, auth_mode="none").post(
            "/api/auth/login",
            json_body={
                "email": creds["email"],
                "password": creds["password"],
                "device_name": "Android-Pixel-9",
            },
        )
        self.assertEqual(r4.status_code, 200, f"Expected 4th device login after revoke: {extract_error_text(r4)}")

    def test_a06_relogin_existing_device_at_limit_succeeds(self) -> None:
        _, _, creds = register_fresh_user(self.base_url, device_name="Device-Alpha")
        anon = ApiClient(self.base_url, auth_mode="none")
        for dev in ("Device-Beta", "Device-Gamma"):
            r = anon.post(
                "/api/auth/login",
                json_body={"email": creds["email"], "password": creds["password"], "device_name": dev},
            )
            self.assertEqual(r.status_code, 200, extract_error_text(r))

        relogin = anon.post(
            "/api/auth/login",
            json_body={
                "email": creds["email"],
                "password": creds["password"],
                "device_name": "Device-Alpha",
            },
        )
        self.assertEqual(relogin.status_code, 200, extract_error_text(relogin))

    def test_a07_coiao_adult_verification_persists(self) -> None:
        client, _, _ = register_fresh_user(self.base_url, verify_adult=False)
        me_before = client.get("/api/auth/me").json()
        self.assertFalse(bool(me_before["user"].get("is_adult_verified")))

        v = client.post(
            "/api/auth/verify-adult",
            json_body={"confirm_age_18": True, "coiao_warning_accepted": True},
        )
        self.assertEqual(v.status_code, 200, extract_error_text(v))

        me_after = client.get("/api/auth/me").json()
        self.assertTrue(bool(me_after["user"].get("is_adult_verified")))


# =============================================================================
# Area B: Catalog, Discovery, Multilingual Search, Covers & Community
# =============================================================================


class TestTier1AreaBCatalogAndCommunity(_Tier1Base):
    def test_b01_catalog_home_sections_populated(self) -> None:
        client = ApiClient(self.base_url, auth_mode="none")
        resp = client.get("/api/catalog/home")
        self.assertEqual(resp.status_code, 200, extract_error_text(resp))
        data = resp.json()
        self.assertIsInstance(data, dict)
        for section in ("trending", "new_releases", "simulpub_schedule", "editor_picks"):
            self.assertIn(section, data, f"Missing home section {section!r}")
            self.assertGreater(len(data[section]), 0, f"Home section {section!r} is empty")

    def test_b02_series_listing_and_dynamic_filters(self) -> None:
        client = ApiClient(self.base_url, auth_mode="none")
        resp = client.get("/api/catalog/series")
        self.assertEqual(resp.status_code, 200, extract_error_text(resp))
        data = resp.json()
        items = extract_list(data, "items", "series")
        self.assertGreaterEqual(len(items), 4, "Expected at least 4 seeded manga series")
        if isinstance(data, dict) and "total" in data:
            self.assertGreaterEqual(data["total"], len(items))

        sample = items[0]
        coiao = extract_field(sample, "coiao_class", "age_rating")
        if coiao:
            f_resp = client.get("/api/catalog/series", params={"coiao_class": coiao})
            self.assertEqual(f_resp.status_code, 200, extract_error_text(f_resp))
            f_items = extract_list(f_resp.json(), "items", "series")
            self.assertGreater(len(f_items), 0)
            for it in f_items:
                self.assertEqual(extract_field(it, "coiao_class", "age_rating"), coiao)

        status_val = extract_field(sample, "status")
        if status_val:
            s_resp = client.get("/api/catalog/series", params={"status": status_val})
            self.assertEqual(s_resp.status_code, 200, extract_error_text(s_resp))
            self.assertGreater(len(extract_list(s_resp.json(), "items", "series")), 0)

        demo_val = extract_field(sample, "demographic")
        if demo_val:
            d_resp = client.get("/api/catalog/series", params={"demographic": demo_val})
            self.assertEqual(d_resp.status_code, 200, extract_error_text(d_resp))
            self.assertGreater(len(extract_list(d_resp.json(), "items", "series")), 0)

    def test_b03_multilingual_fuzzy_search_zh_en_ja(self) -> None:
        client = ApiClient(self.base_url, auth_mode="none")
        sample = self.catalog.all_series[0]
        slug = extract_field(sample, "slug", "series_slug")
        for field_names in (
            ("title_zh_hk", "title_zh"),
            ("title_en",),
            ("title_ja", "title_jp"),
        ):
            title = extract_field(sample, *field_names)
            if not title:
                continue
            query = str(title).strip()[:4]
            resp = client.get("/api/catalog/series", params={"q": query})
            self.assertEqual(resp.status_code, 200, extract_error_text(resp))
            results = extract_list(resp.json(), "items", "series")
            slugs = [extract_field(r, "slug", "series_slug") for r in results]
            self.assertIn(
                slug,
                slugs,
                f"Search q={query!r} (from {field_names}) did not return {slug!r}; got {slugs}",
            )

    def test_b04_series_detail_license_volumes_chapters_ratings(self) -> None:
        self.assertIsNotNone(self.catalog.safe_series, "No safe series discovered")
        detail = self.catalog.safe_series
        self.assertIn("series", detail)
        self.assertIn("publisher", detail)
        self.assertIn("license_info", detail)
        self.assertIn("volumes", detail)
        self.assertIn("chapters", detail)
        self.assertIn("rating_summary", detail)

        pub_text = str(detail["publisher"]) + " " + str(detail["license_info"])
        self.assertTrue(
            "HK" in pub_text.upper() or "MO" in pub_text.upper() or "香港" in pub_text,
            f"Expected HK/MO territory license metadata, got: {pub_text[:300]}",
        )
        self.assertGreater(len(detail["chapters"]), 0)

    def test_b05_cover_normal_and_mtr_safe_image(self) -> None:
        slug = extract_field(self.catalog.all_series[0], "slug", "series_slug")
        client = ApiClient(self.base_url, auth_mode="none")
        normal = client.get(f"/api/catalog/covers/{slug}")
        info_normal = assert_valid_image(normal)
        self.assertGreater(info_normal["size_bytes"], 100)

        safe = client.get(f"/api/catalog/covers/{slug}", params={"safe": "1"})
        info_safe = assert_valid_image(safe)
        self.assertGreater(info_safe["size_bytes"], 100)

    def test_b06_rating_submit_and_upsert(self) -> None:
        client, _, _ = register_fresh_user(self.base_url)
        series_id = extract_field(self.catalog.all_series[0], "id", "series_id")
        r1 = client.post(f"/api/community/series/{series_id}/ratings", json_body={"score": 5})
        self.assertEqual(r1.status_code, 200, extract_error_text(r1))
        d1 = r1.json()
        self.assertEqual(d1.get("user_rating"), 5)
        count1 = int(d1.get("rating_count", 0))
        self.assertGreaterEqual(count1, 1)

        r2 = client.post(f"/api/community/series/{series_id}/ratings", json_body={"score": 4})
        self.assertEqual(r2.status_code, 200, extract_error_text(r2))
        d2 = r2.json()
        self.assertEqual(d2.get("user_rating"), 4)
        self.assertEqual(int(d2.get("rating_count", 0)), count1, "Upsert should not duplicate rating count")
        avg = float(d2.get("average_rating", 0))
        self.assertGreaterEqual(avg, 1.0)
        self.assertLessEqual(avg, 5.0)

    def test_b07_chapter_comments_normal_and_spoiler(self) -> None:
        client, _, _ = register_fresh_user(self.base_url)
        ch = self.catalog.free_preview_chapter
        self.assertIsNotNone(ch, "No free preview chapter discovered")
        ch_id = ch["id"]

        tag = uuid.uuid4().hex[:8]
        normal_body = f"畫風超正！支持正版 {tag}"
        spoiler_body = f"劇透：最後主角喺維港覺醒 {tag}"

        p1 = client.post(
            f"/api/community/chapters/{ch_id}/comments",
            json_body={"body": normal_body, "is_spoiler": False},
        )
        self.assertIn(p1.status_code, (200, 201), extract_error_text(p1))

        p2 = client.post(
            f"/api/community/chapters/{ch_id}/comments",
            json_body={"body": spoiler_body, "is_spoiler": True},
        )
        self.assertIn(p2.status_code, (200, 201), extract_error_text(p2))

        listed = client.get(f"/api/community/chapters/{ch_id}/comments")
        self.assertEqual(listed.status_code, 200, extract_error_text(listed))
        comments = extract_list(listed.json(), "comments", "items")
        found_normal = [c for c in comments if c.get("body") == normal_body]
        found_spoiler = [c for c in comments if c.get("body") == spoiler_body]
        self.assertEqual(len(found_normal), 1)
        self.assertFalse(bool(found_normal[0].get("is_spoiler")))
        self.assertEqual(len(found_spoiler), 1)
        self.assertTrue(bool(found_spoiler[0].get("is_spoiler")))


# =============================================================================
# Area C: DRM-Lite Protected Reader API
# =============================================================================


class TestTier1AreaCDrmReader(_Tier1Base):
    def test_c01_free_preview_manifest_contract(self) -> None:
        ch = self.catalog.free_preview_chapter
        self.assertIsNotNone(ch)
        client = ApiClient(self.base_url, auth_mode="none")
        resp = client.get(f"/api/reader/chapters/{ch['id']}/manifest")
        self.assertEqual(resp.status_code, 200, extract_error_text(resp))
        data = resp.json()
        self.assertEqual(data.get("tile_grid"), 4)
        self.assertEqual(data.get("chapter", {}).get("reading_direction"), "RTL")
        self.assertTrue(data.get("watermark_text"))
        pages = data.get("pages")
        self.assertIsInstance(pages, list)
        self.assertGreater(len(pages), 0)
        for p in pages:
            for k in ("page_id", "page_number", "width", "height", "scramble_seed", "signed_url"):
                self.assertIn(k, p, f"Missing {k!r} in page entry: {p}")

    def test_c02_signed_page_image_and_cache_headers(self) -> None:
        ch = self.catalog.free_preview_chapter
        self.assertIsNotNone(ch)
        client = ApiClient(self.base_url, auth_mode="none")
        manifest = client.get(f"/api/reader/chapters/{ch['id']}/manifest").json()
        signed_url = manifest["pages"][0]["signed_url"]

        img_resp = client.get(signed_url)
        assert_valid_image(img_resp)
        cc = (img_resp.header("Cache-Control") or "").lower()
        self.assertIn("private", cc, f"Expected private Cache-Control, got {cc!r}")
        self.assertIn("no-store", cc, f"Expected no-store Cache-Control, got {cc!r}")

    def test_c03_watermark_and_spread_metadata(self) -> None:
        client, _, _ = register_fresh_user(self.base_url)
        ch = self.catalog.free_preview_chapter
        self.assertIsNotNone(ch)
        resp = client.get(f"/api/reader/chapters/{ch['id']}/manifest")
        self.assertEqual(resp.status_code, 200, extract_error_text(resp))
        data = resp.json()
        wm = str(data.get("watermark_text", ""))
        self.assertTrue("MangaHK" in wm or "U#" in wm, f"Unexpected watermark_text: {wm!r}")
        for page in data["pages"]:
            self.assertIn("is_spread", page)
            self.assertIsInstance(page["is_spread"], bool)

    def test_c04_coiao_class_ii_accessible_after_adult_verify_and_ack(self) -> None:
        ch = self.catalog.adult_free_preview_chapter
        self.assertIsNotNone(ch, "No CLASS_II_18 free preview chapter discovered")
        client, _, _ = register_fresh_user(self.base_url, verify_adult=True)
        resp = client.get(f"/api/reader/chapters/{ch['id']}/manifest", params={"coiao_ack": "1"})
        self.assertEqual(resp.status_code, 200, extract_error_text(resp))
        manifest = resp.json()
        self.assertGreater(len(manifest.get("pages", [])), 0)
        page_resp = client.get(manifest["pages"][0]["signed_url"])
        assert_valid_image(page_resp)

    def test_c05_paid_chapter_manifest_after_coin_unlock(self) -> None:
        ch = self.catalog.paid_chapter_any
        self.assertIsNotNone(ch, "No paid chapter discovered")
        client, _, _ = register_fresh_user(self.base_url, verify_adult=True)
        self._top_up_coins(client)
        u = client.post(
            "/api/commerce/unlock",
            json_body={"target_type": "CHAPTER", "target_id": ch["id"], "method": "COINS"},
        )
        self.assertEqual(u.status_code, 200, extract_error_text(u))
        m = client.get(f"/api/reader/chapters/{ch['id']}/manifest", params={"coiao_ack": "1"})
        self.assertEqual(m.status_code, 200, extract_error_text(m))
        assert_valid_image(client.get(m.json()["pages"][0]["signed_url"]))

    def test_c06_back_catalog_chapter_manifest_with_monthly_pass(self) -> None:
        ch = self.catalog.paid_back_catalog_chapter
        self.assertIsNotNone(ch, "No paid back-catalog chapter discovered")
        self.assertIsNotNone(self.commerce.monthly_pass_id)
        client, _, _ = register_fresh_user(self.base_url)
        sub = client.post(
            "/api/commerce/checkout",
            json_body={
                "item_type": "MONTHLY_PASS",
                "item_id": self.commerce.monthly_pass_id,
                "payment_method": "card",
                "idempotency_key": f"mp-{uuid.uuid4().hex}",
            },
        )
        self.assertEqual(sub.status_code, 200, extract_error_text(sub))
        self.assertTrue(sub.json().get("fulfilled"))

        m = client.get(f"/api/reader/chapters/{ch['id']}/manifest")
        self.assertEqual(m.status_code, 200, extract_error_text(m))
        assert_valid_image(client.get(m.json()["pages"][0]["signed_url"]))


# =============================================================================
# Area D: Library, Favorites, Progress Sync, Bookmarks & Creator Support
# =============================================================================


class TestTier1AreaDLibraryAndSync(_Tier1Base):
    def test_d01_fresh_user_library_schema(self) -> None:
        client, _, _ = register_fresh_user(self.base_url)
        resp = client.get("/api/library")
        self.assertEqual(resp.status_code, 200, extract_error_text(resp))
        data = resp.json()
        for key in (
            "purchased_volumes",
            "purchased_chapters",
            "favorites",
            "history",
            "bookmarks",
            "creator_support_impact",
        ):
            self.assertIn(key, data, f"Missing {key!r} in /api/library response")

    def test_d02_favorites_add_list_remove(self) -> None:
        client, _, _ = register_fresh_user(self.base_url)
        series_id = extract_field(self.catalog.all_series[0], "id", "series_id")

        add = client.post(f"/api/library/favorites/{series_id}")
        self.assertIn(add.status_code, (200, 201), extract_error_text(add))

        lib1 = client.get("/api/library").json()
        fav_ids = [extract_field(f, "series_id", "id") for f in lib1["favorites"]]
        self.assertIn(series_id, fav_ids)

        rem = client.delete(f"/api/library/favorites/{series_id}")
        self.assertEqual(rem.status_code, 200, extract_error_text(rem))

        lib2 = client.get("/api/library").json()
        fav_ids2 = [extract_field(f, "series_id", "id") for f in lib2["favorites"]]
        self.assertNotIn(series_id, fav_ids2)

    def test_d03_reading_progress_cross_device_sync(self) -> None:
        c1, _, creds = register_fresh_user(self.base_url, device_name="Desktop-Chrome")
        ch = self.catalog.free_preview_chapter
        self.assertIsNotNone(ch)

        put_resp = c1.put(
            f"/api/library/progress/{ch['id']}",
            json_body={"last_page": 4, "total_pages": 8},
        )
        self.assertEqual(put_resp.status_code, 200, extract_error_text(put_resp))
        self.assertTrue(put_resp.json().get("ok"))

        # Second device logs in and reads synced library
        c2 = ApiClient(self.base_url, auth_mode="bearer")
        login = c2.post(
            "/api/auth/login",
            json_body={
                "email": creds["email"],
                "password": creds["password"],
                "device_name": "Mobile-PWA-iOS",
            },
        )
        self.assertEqual(login.status_code, 200, extract_error_text(login))
        c2.set_bearer(str(extract_field(login.json(), "token", "access_token")))

        lib = c2.get("/api/library").json()
        matching = [
            h for h in lib["history"] if extract_field(h, "chapter_id", "id") == ch["id"]
        ]
        self.assertEqual(len(matching), 1, f"Expected synced history entry for chapter {ch['id']}: {lib['history']}")
        self.assertEqual(extract_field(matching[0], "last_page", "page_number"), 4)

    def test_d04_bookmarks_create_list_delete(self) -> None:
        client, _, _ = register_fresh_user(self.base_url)
        ch = self.catalog.free_preview_chapter
        self.assertIsNotNone(ch)

        created = client.post(
            "/api/library/bookmarks",
            json_body={"chapter_id": ch["id"], "page_number": 3, "note": "精彩分鏡"},
        )
        self.assertIn(created.status_code, (200, 201), extract_error_text(created))
        bm_payload = created.json()
        bm_obj = bm_payload.get("bookmark") if isinstance(bm_payload, dict) and isinstance(bm_payload.get("bookmark"), dict) else bm_payload
        bm_id = extract_field(bm_obj, "id", "bookmark_id")
        self.assertIsNotNone(bm_id)

        lib1 = client.get("/api/library").json()
        bm_ids = [extract_field(b, "id", "bookmark_id") for b in lib1["bookmarks"]]
        self.assertIn(bm_id, bm_ids)

        deleted = client.delete(f"/api/library/bookmarks/{bm_id}")
        self.assertEqual(deleted.status_code, 200, extract_error_text(deleted))

        lib2 = client.get("/api/library").json()
        bm_ids2 = [extract_field(b, "id", "bookmark_id") for b in lib2["bookmarks"]]
        self.assertNotIn(bm_id, bm_ids2)

    def test_d05_purchased_bookshelf_sync(self) -> None:
        ch = self.catalog.paid_chapter_any
        self.assertIsNotNone(ch)
        client, _, _ = register_fresh_user(self.base_url)
        self._top_up_coins(client)
        u = client.post(
            "/api/commerce/unlock",
            json_body={"target_type": "CHAPTER", "target_id": ch["id"], "method": "COINS"},
        )
        self.assertEqual(u.status_code, 200, extract_error_text(u))

        lib = client.get("/api/library").json()
        purchased_ids = [extract_field(c, "chapter_id", "id") for c in lib["purchased_chapters"]]
        self.assertIn(ch["id"], purchased_ids)

    def test_d06_creator_support_impact_grows_with_purchases(self) -> None:
        ch = self.catalog.paid_chapter_any
        self.assertIsNotNone(ch)
        client, _, _ = register_fresh_user(self.base_url)
        before = client.get("/api/library").json()["creator_support_impact"]

        self._top_up_coins(client)
        u = client.post(
            "/api/commerce/unlock",
            json_body={"target_type": "CHAPTER", "target_id": ch["id"], "method": "COINS"},
        )
        self.assertEqual(u.status_code, 200, extract_error_text(u))

        after = client.get("/api/library").json()["creator_support_impact"]
        self.assertNotEqual(before, after, f"Expected creator_support_impact to grow after purchase: {before} vs {after}")


# =============================================================================
# Area E: Hybrid Monetization, HKD Coin Wallet & Simulated HK Checkout
# =============================================================================


class TestTier1AreaECommerceAndPayments(_Tier1Base):
    def test_e01_packages_hkd_tiers_and_monthly_pass(self) -> None:
        prices = sorted(int(round(p["price_hkd"])) for p in self.commerce.coin_packs)
        for expected in (28, 68, 128, 288):
            self.assertIn(expected, prices, f"Expected HK${expected} coin pack tier; got {prices}")
        self.assertIsNotNone(self.commerce.monthly_pass, "Missing Monthly Pass in /api/commerce/packages")
        mp_price = float(
            extract_field(self.commerce.monthly_pass, "price_hkd", "hkd", "price", default=0) or 0
        )
        self.assertEqual(int(round(mp_price)), 58, f"Expected HK$58 Monthly Pass, got {self.commerce.monthly_pass}")

    def test_e02_coin_pack_checkout_all_hk_methods(self) -> None:
        client, _, _ = register_fresh_user(self.base_url)
        pack = self.commerce.cheapest_coin_pack
        self.assertIsNotNone(pack)
        expected_balance = 0

        for method in ("fps", "payme", "octopus", "alipayhk", "wechatpayhk", "card"):
            resp = client.post(
                "/api/commerce/checkout",
                json_body={
                    "item_type": "COIN_PACK",
                    "item_id": pack["id"],
                    "payment_method": method,
                    "idempotency_key": f"m-{method}-{uuid.uuid4().hex}",
                },
            )
            self.assertEqual(resp.status_code, 200, f"Checkout failed for {method}: {extract_error_text(resp)}")
            data = resp.json()
            self.assertTrue(data.get("fulfilled"), f"Not fulfilled for {method}: {data}")
            self.assertIn("order", data)
            self.assertIn("payment_instructions", data)
            if method == "fps":
                instr_text = str(data["payment_instructions"]).lower()
                self.assertTrue(
                    "qr" in instr_text or "fps" in instr_text or "轉數快" in instr_text,
                    f"Expected FPS QR instructions, got: {data['payment_instructions']}",
                )
            expected_balance += pack["total_coins"]

        wallet = client.get("/api/commerce/wallet")
        self.assertEqual(wallet.status_code, 200, extract_error_text(wallet))
        self.assertEqual(wallet.json()["balance_coins"], expected_balance)

    def test_e03_chapter_unlock_with_coins(self) -> None:
        ch = self.catalog.paid_chapter_any
        self.assertIsNotNone(ch)
        client, _, _ = register_fresh_user(self.base_url)
        self._top_up_coins(client)
        bal_before = client.get("/api/commerce/wallet").json()["balance_coins"]

        u = client.post(
            "/api/commerce/unlock",
            json_body={"target_type": "CHAPTER", "target_id": ch["id"], "method": "COINS"},
        )
        self.assertEqual(u.status_code, 200, extract_error_text(u))
        bal_after = client.get("/api/commerce/wallet").json()["balance_coins"]
        self.assertLess(bal_after, bal_before, "Expected coin balance to decrease after chapter unlock")

    def test_e04_volume_unlock_grants_all_chapters(self) -> None:
        vol = self.catalog.paid_volume
        self.assertIsNotNone(vol, "No paid volume discovered")
        self.assertGreater(len(self.catalog.paid_volume_chapters), 0)

        client, _, _ = register_fresh_user(self.base_url)
        self._top_up_coins(client, pack=self.commerce.largest_coin_pack)
        u = client.post(
            "/api/commerce/unlock",
            json_body={"target_type": "VOLUME", "target_id": vol["id"], "method": "COINS"},
        )
        self.assertEqual(u.status_code, 200, extract_error_text(u))

        for ch in self.catalog.paid_volume_chapters:
            m = client.get(f"/api/reader/chapters/{ch['id']}/manifest")
            self.assertEqual(
                m.status_code,
                200,
                f"Volume chapter {ch['id']} not unlocked after volume purchase: {extract_error_text(m)}",
            )

    def test_e05_wait_for_free_rental_ticket(self) -> None:
        ch = self.catalog.paid_chapter_any
        self.assertIsNotNone(ch)
        client, _, _ = register_fresh_user(self.base_url, verify_adult=True)
        me = client.get("/api/auth/me").json()
        self.assertTrue(me.get("rental_ticket_available"))

        u = client.post(
            "/api/commerce/unlock",
            json_body={"target_type": "CHAPTER", "target_id": ch["id"], "method": "RENTAL_TICKET"},
        )
        self.assertEqual(u.status_code, 200, extract_error_text(u))

        m = client.get(f"/api/reader/chapters/{ch['id']}/manifest", params={"coiao_ack": "1"})
        self.assertEqual(m.status_code, 200, extract_error_text(m))

    def test_e06_monthly_pass_recurring_methods(self) -> None:
        self.assertIsNotNone(self.commerce.monthly_pass_id)
        for method in ("card", "alipayhk"):
            client, _, _ = register_fresh_user(self.base_url)
            resp = client.post(
                "/api/commerce/checkout",
                json_body={
                    "item_type": "MONTHLY_PASS",
                    "item_id": self.commerce.monthly_pass_id,
                    "payment_method": method,
                    "idempotency_key": f"rec-{method}-{uuid.uuid4().hex}",
                },
            )
            self.assertEqual(resp.status_code, 200, f"{method} Monthly Pass failed: {extract_error_text(resp)}")
            self.assertTrue(resp.json().get("fulfilled"))
            wallet = client.get("/api/commerce/wallet").json()
            self.assertIsNotNone(wallet.get("subscription"))

    def test_e07_monthly_pass_cancel_at_period_end(self) -> None:
        self.assertIsNotNone(self.commerce.monthly_pass_id)
        client, _, _ = register_fresh_user(self.base_url)
        sub = client.post(
            "/api/commerce/checkout",
            json_body={
                "item_type": "MONTHLY_PASS",
                "item_id": self.commerce.monthly_pass_id,
                "payment_method": "card",
                "idempotency_key": f"can-{uuid.uuid4().hex}",
            },
        )
        self.assertEqual(sub.status_code, 200, extract_error_text(sub))

        cancel = client.post("/api/commerce/subscription/cancel")
        self.assertEqual(cancel.status_code, 200, extract_error_text(cancel))
        wallet = client.get("/api/commerce/wallet").json()
        sub_obj = wallet.get("subscription") or {}
        cancel_text = str(sub_obj).lower() + " " + str(cancel.json()).lower()
        self.assertTrue(
            "cancel" in cancel_text,
            f"Expected canceled / cancel_at_period_end indicator, got: {sub_obj}",
        )

    def test_e08_checkout_idempotency_prevents_double_credit(self) -> None:
        client, _, _ = register_fresh_user(self.base_url)
        pack = self.commerce.cheapest_coin_pack
        self.assertIsNotNone(pack)
        idem = f"idem-{uuid.uuid4().hex}"
        body = {
            "item_type": "COIN_PACK",
            "item_id": pack["id"],
            "payment_method": "payme",
            "idempotency_key": idem,
        }
        r1 = client.post("/api/commerce/checkout", json_body=body)
        self.assertEqual(r1.status_code, 200, extract_error_text(r1))
        r2 = client.post("/api/commerce/checkout", json_body=body)
        self.assertEqual(r2.status_code, 200, extract_error_text(r2))

        wallet = client.get("/api/commerce/wallet").json()
        self.assertEqual(
            wallet["balance_coins"],
            pack["total_coins"],
            f"Idempotency replay double-credited wallet: {wallet['balance_coins']} != {pack['total_coins']}",
        )


if __name__ == "__main__":
    unittest.main()
