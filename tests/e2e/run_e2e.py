"""CLI runner for the 漫港 MangaHK opaque-box E2E test suite.

Usage:
    python3 -m tests.e2e.run_e2e --all
    python3 -m tests.e2e.run_e2e --tier 1 --tier 2 --verbose
    python3 -m tests.e2e.run_e2e --tier 4 --base-url http://127.0.0.1:8000

Exit codes:
    0 — All requested tiers passed (>=1 test discovered per tier)
    1 — One or more tests failed/errored, or a requested tier discovered 0 tests
    2 — Harness / server startup failure
"""

from __future__ import annotations

import argparse
import os
import sys
import time
import unittest
from pathlib import Path
from typing import Optional, Sequence

from tests.e2e.harness import HarnessStartupError, ManagedServer


TIER_MODULES: dict[int, tuple[str, str]] = {
    1: ("Tier 1 — Feature Coverage", "tests.e2e.test_tier1_feature_coverage"),
    2: ("Tier 2 — Boundary & Corner Cases", "tests.e2e.test_tier2_boundary_cases"),
    3: ("Tier 3 — Cross-Feature Combinations", "tests.e2e.test_tier3_cross_feature"),
    4: ("Tier 4 — Real-World Playwright Scenarios", "tests.e2e.test_tier4_playwright_scenarios"),
}


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python3 -m tests.e2e.run_e2e",
        description="Run 漫港 MangaHK opaque-box E2E test suite (Tiers 1–4).",
    )
    parser.add_argument(
        "--tier",
        type=int,
        choices=[1, 2, 3, 4],
        action="append",
        dest="tiers",
        help="Tier(s) to run (repeatable, e.g. --tier 1 --tier 2).",
    )
    parser.add_argument(
        "--all",
        action="store_true",
        help="Run all tiers (1, 2, 3, 4). Default if no --tier is specified.",
    )
    parser.add_argument(
        "--base-url",
        default=None,
        help="Use an already-running server URL instead of launching a managed server.",
    )
    parser.add_argument(
        "-v",
        "--verbose",
        action="store_true",
        help="Verbose unittest output.",
    )
    parser.add_argument(
        "-x",
        "--failfast",
        action="store_true",
        help="Stop on first test failure or error.",
    )
    parser.add_argument(
        "--startup-timeout",
        type=float,
        default=30.0,
        help="Seconds to wait for /api/health during server startup (default: 30).",
    )
    parser.add_argument(
        "--keep-tmp",
        action="store_true",
        help="Preserve isolated temporary DB/media/log directory after teardown.",
    )
    return parser


def resolve_tiers(args: argparse.Namespace) -> list[int]:
    if args.all or not args.tiers:
        return [1, 2, 3, 4]
    seen: list[int] = []
    for t in args.tiers:
        if t not in seen:
            seen.append(t)
    return seen


def run_cli(
    argv: Optional[Sequence[str]] = None,
    *,
    repo_root: Optional[Path] = None,
    tier_modules: Optional[dict[int, tuple[str, str]]] = None,
) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    tiers = resolve_tiers(args)
    modules_map = tier_modules if tier_modules is not None else TIER_MODULES

    try:
        server = ManagedServer(
            repo_root=repo_root,
            base_url=args.base_url,
            startup_timeout=args.startup_timeout,
            keep_tmp=True if args.keep_tmp else None,
        )
        handle = server.start()
    except HarnessStartupError as exc:
        print(f"[HARNESS STARTUP ERROR]\n{exc}", file=sys.stderr)
        return 2
    except Exception as exc:
        print(f"[UNEXPECTED HARNESS ERROR] {exc}", file=sys.stderr)
        return 2

    prev_active = os.environ.get("MANGAHK_E2E_ACTIVE_URL")
    os.environ["MANGAHK_E2E_ACTIVE_URL"] = handle.base_url

    summary: list[dict[str, object]] = []
    overall_ok = True

    try:
        loader = unittest.TestLoader()
        verbosity = 2 if args.verbose else 1

        for tier_num in tiers:
            label, mod_name = modules_map[tier_num]
            print(f"\n=== Running {label} ({mod_name}) ===")
            t0 = time.monotonic()
            suite = loader.loadTestsFromName(mod_name)
            discovered = suite.countTestCases()
            runner = unittest.TextTestRunner(
                verbosity=verbosity,
                failfast=args.failfast,
            )
            result = runner.run(suite)
            elapsed = time.monotonic() - t0

            tier_passed = discovered > 0 and result.wasSuccessful()
            if not tier_passed:
                overall_ok = False

            summary.append(
                {
                    "tier": tier_num,
                    "label": label,
                    "discovered": discovered,
                    "run": result.testsRun,
                    "failures": len(result.failures),
                    "errors": len(result.errors),
                    "skipped": len(result.skipped),
                    "elapsed": elapsed,
                    "status": "PASS" if tier_passed else "FAIL",
                }
            )
            if args.failfast and not tier_passed:
                break
    finally:
        if prev_active is None:
            os.environ.pop("MANGAHK_E2E_ACTIVE_URL", None)
        else:
            os.environ["MANGAHK_E2E_ACTIVE_URL"] = prev_active
        server.stop()

    print("\n" + "=" * 86)
    print(f"{'Tier':<42} {'Run':>5} {'Fail':>5} {'Err':>5} {'Skip':>5} {'Time':>7} {'Status':>7}")
    print("-" * 86)
    tot_run = tot_fail = tot_err = tot_skip = 0
    tot_time = 0.0
    for row in summary:
        tot_run += int(row["run"])
        tot_fail += int(row["failures"])
        tot_err += int(row["errors"])
        tot_skip += int(row["skipped"])
        tot_time += float(row["elapsed"])
        print(
            f"{str(row['label']):<42} "
            f"{int(row['run']):>5} "
            f"{int(row['failures']):>5} "
            f"{int(row['errors']):>5} "
            f"{int(row['skipped']):>5} "
            f"{float(row['elapsed']):>6.2f}s "
            f"{str(row['status']):>7}"
        )
    print("-" * 86)
    overall_label = "PASS" if overall_ok else "FAIL"
    print(
        f"{'TOTAL':<42} "
        f"{tot_run:>5} "
        f"{tot_fail:>5} "
        f"{tot_err:>5} "
        f"{tot_skip:>5} "
        f"{tot_time:>6.2f}s "
        f"{overall_label:>7}"
    )
    print("=" * 86)

    return 0 if overall_ok else 1


def main() -> None:
    sys.exit(run_cli())


if __name__ == "__main__":
    main()
