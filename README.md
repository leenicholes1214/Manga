# 漫港 MangaHK — Hong Kong Authorized Japanese Manga Platform

**漫港 MangaHK** is a unified responsive web application + installable offline mobile PWA (with a Capacitor-ready native mobile Reader-App wrapper) designed to give Hong Kong readers a fast, clean, localized, and 100% legal alternative to piracy sites.

## Key Features
- **Copyright-Safe HK Sample Manga Catalog**: 4 original procedurally generated Hong Kong-localized series (`霓虹九龍刃`, `叮叮車與櫻花日記`, `維港怪異事件簿`, `深夜新宿暗影錄`) with authentic `zh-HK` / `en` / `ja` metadata, RTL multi-panel pages, double-page spreads, and verified **Official License (`正版授權`)** publisher cards.
- **Hybrid HK Monetization**: Free preview chapters (Ch. 1–2), daily **Wait-for-Free (`每日免費租借券`)** 24-hour rental, HKD Coin Wallet & per-chapter/per-volume purchases, and optional **Monthly Back-Catalog Pass (`月費暢讀通行證`, HK$58/mo)**.
- **Simulated HK Checkout + Pluggable Payment Adapter**: Supports **FPS 轉數快 QR**, **PayMe**, **Octopus**, **AlipayHK**, **WeChat Pay HK**, **Credit Card**, and **FPS eDDA**, enforcing real HK recurring vs one-time rules (PayMe & Octopus are one-time only) with idempotent fulfillment and a `StripeHKAdapter` stub.
- **Publisher-Grade DRM-Lite & HK COIAO (Cap. 390) Compliance**:
  - Private media storage (never exposed as static files)
  - Short-lived HMAC-SHA256 signed page URLs (≤120s TTL) bound to user ID
  - Deterministic 4×4 tile scrambling (Mulberry32 + Fisher-Yates) unscrambled onto HTML5 `<canvas>` with zero raw `<img>` leaks
  - Subtle diagonal & corner forensic user watermark
  - Max 3 active devices per account with remote revocation
  - HK COIAO Class I / 15+ / Class II (18+ statutory warning interstitial & adult verification); Class III strictly excluded
  - **MTR Safe Mode** cover blur for commuting
- **Bilingual UX & Offline Mobile PWA**: `zh-HK` primary + `en` toggle + `ja` original titles; RTL page-flip, Desktop 2-page spread, Mobile vertical scroll; 1–5 star ratings, spoiler-tagged chapter comments, Creator Support Impact badges, Service Worker (`sw.js`), and installable `manifest.webmanifest`.

## Quick Start

### 1. Generate Sample Manga & Seed Database
```bash
python3 backend/scripts/generate_sample_manga.py
```

### 2. Start the Full-Stack Server
```bash
python3 -m backend.app.server
```
Default address: `http://127.0.0.1:8000` (Health check: `GET /api/health`).
Configurable via `MANGAHK_HOST`, `MANGAHK_PORT`, `MANGAHK_DB_PATH`, `MANGAHK_MEDIA_DIR`, and `MANGAHK_SECRET_KEY`.

Demo account (seeded automatically with 300 welcome coins):
- **Email**: `demo@mangahk.hk`
- **Password**: `MangaHK2026!`

### 3. Run Tests
```bash
# Backend unit & integration tests (M1)
python3 -m unittest backend/tests/test_m1_core_auth_media.py -v

# Full opaque-box E2E suite (Tiers 1–4: API + Desktop & Mobile Playwright)
python3 -m tests.e2e.run_e2e --all --verbose
```
