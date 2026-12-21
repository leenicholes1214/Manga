"""Community service: 1-5 star series ratings and spoiler-tagged chapter comments."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from backend.app.db.connection import db_session, utc_now_iso


class CommunityError(Exception):
    """Domain error for community endpoints."""

    def __init__(self, status_code: int, code: str, message: str, message_zh_hk: str) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.detail = {
            "code": code,
            "message": message,
            "message_zh_hk": message_zh_hk,
        }


def rate_series(*, db_path: Path, user_id: int, series_id: int, score: int) -> dict[str, Any]:
    if score < 1 or score > 5:
        raise CommunityError(
            status_code=400,
            code="INVALID_RATING",
            message="Rating score must be between 1 and 5.",
            message_zh_hk="評分必須介乎 1 至 5 星之間。",
        )
    now_iso = utc_now_iso()
    with db_session(db_path) as conn:
        exists = conn.execute("SELECT id FROM series WHERE id = ?", (series_id,)).fetchone()
        if exists is None:
            raise CommunityError(
                status_code=404,
                code="SERIES_NOT_FOUND",
                message="Series not found.",
                message_zh_hk="找不到該漫畫作品。",
            )
        conn.execute(
            """
            INSERT INTO ratings (user_id, series_id, score, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(user_id, series_id) DO UPDATE SET
                score = excluded.score,
                updated_at = excluded.updated_at
            """,
            (user_id, series_id, score, now_iso, now_iso),
        )
        agg = conn.execute(
            "SELECT AVG(score) AS avg_score, COUNT(*) AS cnt FROM ratings WHERE series_id = ?",
            (series_id,),
        ).fetchone()
        avg_rating = round(float(agg["avg_score"]), 2) if agg and agg["avg_score"] is not None else 0.0
        rating_count = int(agg["cnt"]) if agg else 0

    return {
        "series_id": series_id,
        "average_rating": avg_rating,
        "rating_count": rating_count,
        "user_rating": score,
    }


def list_chapter_comments(*, db_path: Path, chapter_id: int) -> dict[str, Any]:
    with db_session(db_path) as conn:
        ch = conn.execute("SELECT id FROM chapters WHERE id = ?", (chapter_id,)).fetchone()
        if ch is None:
            raise CommunityError(
                status_code=404,
                code="CHAPTER_NOT_FOUND",
                message="Chapter not found.",
                message_zh_hk="找不到該章節。",
            )
        rows = conn.execute(
            """
            SELECT c.id, c.chapter_id, c.user_id, c.body, c.is_spoiler, c.created_at,
                   u.display_name AS author_display_name
            FROM comments c
            JOIN users u ON u.id = c.user_id
            WHERE c.chapter_id = ?
            ORDER BY c.created_at DESC, c.id DESC
            """,
            (chapter_id,),
        ).fetchall()

    items = [
        {
            "id": int(r["id"]),
            "chapter_id": int(r["chapter_id"]),
            "user_id": int(r["user_id"]),
            "author_display_name": r["author_display_name"],
            "body": r["body"],
            "is_spoiler": bool(r["is_spoiler"]),
            "created_at": r["created_at"],
        }
        for r in rows
    ]
    return {"items": items, "comments": items, "total": len(items)}


def create_chapter_comment(
    *,
    db_path: Path,
    user_id: int,
    chapter_id: int,
    body: str,
    is_spoiler: bool = False,
) -> dict[str, Any]:
    clean_body = (body or "").strip()
    if not clean_body or len(clean_body) > 1000:
        raise CommunityError(
            status_code=400,
            code="INVALID_COMMENT",
            message="Comment body must be between 1 and 1000 characters.",
            message_zh_hk="留言內容長度必須為 1 至 1000 字。",
        )
    now_iso = utc_now_iso()
    with db_session(db_path) as conn:
        ch = conn.execute("SELECT id FROM chapters WHERE id = ?", (chapter_id,)).fetchone()
        if ch is None:
            raise CommunityError(
                status_code=404,
                code="CHAPTER_NOT_FOUND",
                message="Chapter not found.",
                message_zh_hk="找不到該章節。",
            )
        cur = conn.execute(
            """
            INSERT INTO comments (user_id, chapter_id, body, is_spoiler, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (user_id, chapter_id, clean_body, 1 if is_spoiler else 0, now_iso, now_iso),
        )
        cid = int(cur.lastrowid)
        user_row = conn.execute("SELECT display_name FROM users WHERE id = ?", (user_id,)).fetchone()
        display_name = user_row["display_name"] if user_row else "Reader"

    comment = {
        "id": cid,
        "chapter_id": chapter_id,
        "user_id": user_id,
        "author_display_name": display_name,
        "body": clean_body,
        "is_spoiler": bool(is_spoiler),
        "created_at": now_iso,
    }
    return {"id": cid, "comment": comment}
