"""Library service: bookshelf, favorites, reading history/progress sync, bookmarks, and Creator Support Impact."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from backend.app.db.connection import db_session, utc_now_iso


class LibraryError(Exception):
    """Domain error for library endpoints."""

    def __init__(self, status_code: int, code: str, message: str, message_zh_hk: str) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.detail = {
            "code": code,
            "message": message,
            "message_zh_hk": message_zh_hk,
        }


def get_user_library(*, db_path: Path, user_id: int) -> dict[str, Any]:
    now_iso = utc_now_iso()
    with db_session(db_path) as conn:
        vol_rows = conn.execute(
            """
            SELECT v.id AS volume_id, v.volume_number, v.title_zh_hk, v.title_en,
                   v.isbn_hk, v.price_coins, v.price_hkd_cents,
                   s.id AS series_id, s.slug AS series_slug,
                   s.title_zh_hk AS series_title_zh_hk, s.title_en AS series_title_en,
                   s.title_ja AS series_title_ja, s.coiao_class,
                   e.source, e.granted_at
            FROM entitlements e
            JOIN volumes v ON v.id = e.target_id
            JOIN series s ON s.id = v.series_id
            WHERE e.user_id = ? AND e.target_type = 'VOLUME'
              AND (e.expires_at IS NULL OR e.expires_at > ?)
            ORDER BY e.granted_at DESC
            """,
            (user_id, now_iso),
        ).fetchall()
        purchased_volumes = [
            {
                "volume_id": int(r["volume_id"]),
                "volume_number": int(r["volume_number"]),
                "title_zh_hk": r["title_zh_hk"],
                "title_en": r["title_en"],
                "isbn_hk": r["isbn_hk"],
                "series_id": int(r["series_id"]),
                "series_slug": r["series_slug"],
                "series_title_zh_hk": r["series_title_zh_hk"],
                "series_title_en": r["series_title_en"],
                "series_title_ja": r["series_title_ja"],
                "coiao_class": r["coiao_class"],
                "cover_url": f"/api/catalog/covers/{r['series_slug']}",
                "source": r["source"],
                "granted_at": r["granted_at"],
            }
            for r in vol_rows
        ]

        ch_rows = conn.execute(
            """
            SELECT c.id AS chapter_id, c.chapter_number, c.title_zh_hk, c.title_en, c.title_ja,
                   s.id AS series_id, s.slug AS series_slug,
                   s.title_zh_hk AS series_title_zh_hk, s.title_en AS series_title_en,
                   s.coiao_class,
                   e.source, e.granted_at, e.expires_at
            FROM entitlements e
            JOIN chapters c ON c.id = e.target_id
            JOIN series s ON s.id = c.series_id
            WHERE e.user_id = ? AND e.target_type = 'CHAPTER'
              AND (e.expires_at IS NULL OR e.expires_at > ?)
            ORDER BY e.granted_at DESC
            """,
            (user_id, now_iso),
        ).fetchall()
        purchased_chapters = [
            {
                "chapter_id": int(r["chapter_id"]),
                "chapter_number": int(r["chapter_number"]),
                "title_zh_hk": r["title_zh_hk"],
                "title_en": r["title_en"],
                "title_ja": r["title_ja"],
                "series_id": int(r["series_id"]),
                "series_slug": r["series_slug"],
                "series_title_zh_hk": r["series_title_zh_hk"],
                "series_title_en": r["series_title_en"],
                "coiao_class": r["coiao_class"],
                "cover_url": f"/api/catalog/covers/{r['series_slug']}",
                "source": r["source"],
                "granted_at": r["granted_at"],
                "expires_at": r["expires_at"],
            }
            for r in ch_rows
        ]

        fav_rows = conn.execute(
            """
            SELECT s.id AS series_id, s.slug, s.title_zh_hk, s.title_en, s.title_ja,
                   s.author_zh_hk, s.author_en, s.coiao_class, s.status, s.license_id,
                   f.created_at AS favorited_at
            FROM favorites f
            JOIN series s ON s.id = f.series_id
            WHERE f.user_id = ?
            ORDER BY f.created_at DESC
            """,
            (user_id,),
        ).fetchall()
        favorites = [
            {
                "series_id": int(r["series_id"]),
                "id": int(r["series_id"]),
                "slug": r["slug"],
                "title_zh_hk": r["title_zh_hk"],
                "title_en": r["title_en"],
                "title_ja": r["title_ja"],
                "author_zh_hk": r["author_zh_hk"],
                "author_en": r["author_en"],
                "coiao_class": r["coiao_class"],
                "status": r["status"],
                "license_id": r["license_id"],
                "cover_url": f"/api/catalog/covers/{r['slug']}",
                "cover_safe_url": f"/api/catalog/covers/{r['slug']}?safe=1",
                "favorited_at": r["favorited_at"],
            }
            for r in fav_rows
        ]

        hist_rows = conn.execute(
            """
            SELECT rp.chapter_id, rp.series_id, rp.last_page, rp.total_pages, rp.completed, rp.updated_at,
                   c.chapter_number, c.title_zh_hk AS chapter_title_zh_hk, c.title_en AS chapter_title_en,
                   s.slug AS series_slug, s.title_zh_hk AS series_title_zh_hk, s.title_en AS series_title_en,
                   s.coiao_class
            FROM reading_progress rp
            JOIN chapters c ON c.id = rp.chapter_id
            JOIN series s ON s.id = rp.series_id
            WHERE rp.user_id = ?
            ORDER BY rp.updated_at DESC
            """,
            (user_id,),
        ).fetchall()
        history = [
            {
                "chapter_id": int(r["chapter_id"]),
                "series_id": int(r["series_id"]),
                "series_slug": r["series_slug"],
                "series_title_zh_hk": r["series_title_zh_hk"],
                "series_title_en": r["series_title_en"],
                "coiao_class": r["coiao_class"],
                "cover_url": f"/api/catalog/covers/{r['series_slug']}",
                "chapter_number": int(r["chapter_number"]),
                "chapter_title_zh_hk": r["chapter_title_zh_hk"],
                "chapter_title_en": r["chapter_title_en"],
                "last_page": int(r["last_page"]),
                "total_pages": int(r["total_pages"]),
                "completed": bool(r["completed"]),
                "updated_at": r["updated_at"],
            }
            for r in hist_rows
        ]

        bm_rows = conn.execute(
            """
            SELECT b.id, b.series_id, b.chapter_id, b.page_number, b.note, b.created_at,
                   c.chapter_number, c.title_zh_hk AS chapter_title_zh_hk, c.title_en AS chapter_title_en,
                   s.slug AS series_slug, s.title_zh_hk AS series_title_zh_hk, s.title_en AS series_title_en
            FROM bookmarks b
            JOIN chapters c ON c.id = b.chapter_id
            JOIN series s ON s.id = b.series_id
            WHERE b.user_id = ?
            ORDER BY b.created_at DESC
            """,
            (user_id,),
        ).fetchall()
        bookmarks = [
            {
                "id": int(r["id"]),
                "series_id": int(r["series_id"]),
                "series_slug": r["series_slug"],
                "series_title_zh_hk": r["series_title_zh_hk"],
                "series_title_en": r["series_title_en"],
                "chapter_id": int(r["chapter_id"]),
                "chapter_number": int(r["chapter_number"]),
                "chapter_title_zh_hk": r["chapter_title_zh_hk"],
                "chapter_title_en": r["chapter_title_en"],
                "page_number": int(r["page_number"]),
                "note": r["note"],
                "created_at": r["created_at"],
            }
            for r in bm_rows
        ]

        order_agg = conn.execute(
            """
            SELECT COALESCE(SUM(amount_hkd_cents), 0) AS total_spent,
                   COALESCE(SUM(creator_share_hkd_cents), 0) AS creator_share,
                   COUNT(*) AS paid_orders
            FROM orders
            WHERE user_id = ? AND status = 'PAID'
            """,
            (user_id,),
        ).fetchone()
        total_spent_cents = int(order_agg["total_spent"]) if order_agg is not None else 0
        creator_share_cents = int(order_agg["creator_share"]) if order_agg is not None else 0
        paid_orders = int(order_agg["paid_orders"]) if order_agg is not None else 0

        sub_row = conn.execute(
            """
            SELECT id FROM subscriptions
            WHERE user_id = ? AND status IN ('ACTIVE', 'CANCELING') AND current_period_end > ?
            LIMIT 1
            """,
            (user_id, now_iso),
        ).fetchone()
        has_active_pass = sub_row is not None

    if total_spent_cents >= 10000 or len(purchased_volumes) >= 2:
        badge_zh_hk = "正版黃金守護者"
        badge_en = "Gold Legal Manga Patron"
    elif total_spent_cents > 0 or len(purchased_chapters) > 0 or len(purchased_volumes) > 0 or has_active_pass:
        badge_zh_hk = "正版漫畫支持者"
        badge_en = "Official Creator Supporter"
    else:
        badge_zh_hk = "正版閱讀新手"
        badge_en = "Legal Manga Reader"

    creator_support_impact = {
        "total_spent_hkd_cents": total_spent_cents,
        "total_spent_hkd": round(total_spent_cents / 100.0, 2),
        "creator_share_hkd_cents": creator_share_cents,
        "creator_share_hkd": round(creator_share_cents / 100.0, 2),
        "paid_orders_count": paid_orders,
        "chapters_unlocked_count": len(purchased_chapters),
        "volumes_purchased_count": len(purchased_volumes),
        "has_active_pass": has_active_pass,
        "badge_zh_hk": badge_zh_hk,
        "badge_en": badge_en,
        "message_zh_hk": f"您已透過正版購買為日本漫畫家及出版社貢獻約 HK${creator_share_cents / 100:.2f} 版稅支持！",
        "message_en": f"Your legal purchases have contributed approximately HK${creator_share_cents / 100:.2f} directly to Japanese creators & publishers!",
    }

    return {
        "purchased_volumes": purchased_volumes,
        "purchased_chapters": purchased_chapters,
        "favorites": favorites,
        "history": history,
        "bookmarks": bookmarks,
        "creator_support_impact": creator_support_impact,
    }


def add_favorite(*, db_path: Path, user_id: int, series_id: int) -> dict[str, Any]:
    now_iso = utc_now_iso()
    with db_session(db_path) as conn:
        exists = conn.execute("SELECT id FROM series WHERE id = ?", (series_id,)).fetchone()
        if exists is None:
            raise LibraryError(
                status_code=404,
                code="SERIES_NOT_FOUND",
                message="Series not found.",
                message_zh_hk="找不到該漫畫作品。",
            )
        conn.execute(
            "INSERT OR IGNORE INTO favorites (user_id, series_id, created_at) VALUES (?, ?, ?)",
            (user_id, series_id, now_iso),
        )
    return {"ok": True, "series_id": series_id, "is_favorite": True}


def remove_favorite(*, db_path: Path, user_id: int, series_id: int) -> dict[str, Any]:
    with db_session(db_path) as conn:
        conn.execute(
            "DELETE FROM favorites WHERE user_id = ? AND series_id = ?",
            (user_id, series_id),
        )
    return {"ok": True, "series_id": series_id, "is_favorite": False}


def upsert_reading_progress(
    *,
    db_path: Path,
    user_id: int,
    chapter_id: int,
    last_page: int,
    total_pages: int,
) -> dict[str, Any]:
    if last_page < 1 or total_pages < 1:
        raise LibraryError(
            status_code=400,
            code="INVALID_PROGRESS",
            message="Page numbers must be positive integers.",
            message_zh_hk="頁碼必須為正整數。",
        )

    now_iso = utc_now_iso()
    clamped_last = min(last_page, total_pages)
    completed = 1 if clamped_last >= total_pages else 0

    with db_session(db_path) as conn:
        ch = conn.execute("SELECT id, series_id FROM chapters WHERE id = ?", (chapter_id,)).fetchone()
        if ch is None:
            raise LibraryError(
                status_code=404,
                code="CHAPTER_NOT_FOUND",
                message="Chapter not found.",
                message_zh_hk="找不到該章節。",
            )
        series_id = int(ch["series_id"])
        conn.execute(
            """
            INSERT INTO reading_progress (user_id, series_id, chapter_id, last_page, total_pages, completed, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(user_id, chapter_id) DO UPDATE SET
                last_page = excluded.last_page,
                total_pages = excluded.total_pages,
                completed = excluded.completed,
                updated_at = excluded.updated_at
            """,
            (user_id, series_id, chapter_id, clamped_last, total_pages, completed, now_iso),
        )

    return {
        "ok": True,
        "progress": {
            "series_id": series_id,
            "chapter_id": chapter_id,
            "last_page": clamped_last,
            "total_pages": total_pages,
            "completed": bool(completed),
            "updated_at": now_iso,
        },
    }


def create_bookmark(
    *,
    db_path: Path,
    user_id: int,
    chapter_id: int,
    page_number: int,
    note: str = "",
) -> dict[str, Any]:
    if page_number < 1:
        raise LibraryError(
            status_code=400,
            code="INVALID_PAGE_NUMBER",
            message="Page number must be >= 1.",
            message_zh_hk="頁碼必須大於或等於 1。",
        )
    clean_note = (note or "").strip()[:300]
    now_iso = utc_now_iso()

    with db_session(db_path) as conn:
        ch = conn.execute("SELECT id, series_id FROM chapters WHERE id = ?", (chapter_id,)).fetchone()
        if ch is None:
            raise LibraryError(
                status_code=404,
                code="CHAPTER_NOT_FOUND",
                message="Chapter not found.",
                message_zh_hk="找不到該章節。",
            )
        series_id = int(ch["series_id"])
        conn.execute(
            """
            INSERT INTO bookmarks (user_id, series_id, chapter_id, page_number, note, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT(user_id, chapter_id, page_number) DO UPDATE SET
                note = excluded.note,
                created_at = excluded.created_at
            """,
            (user_id, series_id, chapter_id, page_number, clean_note, now_iso),
        )
        row = conn.execute(
            "SELECT * FROM bookmarks WHERE user_id = ? AND chapter_id = ? AND page_number = ?",
            (user_id, chapter_id, page_number),
        ).fetchone()
        assert row is not None
        bookmark = {
            "id": int(row["id"]),
            "series_id": int(row["series_id"]),
            "chapter_id": int(row["chapter_id"]),
            "page_number": int(row["page_number"]),
            "note": row["note"],
            "created_at": row["created_at"],
        }

    return {"id": bookmark["id"], "bookmark": bookmark}


def delete_bookmark(*, db_path: Path, user_id: int, bookmark_id: int) -> dict[str, Any]:
    with db_session(db_path) as conn:
        cur = conn.execute(
            "DELETE FROM bookmarks WHERE id = ? AND user_id = ?",
            (bookmark_id, user_id),
        )
        if cur.rowcount == 0:
            raise LibraryError(
                status_code=404,
                code="BOOKMARK_NOT_FOUND",
                message="Bookmark not found.",
                message_zh_hk="找不到該書籤。",
            )
    return {"ok": True, "deleted_bookmark_id": bookmark_id}
