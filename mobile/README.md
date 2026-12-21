# 漫港 MangaHK — Mobile Reader-App Wrapper (Capacitor)

This directory contains the Capacitor-ready configuration for packaging the unified responsive web app (`../frontend`) into native iOS and Android **Reader Apps**.

## Reader-App Architecture (Avoiding 15–30% App Store IAP Fees)
1. **Web Checkout (`https://mangahk.hk`)**: Hong Kong readers top up HKD Coins, purchase Volumes, or subscribe to the Monthly Back-Catalog Pass via **FPS (轉數快)**, **PayMe**, **Octopus**, **AlipayHK**, **WeChat Pay HK**, or **Credit Card**.
2. **Instant Cross-Device Sync**: All purchases and entitlements are persisted server-side and immediately synced to up to **3 active devices** via Bearer token / session auth (`GET /api/auth/me`, `GET /api/library`).
3. **Mobile Reading Experience**:
   - **PWA Installable Today**: Open the web app in Safari (iOS) or Chrome (Android) and tap **Add to Home Screen** — powered by `frontend/manifest.webmanifest` and `frontend/sw.js`.
   - **Native Capacitor Build**:
     ```bash
     npm install @capacitor/core @capacitor/cli @capacitor/android @capacitor/ios
     npx cap sync
     npx cap open android   # or: npx cap open ios (requires macOS + Xcode)
     ```
