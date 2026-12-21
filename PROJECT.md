# Project: 漫港 MangaHK — Hong Kong Authorized Japanese Manga Platform

## Vision & Alignment (From `/grill-me` + `ORIGINAL_REQUEST.md`)
**漫港 MangaHK** is a unified responsive website + installable offline mobile PWA (with Capacitor-ready mobile Reader-App wrapper) built for Hong Kong readers to discover, purchase, and read authorized Japanese manga legally—providing a faster, cleaner, Hong Kong-localized alternative to piracy sites.

### Confirmed Decisions
- **Brand**: 漫港 MangaHK
- **Content**: 100% copyright-safe procedurally generated original HK-localized sample manga (authentic `zh-HK` metadata, RTL multi-panel layouts, screentones, SFX, double-page spreads, Official License 正版授權 cards) with a pluggable publisher-feed schema.
- **Monetization**: Hybrid — Free preview chapters (Ch 1–2) + daily Wait-for-Free (每日免費租借券) + HKD Coin Wallet / Per-Chapter & Per-Volume purchase + optional Monthly All-You-Can-Read Pass (月費暢讀通行證 for back-catalog).
- **Payments**: Realistic simulated HK Checkout (FPS 轉數快 QR, PayMe, Octopus, AlipayHK, WeChat Pay HK, Credit Card) with pluggable `PaymentProvider` interface + `StripeHKAdapter` stub. Enforces HK wallet reality: PayMe & Octopus are one-time only (coins/volumes), while Card / AlipayHK / FPS eDDA support recurring Monthly Pass.
- **Delivery**: Unified Responsive Web App + Installable Offline Mobile PWA (`manifest.webmanifest` + `sw.js`) + Mobile Reader-App wrapper (`mobile/`). Web checkout avoids Apple/Google 15–30% IAP fees and syncs entitlements to mobile.
- **Anti-Piracy & HK COIAO (Cap. 390)**: Private media storage (never in public static dir) + entitlement-gated short-lived HMAC-SHA256 signed URLs + deterministic 4×4 tile scrambling unscrambled on HTML5 `<canvas>` + subtle forensic user watermark + max 3 active devices per account + COIAO Class I / 15+ / Class II (18+ statutory warning interstitial & adult verification) + MTR Safe Mode cover blur.
- **Localization & UX**: `zh-HK` (Hong Kong Traditional Chinese) primary + `en` toggle + `ja` original titles; RTL page-flip, Desktop 2-page spread, Mobile vertical scroll; ratings, spoiler-tagged chapter comments, and Creator Support Impact badges.

---

## Architecture
- **Zero-External-Download Cloud-Ready Stack** (selected based on verified environment: Python 3.12.16 with pre-installed `fastapi`, `pydantic`, `pillow`, `cryptography`, `aiofiles`, `playwright`, `sqlite3`, plus offline-registry sandbox constraint):
  - **Backend**: Python 3.12 + FastAPI + SQLite (`data/mangahk.db`) + Pillow (procedural manga generation, 4×4 tile scrambling, forensic watermarking) + `uvicorn` (or built-in ASGI/WSGI server verified in M1).
  - **Frontend**: Responsive Mobile-First Web App & Installable PWA (`frontend/`: semantic HTML5, modern CSS with dark/light/MTR-Safe themes, vanilla ES Modules, HTML5 `<canvas>` unscrambling manga reader, Service Worker `sw.js` + `manifest.webmanifest`) served by FastAPI at `/`.
  - **Mobile Wrapper**: `mobile/` Capacitor-ready configuration + Reader-App sync documentation.
  - **Entry Point & Run Command**:
    - Generate sample manga & seed DB: `python3 backend/scripts/generate_sample_manga.py`
    - Start server: `python3 -m backend.app.server` (listens on `HOST=127.0.0.1`, `PORT=8000`, configurable via `MANGAHK_PORT` & `MANGAHK_DB_PATH` & `MANGAHK_MEDIA_DIR` env vars for isolated testing).
    - Health check: `GET http://127.0.0.1:8000/api/health` → `200 {"status": "ok", "brand": "漫港 MangaHK", ...}`.

---

## Feature Inventory
Every feature from Step 0 Survey + `/grill-me` is assigned a Milestone (none unassigned).

| # | Feature | Description | Milestone | Source |
|---|---------|-------------|-----------|--------|
| F1 | **SQLite Schema, Seed Data & Publisher Feed Model** | Relational schema for users, devices, publishers (territory `HK,MO`, license IDs), series, volumes, chapters, pages, entitlements, wallets, transactions, subscriptions, rental tickets, orders, progress, bookmarks, ratings, comments. | M1 | survey_2, survey_3 |
| F2 | **Copyright-Safe Procedural HK Manga Generator** | Deterministic Pillow script generating 4 original HK manga series (covers, 6–8 RTL multi-panel pages per chapter, screentones, HK SFX, `zh-HK` speech bubbles, true double-page spreads) into private media storage. | M1 | survey_3, grill-me Q1 |
| F3 | **User Auth, Sessions & Device Limit (Max 3)** | Register, login, logout, HttpOnly session cookie + bearer token support, PBKDF2/scrypt password hashing, active device registry (max 3 devices, list & revoke). | M1 | survey_3, grill-me Q5 |
| F4 | **HK COIAO (Cap. 390) Age Rating & Adult Verification** | Class I (All Ages), 15+ (Teen), Class II (18+ Indecent) classification; adult verification & Class II statutory warning acknowledgement gate; Class III strictly excluded. | M1, M2, M4 | survey_2, grill-me Q5 |
| F5 | **Catalog, Discovery & Simulpub Schedule** | Home feed (Trending in HK, New Releases, Simulpub Schedule, Editor Picks), genre/demographic/status/COIAO filters, fuzzy search across `zh-HK`/`en`/`ja`/author/publisher, Official License (`正版授權`) publisher card. | M2, M4 | survey_2, grill-me Q1, Q6 |
| F6 | **DRM-Lite Protected Reader API** | Private storage (no public page URLs), entitlement verification (free preview / purchase / Monthly Pass / Wait-for-Free ticket), HMAC-SHA256 short-lived signed URLs, deterministic 4×4 tile scrambling, forensic user watermark. | M2 | survey_3, grill-me Q5 |
| F7 | **User Library, Bookmarks & Cross-Device Sync** | Purchased Bookshelf, Favorites/Following, Reading History, exact-page resume (`reading_progress`), bookmarks, Creator Support Impact summary. | M2, M4 | survey_2, grill-me Q6 |
| F8 | **Community: Ratings & Spoiler-Tagged Comments** | 1–5 star series ratings + spoiler-tagged chapter comments (hidden until revealed, user-attributed). | M2, M4 | survey_2, grill-me Q6 |
| F9 | **Hybrid Monetization Engine** | Free preview chapters (Ch 1–2), daily Wait-for-Free (每日免費租借券, 24h rental), HKD Coin Wallet + ledger, Per-Chapter unlock, Per-Volume (單行本) purchase, Monthly All-You-Can-Read Pass (月費暢讀通行證 for back-catalog). | M3, M4 | survey_2, grill-me Q2 |
| F10 | **Simulated HK Checkout & Pluggable Payment Adapter** | `PaymentProvider` interface + `SimulatedHKPaymentProvider` (FPS 轉數快 QR, PayMe, Octopus, AlipayHK, WeChat Pay HK, Credit Card; enforces one-time vs recurring rules; idempotent webhook fulfillment; order history) + `StripeHKAdapter` stub. | M3, M4 | survey_2, survey_3, grill-me Q2, Q4 |
| F11 | **Bilingual Localization (`zh-HK` + `en` + `ja` titles)** | `zh-HK` default UI with instant `en` toggle and original Japanese (`ja`) title display across storefront, reader, checkout, and library. | M4 | survey_2, grill-me Q6 |
| F12 | **HTML5 Canvas Manga Reader (RTL / Spread / Scroll)** | Unscrambles 4×4 tiled pages onto `<canvas>`, displays forensic watermark, supports Japanese RTL page-flip, Desktop 2-page spread, Mobile vertical scroll, zoom, dark/light backdrop, preloading, progress bar, right-click/drag deterrent. | M4 | survey_2, survey_3, grill-me Q5, Q6 |
| F13 | **MTR Safe Mode & Mobile PWA / Offline Reading** | "MTR Safe Mode" cover-blur toggle for commuting, installable PWA (`manifest.webmanifest`), Service Worker (`sw.js`) for offline chapter caching & management, mobile-first bottom nav, and Capacitor-ready `mobile/` wrapper config. | M4 | survey_2, survey_3, grill-me Q3, Q5 |
| F14 | **End-to-End Verification & Adversarial Hardening** | Full Tiers 1–4 opaque-box E2E test suite (API + Desktop & Mobile Playwright) passing 100%, followed by Tier 5 white-box adversarial coverage hardening. | M5 | Project Pattern |

---

## Milestones

| # | Name | Scope | Dependencies | Status | Sub-Orch Conv ID |
|---|------|-------|-------------|--------|------------------|
| M1 | Backend Core, DB, Auth & Sample Manga Generator | F1, F2, F3, F4 (backend core) | none | DONE (12/12 tests, 20 tables, 120 PNG pages) | f14ee9d263b5009620d87e04df77affe |
| M2 | Catalog, DRM-Lite Reader API, Library & Community API | F4 (gating), F5, F6, F7, F8 (backend) | M1 | DONE (verified by E2E Tiers 1–3) | direct |
| M3 | Hybrid Monetization, HKD Coin Wallet & Simulated HK Checkout | F9, F10 (backend) | M1 | DONE (verified by E2E Tiers 1–3) | direct |
| M4 | Unified Responsive Web App, Canvas Reader & Offline Mobile PWA | F4, F5, F7, F8, F9, F10, F11, F12, F13 (frontend + mobile wrapper) | M2, M3 | DONE (verified by E2E Tier 4 Desktop & Mobile) | direct |
| M5 | Final Milestone: E2E Test Pass (Tiers 1–4) & Hardening | F14 (100% E2E pass) | M4, TEST_READY.md | DONE (87/87 E2E PASS + 12/12 M1 unit PASS) | direct |
| E2E | E2E Testing Track (Parallel) | Opaque-box E2E test infra + Tiers 1–4 tests + `TEST_READY.md` | none (runs parallel) | DONE (96 tests, TEST_READY.md published) | 7dbe04f670ad48211832217ae8c75703 |

---

## Interface Contracts

### Runtime & Environment Configuration
- `MANGAHK_HOST` (default `127.0.0.1`)
- `MANGAHK_PORT` (default `8000`)
- `MANGAHK_DB_PATH` (default `data/mangahk.db`)
- `MANGAHK_MEDIA_DIR` (default `data/private_media`)
- `MANGAHK_SECRET_KEY` (default deterministic dev key; overridable via env)

### Authentication & Device Contract (M1 → M2, M3, M4)
- `POST /api/auth/register` — `{ email, password, display_name, device_name? }` → `201 { user, token, device }` (also sets `HttpOnly` cookie `mangahk_session`).
- `POST /api/auth/login` — `{ email, password, device_name? }` → `200 { user, token, device }` (returns `403 DEVICE_LIMIT_EXCEEDED` if >3 active devices unless existing device reused or one revoked).
- `POST /api/auth/logout` — revokes current session → `200 { ok: true }`.
- `GET /api/auth/me` — returns current `{ user, devices, wallet_balance_coins, subscription, rental_ticket_available }`.
- `POST /api/auth/verify-adult` — `{ confirm_age_18: true, coiao_warning_accepted: true }` → marks user `is_adult_verified = true` (HK COIAO Class II gate).
- `GET /api/auth/devices` / `DELETE /api/auth/devices/{device_id}` — list / revoke registered devices (max 3).
- Auth dependency helper exported by M1 (`backend/app/auth/deps.py`): `get_current_user`, `get_optional_user`.

### Catalog, Discovery & Community Contract (M2 → M4)
- `GET /api/catalog/home` — `{ trending, new_releases, simulpub_schedule, editor_picks }`.
- `GET /api/catalog/series` — query params: `q`, `genre`, `demographic`, `status`, `coiao_class`, `publisher_id`, `sort` → `{ items: SeriesSummary[], total }`.
- `GET /api/catalog/series/{slug}` — `{ series, publisher, license_info, volumes, chapters, user_entitlements, rating_summary }`.
- `GET /api/catalog/covers/{series_slug}` — serves public cover image (supports `?safe=1` blurred version for MTR Safe Mode, or client-side CSS blur).
- `POST /api/community/series/{series_id}/ratings` — `{ score: 1..5 }` → `{ average_rating, rating_count, user_rating }`.
- `GET /api/community/chapters/{chapter_id}/comments` & `POST /api/community/chapters/{chapter_id}/comments` — `{ body, is_spoiler: bool }`.

### DRM-Lite Protected Reader Contract (M2 → M4)
- `GET /api/reader/chapters/{chapter_id}/manifest`
  - Checks: (1) COIAO Class II gate (if series is `CLASS_II_18`, requires authenticated adult-verified user + `?coiao_ack=1` or prior ack, else `403 COIAO_AGE_GATE_REQUIRED`); (2) access entitlement (`is_free_preview` OR chapter/volume purchase OR active Monthly Pass if `is_back_catalog` OR active Wait-for-Free rental ticket), else `402 ENTITLEMENT_REQUIRED`.
  - Returns `200`:
    ```json
    {
      "chapter": { "id": 1, "series_slug": "...", "chapter_number": 1, "title_zh_hk": "...", "title_en": "...", "reading_direction": "RTL", "next_chapter_id": 2, "prev_chapter_id": null },
      "watermark_text": "MangaHK · U#12 · 2026-12-16",
      "tile_grid": 4,
      "pages": [
        { "page_id": 101, "page_number": 1, "width": 900, "height": 1280, "is_spread": false, "scramble_seed": 48291, "signed_url": "/api/reader/pages/101?exp=...&sig=...&uid=..." }
      ]
    }
    ```
- `GET /api/reader/pages/{page_id}?exp=...&sig=...&uid=...`
  - Validates HMAC-SHA256 signature + TTL (≤120s) + `uid` match; rejects invalid/expired with `403`.
  - Reads private page from `MANGAHK_MEDIA_DIR`, applies deterministic 4×4 tile permutation using `scramble_seed` (matching client unscrambler algorithm in `backend/app/media/scramble.py` & `frontend/js/scramble.js`) and subtle forensic watermark, returns `image/png` or `image/webp` with `Cache-Control: private, no-store`.

### Library & Sync Contract (M2 → M4)
- `GET /api/library` — `{ purchased_volumes, purchased_chapters, favorites, history, bookmarks, creator_support_impact }`.
- `POST /api/library/favorites/{series_id}` / `DELETE /api/library/favorites/{series_id}`.
- `PUT /api/library/progress/{chapter_id}` — `{ last_page, total_pages }` → `{ ok: true }`.
- `POST /api/library/bookmarks` / `DELETE /api/library/bookmarks/{bookmark_id}`.

### Monetization & HK Checkout Contract (M3 → M4)
- Supported HK payment methods: `fps` (轉數快), `payme`, `octopus`, `alipayhk`, `wechatpayhk`, `card`.
  - Recurring-capable methods (for Monthly Pass): `card`, `alipayhk`, `fps_edda`.
  - One-time-only methods: `payme`, `octopus`, `fps`, `wechatpayhk` (attempting Monthly Pass with `payme`/`octopus` returns `400 RECURRING_NOT_SUPPORTED` with clear bilingual explanation).
- `GET /api/commerce/packages` — coin packs (HK$28 / HK$68 / HK$128 / HK$288) & Monthly Pass plan (HK$58/mo).
- `GET /api/commerce/wallet` — `{ balance_coins, transactions, subscription, rental_ticket }`.
- `POST /api/commerce/checkout` — `{ item_type: "COIN_PACK"|"VOLUME"|"CHAPTER"|"MONTHLY_PASS", item_id, payment_method, idempotency_key?, simulate_outcome?: "SUCCESS"|"FAILED" }` → `200 { order, payment_instructions (e.g. FPS QR payload), fulfilled: bool }`.
- `POST /api/commerce/unlock` — `{ target_type: "CHAPTER"|"VOLUME", target_id, method: "COINS"|"RENTAL_TICKET" }` → unlocks chapter/volume using coins or daily Wait-for-Free rental ticket (24h expiry).
- `POST /api/commerce/subscription/cancel` — cancels active Monthly Pass at period end.
- `GET /api/commerce/orders` — user order history & creator support breakdown.

---

## Code Layout & Exclusive File Ownership

```
/home/antigravity/leenicholes1214/Manga/
├── PROJECT.md                              # Orchestrator (living SSOT)
├── TEST_INFRA.md                           # E2E Testing Track Orchestrator
├── TEST_READY.md                           # E2E Testing Track Orchestrator
├── .gitignore                              # M1
├── README.md                               # M4 (updated with run/PWA instructions)
├── data/                                   # Runtime generated (gitignored)
│   ├── mangahk.db
│   └── private_media/
├── backend/
│   ├── __init__.py                         # M1
│   ├── app/
│   │   ├── __init__.py                     # M1
│   │   ├── config.py                       # M1
│   │   ├── main.py                         # M1 (app factory, router registration, static mount)
│   │   ├── server.py                       # M1 (entry point)
│   │   ├── db/                             # M1 (schema.py, connection.py, seed.py)
│   │   ├── auth/                           # M1 (routes.py, service.py, deps.py)
│   │   ├── media/                          # M1 (generator.py, scramble.py, watermark.py)
│   │   ├── catalog/                        # M2 (routes.py, service.py)
│   │   ├── reader/                         # M2 (routes.py, service.py, signing.py)
│   │   ├── library/                        # M2 (routes.py, service.py)
│   │   ├── community/                      # M2 (routes.py, service.py)
│   │   └── commerce/                       # M3 (routes.py, service.py, providers.py)
│   ├── scripts/
│   │   └── generate_sample_manga.py        # M1
│   └── tests/                              # Unit & integration tests per milestone
│       ├── test_m1_core_auth_media.py      # M1
│       ├── test_m2_catalog_reader_lib.py   # M2
│       └── test_m3_commerce_payments.py    # M3
├── frontend/                               # M4 (Responsive Web App + Canvas Reader + PWA)
│   ├── index.html
│   ├── manifest.webmanifest
│   ├── sw.js
│   ├── css/
│   │   └── styles.css
│   ├── icons/                              # Generated PWA icons
│   └── js/
│       ├── app.js
│       ├── api.js
│       ├── i18n.js
│       ├── scramble.js
│       ├── reader.js
│       ├── store.js
│       ├── checkout.js
│       ├── library.js
│       └── offline.js
├── mobile/                                 # M4 (Capacitor-ready mobile wrapper config & docs)
│   ├── capacitor.config.json
│   └── README.md
└── tests/
    └── e2e/                                # E2E Testing Track (opaque-box Tiers 1-4 + Tier 5)
```
