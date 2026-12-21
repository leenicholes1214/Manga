"""CLI script to initialize DB, seed catalog/demo user, and generate sample HK manga media."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

# Ensure repo root is importable when invoked as `python3 backend/scripts/generate_sample_manga.py`
REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from backend.app.media.generator import DEFAULT_PAGES_PER_CHAPTER, bootstrap_sample_library


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate 漫港 MangaHK sample manga covers & RTL pages")
    parser.add_argument("--force", action="store_true", help="Regenerate existing PNG files")
    parser.add_argument("--db-path", default=None, help="Override MANGAHK_DB_PATH")
    parser.add_argument("--media-dir", default=None, help="Override MANGAHK_MEDIA_DIR")
    parser.add_argument(
        "--pages-per-chapter",
        type=int,
        default=DEFAULT_PAGES_PER_CHAPTER,
        help=f"Number of pages per chapter (default: {DEFAULT_PAGES_PER_CHAPTER})",
    )
    args = parser.parse_args()

    result = bootstrap_sample_library(
        db_path=Path(args.db_path) if args.db_path else None,
        media_dir=Path(args.media_dir) if args.media_dir else None,
        force=args.force,
        pages_per_chapter=max(1, args.pages_per_chapter),
    )
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
