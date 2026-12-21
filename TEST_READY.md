# TEST_READY — 漫港 MangaHK Opaque-Box E2E Test Suite

**Status**: **READY FOR M5 EXECUTION** (E2E Testing Track Gate PASSED — Iteration 2)

## Verified Suite Summary
- **Location**: `/home/antigravity/leenicholes1214/Manga/tests/e2e/`
- **Infrastructure Doc**: `/home/antigravity/leenicholes1214/Manga/TEST_INFRA.md`
- **Dependencies**: Zero external downloads — Python 3.12 stdlib + pre-installed Playwright (`1.65.2`) with Chromium (`/opt/ms-playwright`).
- **Opaque-Box Guarantee**: Zero `backend.*` imports across all 11 files under `tests/e2e/` (verified by AST + Forensic Auditor).

### Test Counts by Tier (**96 Total Tests**: 87 E2E Tier Tests + 9 Harness Self-Tests)
| Tier | Module | Count | Coverage |
|---|---|---|---|
| **Tier 1 (Feature Coverage)** | `tests/e2e/test_tier1_feature_coverage.py` | **34** | Happy-path API tests across Areas A–E (A: 7, B: 7, C: 6, D: 6, E: 8) covering F1–F10. |
| **Tier 2 (Boundary & Corner Cases)** | `tests/e2e/test_tier2_boundary_cases.py` | **34** | Negative/boundary/error tests across Areas A–E (A: 7, B: 6, C: 7, D: 6, E: 8): 4th-device `403 DEVICE_LIMIT_EXCEEDED`, `402 ENTITLEMENT_REQUIRED`, `403 COIAO_AGE_GATE_REQUIRED`, `400 RECURRING_NOT_SUPPORTED` for PayMe/Octopus Monthly Pass, tampered/expired signed URLs `403`, SQLi/empty search, cross-user isolation. |
| **Tier 3 (Cross-Feature Combinations)** | `tests/e2e/test_tier3_cross_feature.py` | **7** | End-to-end pairwise & multi-feature workflows (T3.1–T3.7): FPS coin top-up → paid unlock → DRM reader → progress/bookmark/Creator Support; Monthly Pass vs New Release; Wait-for-Free cooldown; COIAO 18+ gate; 4th-device limit + revoke + cross-device sync; Community/MTR Safe/Spoiler; Volume Octopus idempotency. |
| **Tier 4 (Real-World Playwright Scenarios)** | `tests/e2e/test_tier4_playwright_scenarios.py` | **12** | 6 full end-user HK workflows (T4.1–T4.6) run across **BOTH Desktop (`1280×800`) and Mobile (`390×844`)** viewports: Storefront/Search/`zh-HK`↔`en`/`ja`/Official License; MTR Safe Mode cover blur; Register → FPS Checkout → Unlock → HTML5 `<canvas>` Reader (pixel & color verification, watermark, 0 raw `<img>` leaks, RTL/Spread/Scroll); COIAO 18+ modal; Installable PWA (`manifest.webmanifest`, `sw.js`, Mobile bottom nav, 0 console/page errors, 0 horizontal overflow); Spoiler comment mask/reveal & Library sync. |
| **Harness & Browser Self-Tests** | `tests/e2e/test_harness_self.py` | **9** | Verified **9/9 PASS** (external `--base-url`, managed seed/teardown/cleanup, missing-seed fallback, `SIGKILL` escalation, fail-fast stderr capture, Playwright Desktop+Mobile Chromium `<canvas>` smoke, CLI exit codes `0`/`1`/`2`, mobile horizontal overflow detection, async/blank/solid canvas detection). |

## How M5 Runs the E2E Suite
From `/home/antigravity/leenicholes1214/Manga`:
```bash
# Run all 4 tiers against an isolated temp DB & private media dir
python3 -m tests.e2e.run_e2e --all --verbose

# Or run individual tiers
python3 -m tests.e2e.run_e2e --tier 1 --verbose
python3 -m tests.e2e.run_e2e --tier 2 --verbose
python3 -m tests.e2e.run_e2e --tier 3 --verbose
python3 -m tests.e2e.run_e2e --tier 4 --verbose

# Or target an already-running server
python3 -m tests.e2e.run_e2e --all --base-url http://127.0.0.1:8000
```

## Independent Verification Sign-Off (Iteration 2)
- Primary Reviewer: **APPROVE**
- Secondary Reviewer: **APPROVE**
- Challenger 1 (Browser, Mobile Overflow & Async Canvas): **CONFIRMED**
- Challenger 2 (Negative-Contract Defect Detection): **CONFIRMED**
- Forensic Integrity Auditor (Intermediate Track Audit): **CLEAN**
