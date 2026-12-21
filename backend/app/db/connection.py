"""SQLite connection utilities with WAL mode and foreign keys enabled."""

from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterator

from backend.app.config import get_db_path


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def utc_now_iso() -> str:
    """Return an ISO-8601 UTC timestamp string suitable for lexicographical SQLite comparison."""
    return utc_now().strftime("%Y-%m-%dT%H:%M:%SZ")


def resolve_db_path(db_path: str | Path | None = None) -> Path:
    if db_path is None:
        return get_db_path()
    return Path(db_path)


def get_connection(
    db_path: str | Path | None = None,
    *,
    isolation_level: str | None = "",
) -> sqlite3.Connection:
    """Open a SQLite connection configured with WAL mode, foreign keys, and Row factory."""
    resolved = resolve_db_path(db_path)
    resolved.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(
        str(resolved),
        timeout=30.0,
        isolation_level=isolation_level,
        check_same_thread=False,
    )
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA busy_timeout = 10000;")
    conn.execute("PRAGMA journal_mode = WAL;")
    conn.execute("PRAGMA synchronous = NORMAL;")
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


@contextmanager
def db_session(
    db_path: str | Path | None = None,
    *,
    immediate: bool = False,
) -> Iterator[sqlite3.Connection]:
    """Context manager yielding a SQLite connection with automatic commit/rollback/close.

    When ``immediate=True``, opens the connection in autocommit mode and executes
    ``BEGIN IMMEDIATE`` so concurrent check-then-act writers serialize cleanly at
    the SQLite write lock rather than racing under DEFERRED read snapshots.
    """
    if immediate:
        conn = get_connection(db_path, isolation_level=None)
        tx_started = False
        try:
            conn.execute("BEGIN IMMEDIATE")
            tx_started = True
            yield conn
            conn.execute("COMMIT")
        except Exception:
            if tx_started and conn.in_transaction:
                conn.execute("ROLLBACK")
            raise
        finally:
            conn.close()
        return

    conn = get_connection(db_path)
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
