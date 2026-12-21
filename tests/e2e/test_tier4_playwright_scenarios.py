"""Tier 4 — Real-World HK Playwright Browser Workflows (Desktop 1280x800 & Mobile 390x844).

Uses resilient bilingual (zh-HK / en) semantic locators, zero time.sleep(),
PageDiagnostics, horizontal overflow checks, and HTML5 <canvas> pixel assertions.
"""

from __future__ import annotations

import re
import unittest
import uuid

from playwright.sync_api import sync_playwright

from tests.e2e.browser import (
    PageDiagnostics,
    assert_canvas_rendered,
    assert_no_horizontal_overflow,
    launch_chromium,
    new_desktop_context,
    new_mobile_context,
)
from tests.e2e.fixtures import (
    CatalogDiscovery,
    CommerceDiscovery,
    discover_catalog,
    discover_commerce,
)
from tests.e2e.harness import get_active_base_url
from tests.e2e.http_client import extract_field


class _Tier4PlaywrightBase(unittest.TestCase):
    base_url: str
    catalog: CatalogDiscovery
    commerce: CommerceDiscovery
    _pw = None
    _browser = None

    @classmethod
    def setUpClass(cls) -> None:
        cls.base_url = get_active_base_url()
        cls.catalog = discover_catalog(cls.base_url)
        cls.commerce = discover_commerce(cls.base_url)
        cls._pw = sync_playwright().start()
        cls._browser = launch_chromium(cls._pw)

    @classmethod
    def tearDownClass(cls) -> None:
        if cls._browser is not None:
            cls._browser.close()
            cls._browser = None
        if cls._pw is not None:
            cls._pw.stop()
            cls._pw = None

    def _open_page(self, viewport: str):
        ctx = new_desktop_context(self._browser) if viewport == "desktop" else new_mobile_context(self._browser)
        page = ctx.new_page()
        page.set_default_timeout(15000)
        diag = PageDiagnostics(page)
        self.addCleanup(ctx.close)
        return ctx, page, diag

    def _ui_register_fresh_user(self, page) -> dict[str, str]:
        """Register a new user through the web UI modal/drawer."""
        uid = uuid.uuid4().hex[:10]
        email = f"e2e_pw_{uid}@mangahk.test"
        password = "MangaHK!Pass2026"
        display_name = f"HKUser_{uid[:5]}"

        auth_btn = page.get_by_role(
            "button", name=re.compile(r"登入|註冊|Sign In|Log In|Register|帳戶|Account", re.I)
        ).first
        auth_btn.click()

        # Switch to Register tab if present
        reg_tab = page.get_by_role("button", name=re.compile(r"註冊|建立帳戶|Register|Sign Up", re.I))
        if reg_tab.count() > 0:
            reg_tab.first.click()

        email_input = page.locator(
            'input[type="email"], input[name*="email" i], input[placeholder*="電郵"], input[placeholder*="Email" i]'
        ).first
        email_input.fill(email)

        pw_input = page.locator(
            'input[type="password"], input[name*="password" i]'
        ).first
        pw_input.fill(password)

        name_input = page.locator(
            'input[name*="display" i], input[name*="name" i]:not([type="email"]):not([type="password"]), '
            'input[placeholder*="暱稱"], input[placeholder*="名稱"], input[placeholder*="Name" i]'
        )
        if name_input.count() > 0 and name_input.first.is_visible():
            name_input.first.fill(display_name)

        submit_btn = page.locator('button[type="submit"]').filter(
            has_text=re.compile(r"註冊|建立|提交|Register|Sign Up|Create", re.I)
        )
        if submit_btn.count() > 0:
            submit_btn.first.click()
        else:
            page.locator('form button[type="submit"]').first.click()

        # Wait until auth modal closes or user display/wallet appears
        page.wait_for_function(
            """(name) => {
                const text = document.body.innerText || '';
                return text.includes(name) || !!localStorage.getItem('mangahk_token') ||
                       document.querySelectorAll('[data-auth-state="authenticated"]').length > 0;
            }""",
            arg=display_name,
            timeout=10000,
        )
        return {"email": email, "password": password, "display_name": display_name}

    def _open_series_detail(self, page, series_obj: dict) -> None:
        title_zh = str(extract_field(series_obj, "title_zh_hk", "title_zh", default="") or "")
        title_en = str(extract_field(series_obj, "title_en", default="") or "")
        pattern = re.compile(
            "|".join(re.escape(t) for t in (title_zh, title_en) if t), re.I
        )
        card = page.get_by_text(pattern).first
        card.click()
        page.wait_for_function(
            """() => {
                const text = document.body.innerText || '';
                return /正版授權|Official License|第\\s*1\\s*話|Ch\\.?\\s*1/i.test(text);
            }""",
            timeout=10000,
        )

    # -------------------------------------------------------------------------
    # Workflow Implementations (parameterized by viewport: "desktop" | "mobile")
    # -------------------------------------------------------------------------

    def _run_t4_1_storefront_search_bilingual_and_license(self, viewport: str) -> None:
        _, page, diag = self._open_page(viewport)
        page.goto(self.base_url, wait_until="networkidle")
        assert_no_horizontal_overflow(page)

        sample_detail = self.catalog.safe_series
        self.assertIsNotNone(sample_detail)
        series_obj = sample_detail["series"]
        title_zh = str(extract_field(series_obj, "title_zh_hk", "title_zh", default="") or "")
        title_en = str(extract_field(series_obj, "title_en", default="") or "")
        title_ja = str(extract_field(series_obj, "title_ja", "title_jp", default="") or "")

        # Search by title substring
        search_box = page.locator(
            'input[type="search"], input[placeholder*="搜尋"], input[placeholder*="Search" i], [data-testid="search-input"]'
        ).first
        search_box.fill(title_zh[:4] if title_zh else title_en[:4])
        page.wait_for_function(
            """(needle) => (document.body.innerText || '').includes(needle)""",
            arg=title_zh or title_en,
            timeout=10000,
        )

        # Toggle bilingual zh-HK <-> en
        lang_btn = page.get_by_role(
            "button", name=re.compile(r"^(EN|English|繁|繁體|中文|zh-HK|中\/EN|EN\/中)", re.I)
        ).first
        before_text = page.locator("body").inner_text()
        lang_btn.click()
        page.wait_for_function(
            """(prev) => (document.body.innerText || '') !== prev""",
            arg=before_text,
            timeout=8000,
        )
        toggled_text = page.locator("body").inner_text()
        self.assertNotEqual(before_text, toggled_text)
        # Toggle back
        lang_btn.click()

        # Open series detail and verify Japanese title + Official License card
        self._open_series_detail(page, series_obj)
        detail_text = page.locator("body").inner_text()
        if title_ja:
            self.assertIn(title_ja, detail_text, f"Japanese original title {title_ja!r} missing in series detail")
        self.assertRegex(
            detail_text,
            re.compile(r"正版授權|Official License", re.I),
            "Official License publisher card missing in series detail",
        )
        assert_no_horizontal_overflow(page)
        diag.assert_clean()

    def _run_t4_2_mtr_safe_mode_toggle_and_cover_blur(self, viewport: str) -> None:
        _, page, diag = self._open_page(viewport)
        page.goto(self.base_url, wait_until="networkidle")

        mtr_toggle = page.get_by_role(
            "button", name=re.compile(r"MTR|安全模式|Safe Mode|通勤", re.I)
        )
        if mtr_toggle.count() == 0:
            mtr_toggle = page.locator(
                '[data-testid="mtr-safe-toggle"], input[type="checkbox"][name*="safe" i], label:has-text("MTR")'
            )
        self.assertGreater(mtr_toggle.count(), 0, "MTR Safe Mode toggle not found")

        mtr_toggle.first.click()
        page.wait_for_function(
            """() => {
                const imgs = Array.from(document.querySelectorAll('img')).filter(i => (i.src || '').includes('/covers/'));
                if (!imgs.length) return false;
                return imgs.some(img => {
                    const style = window.getComputedStyle(img);
                    return (img.src || '').includes('safe=1') || (style.filter || '').includes('blur(');
                });
            }""",
            timeout=8000,
        )

        # Toggle back off
        mtr_toggle.first.click()
        page.wait_for_function(
            """() => {
                const imgs = Array.from(document.querySelectorAll('img')).filter(i => (i.src || '').includes('/covers/'));
                if (!imgs.length) return false;
                return imgs.every(img => {
                    const style = window.getComputedStyle(img);
                    return !(img.src || '').includes('safe=1') && !(style.filter || '').includes('blur(');
                });
            }""",
            timeout=8000,
        )
        assert_no_horizontal_overflow(page)
        diag.assert_clean()

    def _run_t4_3_register_fps_checkout_unlock_and_canvas_reader(self, viewport: str) -> None:
        _, page, diag = self._open_page(viewport)
        diag.allow_status(402)
        page.goto(self.base_url, wait_until="networkidle")

        # 1. Register in UI
        self._ui_register_fresh_user(page)

        # 2. Open Coin Top-Up / Wallet UI and complete FPS checkout
        shop_btn = page.get_by_role(
            "button", name=re.compile(r"代幣|充值|錢包|購買代幣|Coins|Wallet|Top[- ]?up|Store", re.I)
        ).first
        shop_btn.click()

        fps_choice = page.get_by_text(re.compile(r"FPS|轉數快", re.I)).first
        fps_choice.click()

        buy_btn = page.get_by_role(
            "button", name=re.compile(r"購買|確認付款|立即充值|HK\$|Buy|Pay|Checkout|Confirm", re.I)
        ).first
        with page.expect_response(
            lambda r: "/api/commerce/checkout" in r.url and r.request.method == "POST",
            timeout=15000,
        ) as checkout_resp:
            buy_btn.click()
        self.assertEqual(
            checkout_resp.value.status,
            200,
            f"Expected 200 from /api/commerce/checkout, got {checkout_resp.value.status}",
        )

        # Wait for actual post-checkout completion copy (do not match payment selector label FPS/轉數快)
        page.wait_for_function(
            """() => {
                const t = document.body.innerText || '';
                return /成功|Success|完成|Completed|已充值|已到帳|已入帳|QR|fulfilled/i.test(t);
            }""",
            timeout=10000,
        )

        # 3. Navigate back home -> series with paid chapter -> unlock -> Canvas Reader
        paid_ch = self.catalog.paid_chapter_any
        self.assertIsNotNone(paid_ch)
        series_detail = self.catalog.series_details.get(str(paid_ch["series_slug"]))
        self.assertIsNotNone(series_detail)

        home_btn = page.get_by_role(
            "button", name=re.compile(r"首頁|探索|漫港|Home|Discover|Catalog", re.I)
        )
        if home_btn.count() > 0:
            home_btn.first.click()
        else:
            page.goto(self.base_url, wait_until="networkidle")

        self._open_series_detail(page, series_detail["series"])

        ch_num = extract_field(paid_ch, "chapter_number", default=3)
        ch_el = page.get_by_text(re.compile(rf"(第\s*{ch_num}\s*話|Ch\.?\s*{ch_num}\b)", re.I)).first
        ch_el.click()

        # paid_ch is guaranteed unowned for a freshly registered user; wait explicitly for unlock button
        unlock_btn = page.get_by_role(
            "button", name=re.compile(r"代幣解鎖|使用代幣|解鎖|Unlock.*Coin|Use Coins", re.I)
        )
        unlock_btn.first.wait_for(state="visible", timeout=10000)
        unlock_btn.first.click()

        # 4. Assert HTML5 <canvas> rendered non-blank pixels (>=3 distinct colors)
        assert_canvas_rendered(page, min_distinct_colors=3, timeout_ms=15000)

        # 5. Assert zero visible raw /api/reader/pages/ <img> leaks
        raw_img_leaks = page.evaluate(
            """() => {
                return Array.from(document.querySelectorAll('img')).filter(img => {
                    const src = img.getAttribute('src') || img.src || '';
                    const r = img.getBoundingClientRect();
                    return src.includes('/api/reader/pages/') && r.width > 0 && r.height > 0;
                }).length;
            }"""
        )
        self.assertEqual(raw_img_leaks, 0, "Raw /api/reader/pages/ image leaked in visible <img> tag")

        # 6. Assert watermark presence and viewport-appropriate reader controls
        body_text = page.locator("body").inner_text()
        self.assertRegex(body_text, re.compile(r"MangaHK|U#|漫港", re.I))
        if viewport == "desktop":
            self.assertRegex(
                body_text,
                re.compile(r"雙頁|單頁|右翻|Spread|RTL|Page", re.I),
                "Desktop reader should expose RTL/Spread controls",
            )
        else:
            self.assertRegex(
                body_text,
                re.compile(r"直向|捲動|翻頁|Scroll|Vertical|RTL", re.I),
                "Mobile reader should expose Vertical Scroll controls",
            )
        assert_no_horizontal_overflow(page)
        diag.assert_clean()

    def _run_t4_4_coiao_class_ii_age_gate_modal_and_reader(self, viewport: str) -> None:
        _, page, diag = self._open_page(viewport)
        diag.allow_status(403)
        page.goto(self.base_url, wait_until="networkidle")

        self._ui_register_fresh_user(page)

        adult_detail = self.catalog.adult_series
        self.assertIsNotNone(adult_detail, "No CLASS_II_18 series discovered")
        self._open_series_detail(page, adult_detail["series"])

        ch = self.catalog.adult_free_preview_chapter
        self.assertIsNotNone(ch)
        ch_num = extract_field(ch, "chapter_number", default=1)
        page.get_by_text(re.compile(rf"(第\s*{ch_num}\s*話|Ch\.?\s*{ch_num}\b)", re.I)).first.click()

        # Verify COIAO Class II statutory warning modal appears
        page.wait_for_function(
            r"""() => /18\+|第二類|Class II|淫褻及不雅物品|COIAO|年滿18歲/i.test(document.body.innerText || '')""",
            timeout=10000,
        )

        # Check any consent checkboxes in the modal
        checkboxes = page.locator('input[type="checkbox"]:visible')
        for idx in range(checkboxes.count()):
            cb = checkboxes.nth(idx)
            if not cb.is_checked():
                cb.check()

        confirm_btn = page.get_by_role(
            "button", name=re.compile(r"確認|同意|已年滿|繼續閱讀|Confirm|Verify|Continue|Accept", re.I)
        ).first
        confirm_btn.click()

        assert_canvas_rendered(page, min_distinct_colors=3, timeout_ms=15000)
        assert_no_horizontal_overflow(page)
        diag.assert_clean()

    def _run_t4_5_installable_pwa_service_worker_and_mobile_nav(self, viewport: str) -> None:
        _, page, diag = self._open_page(viewport)
        page.goto(self.base_url, wait_until="networkidle")

        manifest_href = page.locator('link[rel="manifest"]').first.get_attribute("href")
        self.assertTrue(manifest_href, "Missing <link rel='manifest'> in index.html")

        manifest_url = manifest_href if manifest_href.startswith("http") else f"{self.base_url}/{manifest_href.lstrip('/')}"
        m_resp = page.request.get(manifest_url)
        self.assertEqual(m_resp.status, 200, f"Manifest returned {m_resp.status}")
        manifest = m_resp.json()
        self.assertTrue(manifest.get("name") or manifest.get("short_name"))
        icons = manifest.get("icons") or []
        self.assertGreater(len(icons), 0, "PWA manifest has no icons")

        first_icon = icons[0]["src"]
        icon_url = first_icon if first_icon.startswith("http") else f"{self.base_url}/{first_icon.lstrip('/')}"
        icon_resp = page.request.get(icon_url)
        self.assertEqual(icon_resp.status, 200, f"PWA icon {icon_url} returned {icon_resp.status}")

        sw_resp = page.request.get(f"{self.base_url}/sw.js")
        self.assertEqual(sw_resp.status, 200, f"/sw.js returned {sw_resp.status}")

        sw_ready = page.evaluate(
            """async () => {
                if (!('serviceWorker' in navigator)) return false;
                const reg = await Promise.race([
                    navigator.serviceWorker.ready,
                    new Promise((_, rej) => setTimeout(() => rej(new Error('SW ready timeout')), 8000))
                ]);
                return !!(reg && reg.active);
            }"""
        )
        self.assertTrue(sw_ready, "Service Worker failed to become ready")

        if viewport == "mobile":
            has_bottom_nav = page.evaluate(
                """() => {
                    const navs = Array.from(document.querySelectorAll('nav, [role="navigation"], .bottom-nav, .mobile-nav'));
                    return navs.some(el => {
                        const r = el.getBoundingClientRect();
                        return r.height > 20 && r.bottom >= window.innerHeight - 20 && r.top > window.innerHeight * 0.5;
                    });
                }"""
            )
            self.assertTrue(has_bottom_nav, "Expected visible mobile bottom navigation bar at 390x844")

        assert_no_horizontal_overflow(page)
        diag.assert_clean()

    def _run_t4_6_community_spoiler_comment_and_favorite_library(self, viewport: str) -> None:
        _, page, diag = self._open_page(viewport)
        page.goto(self.base_url, wait_until="networkidle")

        self._ui_register_fresh_user(page)

        series_detail = self.catalog.safe_series
        self.assertIsNotNone(series_detail)
        series_obj = series_detail["series"]
        title_zh = str(extract_field(series_obj, "title_zh_hk", "title_zh", default="") or "")
        self._open_series_detail(page, series_obj)

        # Favorite the series
        fav_btn = page.get_by_role(
            "button", name=re.compile(r"收藏|追蹤|Favorite|Follow", re.I)
        ).first
        fav_btn.click()

        # Submit spoiler comment (if comment form is inside chapter view rather than series detail, open Ch 1)
        spoiler_secret = f"PW劇透測試_{uuid.uuid4().hex[:8]}"
        comment_selector = (
            'textarea, input[name*="comment" i], input[placeholder*="留言"], '
            'input[placeholder*="評論"], input[placeholder*="Comment" i]'
        )
        comment_inputs = page.locator(comment_selector)
        if comment_inputs.count() == 0 or not comment_inputs.first.is_visible():
            free_ch_el = page.get_by_text(re.compile(r"(第\s*1\s*話|Ch\.?\s*1\b)", re.I)).first
            free_ch_el.click()
            comment_inputs.first.wait_for(state="visible", timeout=10000)
        comment_inputs.first.fill(spoiler_secret)

        spoiler_cb = page.locator(
            'input[type="checkbox"][name*="spoiler" i], label:has-text("劇透") input[type="checkbox"], '
            'label:has-text("Spoiler") input[type="checkbox"]'
        )
        if spoiler_cb.count() > 0 and not spoiler_cb.first.is_checked():
            spoiler_cb.first.check()

        post_btn = page.get_by_role(
            "button", name=re.compile(r"發佈|送出|留言|提交|Post|Submit|Send", re.I)
        ).first
        post_btn.click()

        # Verify spoiler reveal button appears, text is masked before reveal, and reveals on click
        reveal_btn = page.get_by_role(
            "button", name=re.compile(r"顯示劇透|劇透|Reveal|Show Spoiler", re.I)
        ).first
        reveal_btn.wait_for(state="visible", timeout=10000)
        self.assertNotIn(
            spoiler_secret,
            page.locator("body").inner_text(),
            "Spoiler comment text must remain hidden before clicking reveal",
        )
        reveal_btn.click()

        page.wait_for_function(
            """(secret) => (document.body.innerText || '').includes(secret)""",
            arg=spoiler_secret,
            timeout=8000,
        )

        # Navigate to Library view and verify favorite is listed
        lib_btn = page.get_by_role(
            "button", name=re.compile(r"書櫃|書架|書庫|Library|Bookshelf", re.I)
        ).first
        lib_btn.click()
        page.wait_for_function(
            """(title) => (document.body.innerText || '').includes(title)""",
            arg=title_zh,
            timeout=10000,
        )

        assert_no_horizontal_overflow(page)
        diag.assert_clean()


class TestTier4DesktopPlaywright(_Tier4PlaywrightBase):
    """Desktop (1280x800) end-user Playwright scenarios."""

    def test_t4_1_desktop_storefront_search_bilingual_and_license(self) -> None:
        self._run_t4_1_storefront_search_bilingual_and_license("desktop")

    def test_t4_2_desktop_mtr_safe_mode_cover_blur(self) -> None:
        self._run_t4_2_mtr_safe_mode_toggle_and_cover_blur("desktop")

    def test_t4_3_desktop_register_fps_checkout_and_canvas_reader(self) -> None:
        self._run_t4_3_register_fps_checkout_unlock_and_canvas_reader("desktop")

    def test_t4_4_desktop_coiao_class_ii_age_gate_and_reader(self) -> None:
        self._run_t4_4_coiao_class_ii_age_gate_modal_and_reader("desktop")

    def test_t4_5_desktop_installable_pwa_and_service_worker(self) -> None:
        self._run_t4_5_installable_pwa_service_worker_and_mobile_nav("desktop")

    def test_t4_6_desktop_spoiler_comment_and_favorite_library(self) -> None:
        self._run_t4_6_community_spoiler_comment_and_favorite_library("desktop")


class TestTier4MobilePlaywright(_Tier4PlaywrightBase):
    """Mobile (390x844, touch, 2x DPR) end-user Playwright scenarios."""

    def test_t4_1_mobile_storefront_search_bilingual_and_license(self) -> None:
        self._run_t4_1_storefront_search_bilingual_and_license("mobile")

    def test_t4_2_mobile_mtr_safe_mode_cover_blur(self) -> None:
        self._run_t4_2_mtr_safe_mode_toggle_and_cover_blur("mobile")

    def test_t4_3_mobile_register_fps_checkout_and_canvas_reader(self) -> None:
        self._run_t4_3_register_fps_checkout_unlock_and_canvas_reader("mobile")

    def test_t4_4_mobile_coiao_class_ii_age_gate_and_reader(self) -> None:
        self._run_t4_4_coiao_class_ii_age_gate_modal_and_reader("mobile")

    def test_t4_5_mobile_installable_pwa_and_bottom_nav(self) -> None:
        self._run_t4_5_installable_pwa_service_worker_and_mobile_nav("mobile")

    def test_t4_6_mobile_spoiler_comment_and_favorite_library(self) -> None:
        self._run_t4_6_community_spoiler_comment_and_favorite_library("mobile")


if __name__ == "__main__":
    unittest.main()
