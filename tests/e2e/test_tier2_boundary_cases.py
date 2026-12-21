"""Tier 2 — Boundary, Negative & Error-Handling E2E Tests (Areas A–E).

Opaque-box tests: interact strictly via public HTTP endpoints defined in PROJECT.md.
Never import backend.* modules.
"""

from __future__ import annotations

import time
import unittest
import urllib.parse
import uuid

from tests.e2e.fixtures import (
    CatalogDiscovery,
    CommerceDiscovery,
    discover_catalog,
    discover_commerce,
    register_fresh_user,
)
from tests.e2e.harness import get_active_base_url
from tests.e2e.http_client import ApiClient, extract_error_text, extract_field, extract_list


def _mutate_query_param(url: str, key: str, new_value: str | None) -> str:
    parsed = urllib.parse.urlsplit(url)
    pairs = urllib.parse.parse_qsl(parsed.query, keep_blank_values=True)
    updated: list[tuple[str, str]] = []
    found = False
    for k, v in pairs:
        if k == key:
            found = True
            if new_value is not None:
                updated.append((k, new_value))
        else:
            updated.append((k, v))
    if not found and new_value is not None:
        updated.append((key, new_value))
    return urllib.parse.urlunsplit(
        (parsed.scheme, parsed.netloc, parsed.path, urllib.parse.urlencode(updated), parsed.fragment)
    )


class _Tier2Base(unittest.TestCase):
    base_url: str
    catalog: CatalogDiscovery
    commerce: CommerceDiscovery

    @classmethod
    def setUpClass(cls) -> None:
        cls.base_url = get_active_base_url()
        cls.catalog = discover_catalog(cls.base_url)
        cls.commerce = discover_commerce(cls.base_url)


# =============================================================================
# Area A: Auth, Session, Device Limit & Adult Verification Boundaries
# =============================================================================


class TestTier2AreaAAuthBoundaries(_Tier2Base):
    def test_a01_duplicate_email_rejected(self) -> None:
        _, _, creds = register_fresh_user(self.base_url)
        dup = ApiClient(self.base_url, auth_mode="none").post("/api/auth/register", json_body=creds)
        self.assertIn(dup.status_code, (400, 409), f"Expected 400/409 for duplicate email, got {dup.status_code}")

    def test_a02_invalid_login_credentials_rejected(self) -> None:
        _, _, creds = register_fresh_user(self.base_url)
        anon = ApiClient(self.base_url, auth_mode="none")
        bad_pw = anon.post(
            "/api/auth/login",
            json_body={"email": creds["email"], "password": "WrongPassword!999"},
        )
        self.assertEqual(bad_pw.status_code, 401, extract_error_text(bad_pw))

        no_user = anon.post(
            "/api/auth/login",
            json_body={"email": f"nobody_{uuid.uuid4().hex[:8]}@mangahk.test", "password": "AnyPassword!1"},
        )
        self.assertEqual(no_user.status_code, 401, extract_error_text(no_user))

    def test_a03_malformed_registration_payloads_rejected(self) -> None:
        anon = ApiClient(self.base_url, auth_mode="none")
        bad_payloads = [
            {"password": "MangaHK!Pass2026", "display_name": "NoEmail"},
            {"email": "not-an-email", "password": "MangaHK!Pass2026", "display_name": "BadEmail"},
            {"email": f"short_{uuid.uuid4().hex[:6]}@mangahk.test", "password": "12", "display_name": "ShortPw"},
        ]
        for payload in bad_payloads:
            r = anon.post("/api/auth/register", json_body=payload)
            self.assertIn(r.status_code, (400, 422), f"Payload {payload} unexpectedly returned {r.status_code}")

    def test_a04_unauth_and_tampered_bearer_rejected(self) -> None:
        unauth = ApiClient(self.base_url, auth_mode="none").get("/api/auth/me")
        self.assertEqual(unauth.status_code, 401)

        tampered = ApiClient(self.base_url, auth_mode="bearer")
        tampered.set_bearer("invalid.tampered.token.value")
        r = tampered.get("/api/auth/me")
        self.assertEqual(r.status_code, 401)

    def test_a05_fourth_distinct_device_blocked(self) -> None:
        _, _, creds = register_fresh_user(self.base_url, device_name="Dev-1")
        anon = ApiClient(self.base_url, auth_mode="none")
        for dev in ("Dev-2", "Dev-3"):
            ok = anon.post(
                "/api/auth/login",
                json_body={"email": creds["email"], "password": creds["password"], "device_name": dev},
            )
            self.assertEqual(ok.status_code, 200, extract_error_text(ok))

        blocked = anon.post(
            "/api/auth/login",
            json_body={"email": creds["email"], "password": creds["password"], "device_name": "Dev-4"},
        )
        self.assertEqual(blocked.status_code, 403, f"Expected 403 on 4th device, got {blocked.status_code}")
        self.assertIn("DEVICE_LIMIT_EXCEEDED", extract_error_text(blocked).upper())

    def test_a06_revoke_other_user_or_missing_device_denied(self) -> None:
        c_a, payload_a, _ = register_fresh_user(self.base_url, device_name="UserA-Phone")
        c_b, _, _ = register_fresh_user(self.base_url, device_name="UserB-Phone")

        dev_a_id = extract_field(payload_a.get("device"), "id", "device_id")
        self.assertIsNotNone(dev_a_id)

        cross = c_b.delete(f"/api/auth/devices/{dev_a_id}")
        self.assertIn(cross.status_code, (403, 404), f"Expected 403/404 revoking other user's device, got {cross.status_code}")

        missing = c_a.delete("/api/auth/devices/999999")
        self.assertIn(missing.status_code, (403, 404))

    def test_a07_verify_adult_missing_consent_flags_rejected(self) -> None:
        client, _, _ = register_fresh_user(self.base_url)
        for bad_body in (
            {"confirm_age_18": False, "coiao_warning_accepted": True},
            {"confirm_age_18": True, "coiao_warning_accepted": False},
            {},
        ):
            r = client.post("/api/auth/verify-adult", json_body=bad_body)
            self.assertIn(r.status_code, (400, 422), f"Expected 400/422 for {bad_body}, got {r.status_code}")
        me = client.get("/api/auth/me").json()
        self.assertFalse(bool(me["user"].get("is_adult_verified")))


# =============================================================================
# Area B: Catalog, Search, COIAO Class III Exclusion & Community Validation
# =============================================================================


class TestTier2AreaBCatalogBoundaries(_Tier2Base):
    def test_b01_nonexistent_series_and_cover_404(self) -> None:
        anon = ApiClient(self.base_url, auth_mode="none")
        self.assertEqual(anon.get("/api/catalog/series/nonexistent-manga-xyz-999").status_code, 404)
        self.assertEqual(anon.get("/api/catalog/covers/nonexistent-manga-xyz-999").status_code, 404)

    def test_b02_search_no_results_and_sqli_probe_safe(self) -> None:
        anon = ApiClient(self.base_url, auth_mode="none")
        empty = anon.get("/api/catalog/series", params={"q": "zzzxxyy_no_such_manga_98765"})
        self.assertEqual(empty.status_code, 200)
        self.assertEqual(len(extract_list(empty.json(), "items", "series")), 0)

        sqli = anon.get("/api/catalog/series", params={"q": "' OR '1'='1' --"})
        self.assertEqual(sqli.status_code, 200)
        self.assertEqual(len(extract_list(sqli.json(), "items", "series")), 0)

    def test_b03_coiao_class_iii_strictly_excluded(self) -> None:
        for s in self.catalog.all_series:
            cls_val = str(extract_field(s, "coiao_class", "age_rating", default="")).upper()
            self.assertNotIn("CLASS_III", cls_val, f"COIAO Class III must never appear in catalog: {s}")

        anon = ApiClient(self.base_url, auth_mode="none")
        r = anon.get("/api/catalog/series", params={"coiao_class": "CLASS_III"})
        if r.status_code == 200:
            self.assertEqual(len(extract_list(r.json(), "items", "series")), 0)
        else:
            self.assertIn(r.status_code, (400, 422))

    def test_b04_rating_out_of_bounds_and_unauth_rejected(self) -> None:
        series_id = extract_field(self.catalog.all_series[0], "id", "series_id")
        unauth = ApiClient(self.base_url, auth_mode="none").post(
            f"/api/community/series/{series_id}/ratings", json_body={"score": 5}
        )
        self.assertEqual(unauth.status_code, 401)

        client, _, _ = register_fresh_user(self.base_url)
        for bad_score in (0, 6, -1):
            r = client.post(f"/api/community/series/{series_id}/ratings", json_body={"score": bad_score})
            self.assertIn(r.status_code, (400, 422), f"Score {bad_score} unexpectedly returned {r.status_code}")

    def test_b05_comment_empty_whitespace_oversized_and_unauth_rejected(self) -> None:
        ch = self.catalog.free_preview_chapter
        self.assertIsNotNone(ch)
        unauth = ApiClient(self.base_url, auth_mode="none").post(
            f"/api/community/chapters/{ch['id']}/comments",
            json_body={"body": "Unauth comment", "is_spoiler": False},
        )
        self.assertEqual(unauth.status_code, 401)

        client, _, _ = register_fresh_user(self.base_url)
        for bad_body in ("", "     ", "A" * 5005):
            r = client.post(
                f"/api/community/chapters/{ch['id']}/comments",
                json_body={"body": bad_body, "is_spoiler": False},
            )
            self.assertIn(r.status_code, (400, 422), f"Comment len={len(bad_body)} returned {r.status_code}")

    def test_b06_nonexistent_rating_and_comment_targets_404(self) -> None:
        client, _, _ = register_fresh_user(self.base_url)
        r_rate = client.post("/api/community/series/999999/ratings", json_body={"score": 4})
        self.assertEqual(r_rate.status_code, 404)
        r_comm = client.post(
            "/api/community/chapters/999999/comments",
            json_body={"body": "Hello", "is_spoiler": False},
        )
        self.assertEqual(r_comm.status_code, 404)


# =============================================================================
# Area C: DRM-Lite Reader Security, COIAO Gate & Signed URL Tampering
# =============================================================================


class TestTier2AreaCDrmSecurityBoundaries(_Tier2Base):
    def test_c01_unentitled_paid_chapter_returns_402(self) -> None:
        ch = self.catalog.paid_chapter_any
        self.assertIsNotNone(ch)
        client, _, _ = register_fresh_user(self.base_url, verify_adult=True)
        resp = client.get(f"/api/reader/chapters/{ch['id']}/manifest", params={"coiao_ack": "1"})
        self.assertEqual(resp.status_code, 402, f"Expected 402 ENTITLEMENT_REQUIRED, got {resp.status_code}")
        self.assertIn("ENTITLEMENT", extract_error_text(resp).upper())

    def test_c02_coiao_class_ii_blocked_unauth_and_unverified(self) -> None:
        ch = self.catalog.adult_free_preview_chapter
        self.assertIsNotNone(ch)

        unauth = ApiClient(self.base_url, auth_mode="none").get(
            f"/api/reader/chapters/{ch['id']}/manifest", params={"coiao_ack": "1"}
        )
        self.assertEqual(unauth.status_code, 403, extract_error_text(unauth))
        self.assertIn("COIAO", extract_error_text(unauth).upper())

        unverified, _, _ = register_fresh_user(self.base_url, verify_adult=False)
        r = unverified.get(f"/api/reader/chapters/{ch['id']}/manifest", params={"coiao_ack": "1"})
        self.assertEqual(r.status_code, 403, extract_error_text(r))
        self.assertIn("COIAO", extract_error_text(r).upper())

    def test_c03_signed_url_missing_or_tampered_sig_rejected(self) -> None:
        ch = self.catalog.free_preview_chapter
        self.assertIsNotNone(ch)
        anon = ApiClient(self.base_url, auth_mode="none")
        signed_url = anon.get(f"/api/reader/chapters/{ch['id']}/manifest").json()["pages"][0]["signed_url"]

        no_sig = _mutate_query_param(signed_url, "sig", None)
        self.assertIn(
            anon.get(no_sig).status_code,
            (403, 422),
            "Expected 403 or 422 when sig query parameter is omitted",
        )

        parsed_q = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(signed_url).query))
        orig_sig = parsed_q.get("sig", "abcdef")
        flipped = ("0" if orig_sig[0] != "0" else "1") + orig_sig[1:]
        bad_sig = _mutate_query_param(signed_url, "sig", flipped)
        self.assertEqual(anon.get(bad_sig).status_code, 403)

    def test_c04_signed_url_expired_exp_rejected_and_ttl_bounded(self) -> None:
        ch = self.catalog.free_preview_chapter
        self.assertIsNotNone(ch)
        anon = ApiClient(self.base_url, auth_mode="none")
        now = int(time.time())
        signed_url = anon.get(f"/api/reader/chapters/{ch['id']}/manifest").json()["pages"][0]["signed_url"]
        parsed_q = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(signed_url).query))
        self.assertIn("exp", parsed_q)
        exp_val = int(parsed_q["exp"])
        self.assertLessEqual(exp_val - now, 150, f"Signed URL TTL too long: {exp_val - now}s")

        expired_url = _mutate_query_param(signed_url, "exp", str(now - 60))
        self.assertEqual(anon.get(expired_url).status_code, 403)

    def test_c05_signed_url_tampered_uid_rejected(self) -> None:
        client, _, _ = register_fresh_user(self.base_url)
        ch = self.catalog.free_preview_chapter
        self.assertIsNotNone(ch)
        signed_url = client.get(f"/api/reader/chapters/{ch['id']}/manifest").json()["pages"][0]["signed_url"]

        tampered = _mutate_query_param(signed_url, "uid", "999999")
        self.assertEqual(client.get(tampered).status_code, 403)

    def test_c06_private_media_paths_and_traversal_not_public(self) -> None:
        anon = ApiClient(self.base_url, auth_mode="none")
        for path in (
            "/private_media/",
            "/data/private_media/",
            "/static/private_media/",
            "/api/reader/pages/../mangahk.db",
            "/data/mangahk.db",
        ):
            r = anon.get(path)
            self.assertNotEqual(r.status_code, 200, f"Private path {path} must not return 200")

    def test_c07_nonexistent_chapter_manifest_404(self) -> None:
        anon = ApiClient(self.base_url, auth_mode="none")
        self.assertEqual(anon.get("/api/reader/chapters/999999/manifest").status_code, 404)


# =============================================================================
# Area D: Library Auth, Bounds & Cross-User Isolation
# =============================================================================


class TestTier2AreaDLibraryBoundaries(_Tier2Base):
    def test_d01_unauthenticated_library_endpoints_denied(self) -> None:
        anon = ApiClient(self.base_url, auth_mode="none")
        series_id = extract_field(self.catalog.all_series[0], "id", "series_id")
        ch_id = self.catalog.free_preview_chapter["id"]
        self.assertEqual(anon.get("/api/library").status_code, 401)
        self.assertEqual(anon.post(f"/api/library/favorites/{series_id}").status_code, 401)
        self.assertEqual(
            anon.put(f"/api/library/progress/{ch_id}", json_body={"last_page": 2, "total_pages": 6}).status_code,
            401,
        )
        self.assertEqual(
            anon.post("/api/library/bookmarks", json_body={"chapter_id": ch_id, "page_number": 2}).status_code,
            401,
        )

    def test_d02_duplicate_favorite_idempotent_and_nonexistent_404(self) -> None:
        client, _, _ = register_fresh_user(self.base_url)
        series_id = extract_field(self.catalog.all_series[0], "id", "series_id")
        r1 = client.post(f"/api/library/favorites/{series_id}")
        r2 = client.post(f"/api/library/favorites/{series_id}")
        self.assertIn(r1.status_code, (200, 201))
        self.assertIn(r2.status_code, (200, 201))

        favs = client.get("/api/library").json()["favorites"]
        matching = [f for f in favs if extract_field(f, "series_id", "id") == series_id]
        self.assertEqual(len(matching), 1)

        missing = client.post("/api/library/favorites/999999")
        self.assertEqual(missing.status_code, 404)

    def test_d03_progress_invalid_bounds_and_missing_chapter_404(self) -> None:
        client, _, _ = register_fresh_user(self.base_url)
        ch_id = self.catalog.free_preview_chapter["id"]
        for bad_body in (
            {"last_page": -1, "total_pages": 8},
            {"last_page": 1, "total_pages": 0},
        ):
            r = client.put(f"/api/library/progress/{ch_id}", json_body=bad_body)
            self.assertIn(r.status_code, (400, 422), f"Expected 400/422 for {bad_body}, got {r.status_code}")

        missing = client.put("/api/library/progress/999999", json_body={"last_page": 1, "total_pages": 8})
        self.assertEqual(missing.status_code, 404)

    def test_d04_cross_user_bookmark_delete_denied(self) -> None:
        c_a, _, _ = register_fresh_user(self.base_url)
        c_b, _, _ = register_fresh_user(self.base_url)
        ch_id = self.catalog.free_preview_chapter["id"]

        created = c_a.post(
            "/api/library/bookmarks",
            json_body={"chapter_id": ch_id, "page_number": 2, "note": "Private A"},
        )
        bm_payload = created.json()
        bm_obj = bm_payload.get("bookmark") if isinstance(bm_payload, dict) and isinstance(bm_payload.get("bookmark"), dict) else bm_payload
        bm_id = extract_field(bm_obj, "id", "bookmark_id")

        del_b = c_b.delete(f"/api/library/bookmarks/{bm_id}")
        self.assertIn(del_b.status_code, (403, 404))

        lib_a = c_a.get("/api/library").json()
        self.assertIn(bm_id, [extract_field(b, "id", "bookmark_id") for b in lib_a["bookmarks"]])

    def test_d05_cross_user_library_isolation(self) -> None:
        c_a, _, _ = register_fresh_user(self.base_url)
        c_b, _, _ = register_fresh_user(self.base_url)
        series_id = extract_field(self.catalog.all_series[0], "id", "series_id")
        ch_id = self.catalog.free_preview_chapter["id"]

        c_a.post(f"/api/library/favorites/{series_id}")
        c_a.put(f"/api/library/progress/{ch_id}", json_body={"last_page": 3, "total_pages": 6})
        c_a.post("/api/library/bookmarks", json_body={"chapter_id": ch_id, "page_number": 3, "note": "A-only"})

        lib_b_resp = c_b.get("/api/library")
        self.assertEqual(lib_b_resp.status_code, 200, extract_error_text(lib_b_resp))
        lib_b = lib_b_resp.json()
        self.assertIsInstance(lib_b, dict)
        self.assertEqual(len(lib_b["favorites"]), 0)
        self.assertEqual(len(lib_b["history"]), 0)
        self.assertEqual(len(lib_b["bookmarks"]), 0)

    def test_d06_delete_nonexistent_bookmark_404(self) -> None:
        client, _, _ = register_fresh_user(self.base_url)
        self.assertEqual(client.delete("/api/library/bookmarks/999999").status_code, 404)


# =============================================================================
# Area E: Commerce, HK Payment Restrictions & Monetization Boundaries
# =============================================================================


class TestTier2AreaECommerceBoundaries(_Tier2Base):
    def test_e01_one_time_methods_rejected_for_monthly_pass(self) -> None:
        self.assertIsNotNone(self.commerce.monthly_pass_id)
        client, _, _ = register_fresh_user(self.base_url)
        for method in ("payme", "octopus", "fps", "wechatpayhk"):
            r = client.post(
                "/api/commerce/checkout",
                json_body={
                    "item_type": "MONTHLY_PASS",
                    "item_id": self.commerce.monthly_pass_id,
                    "payment_method": method,
                    "idempotency_key": f"bad-mp-{method}-{uuid.uuid4().hex}",
                },
            )
            self.assertEqual(r.status_code, 400, f"Expected 400 for Monthly Pass via {method}, got {r.status_code}")
            self.assertIn("RECURRING_NOT_SUPPORTED", extract_error_text(r).upper())

    def test_e02_simulated_failed_payment_grants_nothing(self) -> None:
        client, _, _ = register_fresh_user(self.base_url)
        pack = self.commerce.cheapest_coin_pack
        self.assertIsNotNone(pack)
        r = client.post(
            "/api/commerce/checkout",
            json_body={
                "item_type": "COIN_PACK",
                "item_id": pack["id"],
                "payment_method": "card",
                "simulate_outcome": "FAILED",
                "idempotency_key": f"fail-{uuid.uuid4().hex}",
            },
        )
        if r.status_code == 200:
            self.assertFalse(bool(r.json().get("fulfilled")))
        else:
            self.assertIn(r.status_code, (400, 402))
        wallet = client.get("/api/commerce/wallet").json()
        self.assertEqual(wallet["balance_coins"], 0)

    def test_e03_unlock_with_insufficient_coins_rejected(self) -> None:
        ch = self.catalog.paid_chapter_any
        self.assertIsNotNone(ch)
        client, _, _ = register_fresh_user(self.base_url)
        r = client.post(
            "/api/commerce/unlock",
            json_body={"target_type": "CHAPTER", "target_id": ch["id"], "method": "COINS"},
        )
        self.assertIn(r.status_code, (400, 402), f"Expected 400/402 for insufficient coins, got {r.status_code}")

    def test_e04_second_wait_for_free_rental_same_day_rejected(self) -> None:
        paid_chapters = []
        for detail in self.catalog.series_details.values():
            for c in extract_list(detail, "chapters"):
                is_free = bool(extract_field(c, "is_free_preview", "is_free", default=False))
                price = int(extract_field(c, "coin_price", "price_coins", default=0) or 0)
                if not is_free and price > 0:
                    paid_chapters.append(extract_field(c, "id", "chapter_id"))
        self.assertGreaterEqual(len(paid_chapters), 2, "Need at least 2 paid chapters for rental cooldown test")

        client, _, _ = register_fresh_user(self.base_url, verify_adult=True)
        r1 = client.post(
            "/api/commerce/unlock",
            json_body={"target_type": "CHAPTER", "target_id": paid_chapters[0], "method": "RENTAL_TICKET"},
        )
        self.assertEqual(r1.status_code, 200, extract_error_text(r1))

        r2 = client.post(
            "/api/commerce/unlock",
            json_body={"target_type": "CHAPTER", "target_id": paid_chapters[1], "method": "RENTAL_TICKET"},
        )
        self.assertIn(r2.status_code, (400, 402, 403, 429), f"Expected cooldown rejection, got {r2.status_code}")

    def test_e05_monthly_pass_excludes_paid_new_release_chapter(self) -> None:
        ch = self.catalog.paid_new_release_chapter
        self.assertIsNotNone(ch, "No paid new-release (non-back-catalog) chapter discovered")
        client, _, _ = register_fresh_user(self.base_url)
        sub = client.post(
            "/api/commerce/checkout",
            json_body={
                "item_type": "MONTHLY_PASS",
                "item_id": self.commerce.monthly_pass_id,
                "payment_method": "card",
                "idempotency_key": f"nr-{uuid.uuid4().hex}",
            },
        )
        self.assertEqual(sub.status_code, 200, extract_error_text(sub))

        m = client.get(f"/api/reader/chapters/{ch['id']}/manifest")
        self.assertEqual(m.status_code, 402, f"Expected Monthly Pass to exclude new release ch {ch['id']}, got {m.status_code}")

    def test_e06_duplicate_unlock_does_not_double_charge(self) -> None:
        ch = self.catalog.paid_chapter_any
        self.assertIsNotNone(ch)
        client, _, _ = register_fresh_user(self.base_url)
        pack = self.commerce.largest_coin_pack or self.commerce.cheapest_coin_pack
        client.post(
            "/api/commerce/checkout",
            json_body={
                "item_type": "COIN_PACK",
                "item_id": pack["id"],
                "payment_method": "fps",
                "idempotency_key": f"dup-{uuid.uuid4().hex}",
            },
        )
        u1 = client.post(
            "/api/commerce/unlock",
            json_body={"target_type": "CHAPTER", "target_id": ch["id"], "method": "COINS"},
        )
        self.assertEqual(u1.status_code, 200, extract_error_text(u1))
        bal_after_1 = client.get("/api/commerce/wallet").json()["balance_coins"]

        u2 = client.post(
            "/api/commerce/unlock",
            json_body={"target_type": "CHAPTER", "target_id": ch["id"], "method": "COINS"},
        )
        self.assertIn(u2.status_code, (200, 400, 409))
        bal_after_2 = client.get("/api/commerce/wallet").json()["balance_coins"]
        self.assertEqual(bal_after_2, bal_after_1, "Duplicate unlock double-charged wallet")

    def test_e07_invalid_payment_method_item_type_item_id_rejected(self) -> None:
        client, _, _ = register_fresh_user(self.base_url)
        pack = self.commerce.cheapest_coin_pack
        for bad_body in (
            {"item_type": "COIN_PACK", "item_id": pack["id"], "payment_method": "bitcoin_fake"},
            {"item_type": "UNKNOWN_ITEM", "item_id": pack["id"], "payment_method": "card"},
            {"item_type": "COIN_PACK", "item_id": "nonexistent_pack_999", "payment_method": "card"},
        ):
            r = client.post("/api/commerce/checkout", json_body=bad_body)
            self.assertIn(r.status_code, (400, 404, 422), f"Bad checkout {bad_body} returned {r.status_code}")

    def test_e08_cancel_without_subscription_and_unauth_commerce_rejected(self) -> None:
        client, _, _ = register_fresh_user(self.base_url)
        c_resp = client.post("/api/commerce/subscription/cancel")
        self.assertIn(c_resp.status_code, (400, 404))

        anon = ApiClient(self.base_url, auth_mode="none")
        self.assertEqual(anon.get("/api/commerce/wallet").status_code, 401)
        self.assertEqual(anon.get("/api/commerce/orders").status_code, 401)
        self.assertEqual(
            anon.post(
                "/api/commerce/checkout",
                json_body={"item_type": "COIN_PACK", "item_id": "pack_28", "payment_method": "fps"},
            ).status_code,
            401,
        )
        self.assertEqual(
            anon.post(
                "/api/commerce/unlock",
                json_body={"target_type": "CHAPTER", "target_id": 1, "method": "COINS"},
            ).status_code,
            401,
        )


if __name__ == "__main__":
    unittest.main()
