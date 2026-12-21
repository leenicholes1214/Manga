# Test Infrastructure — 漫港 MangaHK E2E Suite

## 1. Overview & Opaque-Box Contract
The 漫港 MangaHK End-to-End (E2E) test suite under `tests/e2e/` is a **self-contained, opaque-box, requirement-driven** test suite built strictly on **Python 3.12 stdlib** (`unittest`, `urllib`, `http.cookiejar`, `socket`, `subprocess`, `tempfile`, `json`) and pre-installed **Playwright (`1.65.2`)** with **Chromium** (`/opt/ms-playwright`).

- **Zero external downloads**: Runs completely offline without `pip install` or `npm install`.
- **Opaque-box isolation**: Tests interact ONLY via public HTTP API contracts and the rendered web/PWA UI defined in `PROJECT.md § Interface Contracts`. E2E tests NEVER import `backend.*` modules.
- **Dynamic discovery**: Tests dynamically discover seeded series, chapters, volumes, COIAO classifications, and commerce packages via public endpoints, and register fresh unique users (`e2e_<uuid>@mangahk.test`) per test for full order-independence.

---

## 2. File Map (`tests/e2e/`)

| File | Responsibility |
|---|---|
| `tests/e2e/__init__.py` | Package marker. |
| `tests/e2e/harness.py` | `ManagedServer`, `ServerHandle`, `HarnessStartupError`, `find_free_port` — isolated temp DB/media dirs, optional seeding, subprocess server launch, `/api/health` polling, fail-fast crash capture, `SIGTERM → SIGKILL` teardown. |
| `tests/e2e/http_client.py` | Pure-stdlib `ApiClient` & `ApiResponse` with isolated per-client `CookieJar`, Bearer/Cookie/None auth modes, resilient response extractors, and image validators. |
| `tests/e2e/fixtures.py` | Dynamic opaque-box catalog & commerce discovery (`CatalogDiscovery`, `CommerceDiscovery`) and isolated test user factory. |
| `tests/e2e/browser.py` | Playwright Chromium launcher (`/opt/ms-playwright` auto-detection, Linux container flags), Desktop (`1280×800`) & Mobile (`390×844`) context presets, console/pageerror diagnostics, `<canvas>` pixel-rendering validator, horizontal overflow check. |
| `tests/e2e/run_e2e.py` | CLI runner with `--tier 1..4`, `--all`, `--base-url`, `--verbose`, `--failfast`, `--startup-timeout`, `--keep-tmp`, formatted summary table, and structured exit codes. |
| `tests/e2e/test_tier1_feature_coverage.py` | **Tier 1 (Feature Coverage)**: >=30 isolated happy-path API tests across Areas A–E (>=6 per area). |
| `tests/e2e/test_tier2_boundary_cases.py` | **Tier 2 (Boundary & Corner Cases)**: >=30 isolated negative/boundary/error API tests across Areas A–E (>=6 per area). |
| `tests/e2e/test_tier3_cross_feature.py` | **Tier 3 (Cross-Feature Combinations)**: >=7 multi-feature end-to-end API workflows (monetized reading, Monthly Pass vs New Release, Wait-for-Free cooldown, COIAO 18+ gate, 4th-device limit + revoke + sync, Community/MTR Safe/Spoiler, Volume checkout idempotency). |
| `tests/e2e/test_tier4_playwright_scenarios.py` | **Tier 4 (Real-World Application Scenarios)**: >=6 full end-user HK Playwright workflows run across BOTH Desktop (`1280×800`) and Mobile (`390×844`) viewports. |
| `tests/e2e/test_harness_self.py` | Harness & browser self-tests against an isolated temporary mock server (verifiable even before the application server is built). |

---

## 3. Server Lifecycle & Environment Variables

When running in **Managed Mode** (default, without `--base-url`), `ManagedServer` configures an isolated runtime environment:
- `MANGAHK_HOST=127.0.0.1`
- `MANGAHK_PORT=<ephemeral free port>`
- `MANGAHK_DB_PATH=<tmp>/mangahk.db`
- `MANGAHK_MEDIA_DIR=<tmp>/private_media`
- `MANGAHK_SECRET_KEY=mangahk-e2e-isolated-secret-key`
- `PYTHONPATH=<repo root>`
- `PYTHONUNBUFFERED=1`

Lifecycle steps:
1. If `backend/scripts/generate_sample_manga.py` exists, executes it once with the isolated env vars. If absent, proceeds assuming the server auto-seeds on startup.
2. Launches `python3 -m backend.app.server` in its own process group (`start_new_session=True`), redirecting stdout/stderr to log files in `<tmp>` to prevent pipe buffer deadlocks.
3. Polls `GET http://127.0.0.1:<port>/api/health` until `200` with `{"status": "ok"}`, failing fast if the subprocess exits early.
4. On teardown, sends `SIGTERM` to the process group, waits up to 5s, escalates to `SIGKILL` if needed, and removes `<tmp>` (unless `--keep-tmp` or `MANGAHK_E2E_KEEP_TMP=1` is set).

### Playwright Chromium Configuration
- Auto-sets `PLAYWRIGHT_BROWSERS_PATH=/opt/ms-playwright` if unset and `/opt/ms-playwright` exists.
- Launches Chromium headless with `--no-sandbox`, `--disable-setuid-sandbox`, `--disable-dev-shm-usage`, `--disable-gpu`.

---

## 4. CLI Usage & Exit Codes

Run from project root (`/home/antigravity/leenicholes1214/Manga`):

```bash
# Run all 4 tiers against an isolated managed server
python3 -m tests.e2e.run_e2e --all

# Run individual tiers
python3 -m tests.e2e.run_e2e --tier 1
python3 -m tests.e2e.run_e2e --tier 2
python3 -m tests.e2e.run_e2e --tier 3
python3 -m tests.e2e.run_e2e --tier 4

# Run multiple tiers with verbose output and fail-fast
python3 -m tests.e2e.run_e2e --tier 1 --tier 2 --verbose --failfast

# Run against an already-running server
python3 -m tests.e2e.run_e2e --all --base-url http://127.0.0.1:8000

# Run harness self-tests (no app server required)
python3 -m unittest discover -s tests/e2e -p "test_harness_self.py" -v
```

### Exit Codes
- `0`: All requested tiers passed (and every requested tier discovered >= 1 test).
- `1`: One or more tests failed/errored, or a requested tier discovered 0 tests.
- `2`: Harness / server startup failure (`HarnessStartupError`).
