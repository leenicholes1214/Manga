"""Tier 3 — Cross-Feature End-to-End Combination Workflows (7 full journeys).

Opaque-box tests: interact strictly via public HTTP endpoints defined in PROJECT.md.
Never import backend.* modules.
"""

from __future__ import annotations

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
from tests.e2e.http_client import (
    ApiClient,
    assert_valid_image,
    extract_error_text,
    extract_field,
    extract_list,
)


def _tamper_sig(url: str) -> str:
    parsed = urllib.parse.urlsplit(url)
    pairs = urllib.parse.parse_qsl(parsed.query, keep_blank_values=True)
    new_pairs = []
    for k, v in pairs:
        if k == "sig":
            flipped = ("a" if v[:1] != "a" else "b") + v[1:]
            new_pairs.append((k, flipped))
        else:
            new_pairs.append((k, v))
    return urllib.parse.urlunsplit(
        (parsed.scheme, parsed.netloc, parsed.path, urllib.parse.urlencode(new_pairs), parsed.fragment)
    )


class TestTier3CrossFeatureWorkflows(unittest.TestCase):
    base_url: str
    catalog: CatalogDiscovery
    commerce: CommerceDiscovery

    @classmethod
    def setUpClass(cls) -> None:
        cls.base_url = get_active_base_url()
        cls.catalog = discover_catalog(cls.base_url)
        cls.commerce = discover_commerce(cls.base_url)

    def test_t3_1_full_monetized_reading_journey(self) -> None:
        """Register -> 402 gate -> FPS coin top-up -> coin unlock -> manifest + signed page
        + tampered sig 403 -> progress + bookmark -> library & Creator Support Impact & orders."""
        ch = self.catalog.paid_chapter_any
        self.assertIsNotNone(ch, "No paid chapter discovered")
        pack = self.commerce.largest_coin_pack or self.commerce.cheapest_coin_pack
        self.assertIsNotNone(pack)

        client, _, _ = register_fresh_user(self.base_url, verify_adult=True)

        # 1. Blocked with 402 before purchase
        gate = client.get(f"/api/reader/chapters/{ch['id']}/manifest", params={"coiao_ack": "1"})
        self.assertEqual(gate.status_code, 402, extract_error_text(gate))

        # 2. Top up via FPS (轉數快)
        checkout = client.post(
            "/api/commerce/checkout",
            json_body={
                "item_type": "COIN_PACK",
                "item_id": pack["id"],
                "payment_method": "fps",
                "idempotency_key": f"t31-{uuid.uuid4().hex}",
            },
        )
        self.assertEqual(checkout.status_code, 200, extract_error_text(checkout))
        self.assertTrue(checkout.json().get("fulfilled"))

        # 3. Unlock paid chapter with coins
        unlock = client.post(
            "/api/commerce/unlock",
            json_body={"target_type": "CHAPTER", "target_id": ch["id"], "method": "COINS"},
        )
        self.assertEqual(unlock.status_code, 200, extract_error_text(unlock))

        # 4. Read manifest + valid signed page + tampered sig rejected
        m = client.get(f"/api/reader/chapters/{ch['id']}/manifest", params={"coiao_ack": "1"})
        self.assertEqual(m.status_code, 200, extract_error_text(m))
        pages = m.json()["pages"]
        self.assertGreater(len(pages), 0)
        signed_url = pages[0]["signed_url"]
        assert_valid_image(client.get(signed_url))
        self.assertEqual(client.get(_tamper_sig(signed_url)).status_code, 403)

        # 5. Save reading progress + bookmark
        prog = client.put(
            f"/api/library/progress/{ch['id']}",
            json_body={"last_page": min(3, len(pages)), "total_pages": len(pages)},
        )
        self.assertEqual(prog.status_code, 200, extract_error_text(prog))
        bm = client.post(
            "/api/library/bookmarks",
            json_body={"chapter_id": ch["id"], "page_number": 2, "note": "T3.1 bookmark"},
        )
        self.assertIn(bm.status_code, (200, 201), extract_error_text(bm))

        # 6. Verify Library + Creator Support Impact + Order History
        lib = client.get("/api/library").json()
        self.assertIn(ch["id"], [extract_field(c, "chapter_id", "id") for c in lib["purchased_chapters"]])
        self.assertIn(ch["id"], [extract_field(h, "chapter_id", "id") for h in lib["history"]])
        self.assertGreater(len(lib["bookmarks"]), 0)
        self.assertTrue(lib.get("creator_support_impact"))

        orders = client.get("/api/commerce/orders")
        self.assertEqual(orders.status_code, 200, extract_error_text(orders))
        self.assertGreater(len(extract_list(orders.json(), "orders", "items")), 0)

    def test_t3_2_monthly_pass_vs_new_release_and_hk_recurring_rules(self) -> None:
        """PayMe/Octopus rejected for Monthly Pass -> Card succeeds -> back-catalog unlocked
        -> new-release still 402 -> cancel subscription."""
        back_ch = self.catalog.paid_back_catalog_chapter
        new_ch = self.catalog.paid_new_release_chapter
        self.assertIsNotNone(back_ch, "No paid back-catalog chapter discovered")
        self.assertIsNotNone(new_ch, "No paid new-release chapter discovered")
        self.assertIsNotNone(self.commerce.monthly_pass_id)

        client, _, _ = register_fresh_user(self.base_url)

        for disallowed in ("payme", "octopus"):
            r = client.post(
                "/api/commerce/checkout",
                json_body={
                    "item_type": "MONTHLY_PASS",
                    "item_id": self.commerce.monthly_pass_id,
                    "payment_method": disallowed,
                    "idempotency_key": f"t32-bad-{disallowed}-{uuid.uuid4().hex}",
                },
            )
            self.assertEqual(r.status_code, 400)
            self.assertIn("RECURRING_NOT_SUPPORTED", extract_error_text(r).upper())

        ok_sub = client.post(
            "/api/commerce/checkout",
            json_body={
                "item_type": "MONTHLY_PASS",
                "item_id": self.commerce.monthly_pass_id,
                "payment_method": "card",
                "idempotency_key": f"t32-card-{uuid.uuid4().hex}",
            },
        )
        self.assertEqual(ok_sub.status_code, 200, extract_error_text(ok_sub))
        self.assertTrue(ok_sub.json().get("fulfilled"))

        # Back-catalog chapter unlocked
        m_back = client.get(f"/api/reader/chapters/{back_ch['id']}/manifest")
        self.assertEqual(m_back.status_code, 200, extract_error_text(m_back))
        assert_valid_image(client.get(m_back.json()["pages"][0]["signed_url"]))

        # New-release chapter still 402
        m_new = client.get(f"/api/reader/chapters/{new_ch['id']}/manifest")
        self.assertEqual(m_new.status_code, 402, extract_error_text(m_new))

        # Cancel Monthly Pass
        cancel = client.post("/api/commerce/subscription/cancel")
        self.assertEqual(cancel.status_code, 200, extract_error_text(cancel))

    def test_t3_3_wait_for_free_daily_rental_journey_and_cooldown(self) -> None:
        """Verify rental ticket available -> unlock Ch A -> read manifest + page
        -> immediate Ch B rental rejected & Ch B still 402."""
        paid_chapters: list[dict] = []
        for detail in self.catalog.series_details.values():
            s_obj = detail.get("series") or {}
            if "CLASS_II" in str(extract_field(s_obj, "coiao_class", "age_rating", default="")).upper():
                continue
            for c in extract_list(detail, "chapters"):
                is_free = bool(extract_field(c, "is_free_preview", "is_free", default=False))
                price = int(extract_field(c, "coin_price", "price_coins", default=0) or 0)
                if not is_free and price > 0:
                    paid_chapters.append({"id": extract_field(c, "id", "chapter_id")})
        self.assertGreaterEqual(len(paid_chapters), 2, "Need >=2 paid safe chapters")
        ch_a, ch_b = paid_chapters[0], paid_chapters[1]

        client, _, _ = register_fresh_user(self.base_url)
        self.assertTrue(client.get("/api/auth/me").json().get("rental_ticket_available"))

        u_a = client.post(
            "/api/commerce/unlock",
            json_body={"target_type": "CHAPTER", "target_id": ch_a["id"], "method": "RENTAL_TICKET"},
        )
        self.assertEqual(u_a.status_code, 200, extract_error_text(u_a))

        m_a = client.get(f"/api/reader/chapters/{ch_a['id']}/manifest")
        self.assertEqual(m_a.status_code, 200, extract_error_text(m_a))
        assert_valid_image(client.get(m_a.json()["pages"][0]["signed_url"]))

        u_b = client.post(
            "/api/commerce/unlock",
            json_body={"target_type": "CHAPTER", "target_id": ch_b["id"], "method": "RENTAL_TICKET"},
        )
        self.assertIn(u_b.status_code, (400, 402, 403, 429))

        m_b = client.get(f"/api/reader/chapters/{ch_b['id']}/manifest")
        self.assertEqual(m_b.status_code, 402)

    def test_t3_4_coiao_class_ii_full_statutory_gate_flow(self) -> None:
        """Unauth & unverified 403 -> verify-adult -> coiao_ack=1 manifest + signed page 200."""
        ch = self.catalog.adult_free_preview_chapter
        self.assertIsNotNone(ch, "No CLASS_II_18 free preview chapter discovered")

        anon = ApiClient(self.base_url, auth_mode="none")
        self.assertEqual(anon.get(f"/api/reader/chapters/{ch['id']}/manifest", params={"coiao_ack": "1"}).status_code, 403)

        client, _, _ = register_fresh_user(self.base_url, verify_adult=False)
        r_unverified = client.get(f"/api/reader/chapters/{ch['id']}/manifest", params={"coiao_ack": "1"})
        self.assertEqual(r_unverified.status_code, 403)
        self.assertIn("COIAO", extract_error_text(r_unverified).upper())

        v = client.post(
            "/api/auth/verify-adult",
            json_body={"confirm_age_18": True, "coiao_warning_accepted": True},
        )
        self.assertEqual(v.status_code, 200, extract_error_text(v))

        m = client.get(f"/api/reader/chapters/{ch['id']}/manifest", params={"coiao_ack": "1"})
        self.assertEqual(m.status_code, 200, extract_error_text(m))
        assert_valid_image(client.get(m.json()["pages"][0]["signed_url"]))

    def test_t3_5_multi_device_sync_limit_revoke_and_session_invalidation(self) -> None:
        """3 devices -> 4th 403 -> revoke Device 2 -> 4th succeeds & Device 2 invalidated
        -> Device 1 progress & bookmark synced to Device 4."""
        c1, _, creds = register_fresh_user(self.base_url, device_name="Sync-Dev-1")
        ch = self.catalog.free_preview_chapter
        self.assertIsNotNone(ch)

        c2 = ApiClient(self.base_url, auth_mode="bearer")
        l2 = c2.post(
            "/api/auth/login",
            json_body={"email": creds["email"], "password": creds["password"], "device_name": "Sync-Dev-2"},
        )
        self.assertEqual(l2.status_code, 200, extract_error_text(l2))
        c2.set_bearer(str(extract_field(l2.json(), "token", "access_token")))
        dev2_id = extract_field(l2.json().get("device"), "id", "device_id")

        l3 = ApiClient(self.base_url, auth_mode="none").post(
            "/api/auth/login",
            json_body={"email": creds["email"], "password": creds["password"], "device_name": "Sync-Dev-3"},
        )
        self.assertEqual(l3.status_code, 200, extract_error_text(l3))

        # 4th blocked
        l4_blocked = ApiClient(self.base_url, auth_mode="none").post(
            "/api/auth/login",
            json_body={"email": creds["email"], "password": creds["password"], "device_name": "Sync-Dev-4"},
        )
        self.assertEqual(l4_blocked.status_code, 403)
        self.assertIn("DEVICE_LIMIT_EXCEEDED", extract_error_text(l4_blocked).upper())

        # Device 1 saves progress and bookmark
        self.assertEqual(
            c1.put(f"/api/library/progress/{ch['id']}", json_body={"last_page": 5, "total_pages": 8}).status_code,
            200,
        )
        self.assertIn(
            c1.post(
                "/api/library/bookmarks",
                json_body={"chapter_id": ch["id"], "page_number": 5, "note": "Synced from Dev 1"},
            ).status_code,
            (200, 201),
        )

        # Revoke Device 2
        self.assertEqual(c1.delete(f"/api/auth/devices/{dev2_id}").status_code, 200)
        self.assertEqual(c2.get("/api/auth/me").status_code, 401, "Revoked Device 2 session should be invalidated")

        # Device 4 now logs in and sees synced progress & bookmark
        c4 = ApiClient(self.base_url, auth_mode="bearer")
        l4 = c4.post(
            "/api/auth/login",
            json_body={"email": creds["email"], "password": creds["password"], "device_name": "Sync-Dev-4"},
        )
        self.assertEqual(l4.status_code, 200, extract_error_text(l4))
        c4.set_bearer(str(extract_field(l4.json(), "token", "access_token")))

        lib4 = c4.get("/api/library").json()
        hist = [h for h in lib4["history"] if extract_field(h, "chapter_id", "id") == ch["id"]]
        self.assertEqual(len(hist), 1)
        self.assertEqual(extract_field(hist[0], "last_page", "page_number"), 5)
        self.assertTrue(any(b.get("note") == "Synced from Dev 1" for b in lib4["bookmarks"]))

    def test_t3_6_community_library_mtr_safe_cover_and_spoiler_roundtrip(self) -> None:
        """Favorite + rating + MTR Safe Mode cover (?safe=1 differs from normal) + spoiler comment roundtrip."""
        client, _, _ = register_fresh_user(self.base_url)
        series = self.catalog.all_series[0]
        series_id = extract_field(series, "id", "series_id")
        slug = extract_field(series, "slug", "series_slug")
        ch = self.catalog.free_preview_chapter
        self.assertIsNotNone(ch)

        # Favorite + Rating
        self.assertIn(client.post(f"/api/library/favorites/{series_id}").status_code, (200, 201))
        rate = client.post(f"/api/community/series/{series_id}/ratings", json_body={"score": 5})
        self.assertEqual(rate.status_code, 200, extract_error_text(rate))

        # MTR Safe Mode cover differs from normal cover
        normal_cover = client.get(f"/api/catalog/covers/{slug}")
        safe_cover = client.get(f"/api/catalog/covers/{slug}", params={"safe": "1"})
        assert_valid_image(normal_cover)
        assert_valid_image(safe_cover)
        self.assertNotEqual(
            normal_cover.content,
            safe_cover.content,
            "Expected ?safe=1 MTR Safe cover bytes to differ from normal cover",
        )

        # Spoiler comment roundtrip
        secret_text = f"T3.6 劇透測試 {uuid.uuid4().hex[:8]}"
        post_c = client.post(
            f"/api/community/chapters/{ch['id']}/comments",
            json_body={"body": secret_text, "is_spoiler": True},
        )
        self.assertIn(post_c.status_code, (200, 201), extract_error_text(post_c))
        comments = extract_list(client.get(f"/api/community/chapters/{ch['id']}/comments").json(), "comments", "items")
        matched = [c for c in comments if c.get("body") == secret_text]
        self.assertEqual(len(matched), 1)
        self.assertTrue(bool(matched[0].get("is_spoiler")))

        # Library reflects favorite
        lib = client.get("/api/library").json()
        self.assertIn(series_id, [extract_field(f, "series_id", "id") for f in lib["favorites"]])

    def test_t3_7_per_volume_checkout_octopus_idempotency_and_multi_chapter_unlock(self) -> None:
        """Per-Volume (單行本) checkout with octopus + idempotency replay + multi-chapter unlock."""
        vol = self.catalog.paid_volume
        self.assertIsNotNone(vol, "No paid volume discovered")
        self.assertGreater(len(self.catalog.paid_volume_chapters), 0)

        client, _, _ = register_fresh_user(self.base_url)
        idem = f"vol-oct-{uuid.uuid4().hex}"
        payload = {
            "item_type": "VOLUME",
            "item_id": vol["id"],
            "payment_method": "octopus",
            "idempotency_key": idem,
        }
        r1 = client.post("/api/commerce/checkout", json_body=payload)
        self.assertEqual(r1.status_code, 200, extract_error_text(r1))
        self.assertTrue(r1.json().get("fulfilled"))

        r2 = client.post("/api/commerce/checkout", json_body=payload)
        self.assertEqual(r2.status_code, 200, extract_error_text(r2))
        self.assertEqual(
            extract_field(r1.json().get("order"), "id", "order_id"),
            extract_field(r2.json().get("order"), "id", "order_id"),
            "Idempotency replay should return the same order ID",
        )

        for ch in self.catalog.paid_volume_chapters:
            m = client.get(f"/api/reader/chapters/{ch['id']}/manifest")
            self.assertEqual(m.status_code, 200, extract_error_text(m))
            assert_valid_image(client.get(m.json()["pages"][0]["signed_url"]))

        lib = client.get("/api/library").json()
        vol_ids = [extract_field(v, "volume_id", "id") for v in lib["purchased_volumes"]]
        self.assertIn(vol["id"], vol_ids)


if __name__ == "__main__":
    unittest.main()
