"""Catalog, discovery, search, official license metadata, and cover serving service."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Any

from backend.app.db.connection import db_session, utc_now, utc_now_iso
from datetime import timedelta

SIMULPUB_DAY_ORDER: dict[str, int] = {
    "MON": 1,
    "TUE": 2,
    "WED": 3,
    "THU": 4,
    "FRI": 5,
    "SAT": 6,
    "SUN": 7,
}


class CatalogError(Exception):
    """Domain error for catalog endpoints."""

    def __init__(self, status_code: int, code: str, message: str, message_zh_hk: str) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.detail = {
            "code": code,
            "message": message,
            "message_zh_hk": message_zh_hk,
        }


def _parse_json_list(raw: str | None) -> list[str]:
    if not raw:
        return []
    try:
        parsed = json.loads(raw)
        return [str(x) for x in parsed] if isinstance(parsed, list) else []
    except (ValueError, TypeError):
        return []


def serialize_publisher(row: sqlite3.Row) -> dict[str, Any]:
    return {
        "id": int(row["publisher_id"] if "publisher_id" in row.keys() else row["id"]),
        "code": row["pub_code"] if "pub_code" in row.keys() else row["code"],
        "name_zh_hk": row["pub_name_zh_hk"] if "pub_name_zh_hk" in row.keys() else row["name_zh_hk"],
        "name_en": row["pub_name_en"] if "pub_name_en" in row.keys() else row["name_en"],
        "name_ja": row["pub_name_ja"] if "pub_name_ja" in row.keys() else row["name_ja"],
        "territory": row["pub_territory"] if "pub_territory" in row.keys() else row["territory"],
        "license_prefix": row["license_prefix"],
        "website_url": row["website_url"],
        "feed_endpoint": row["feed_endpoint"],
        "creator_revenue_share_pct": int(row["creator_revenue_share_pct"]),
    }


def serialize_series_summary(row: sqlite3.Row) -> dict[str, Any]:
    slug = row["slug"]
    avg_rating = row["avg_rating"]
    return {
        "id": int(row["id"]),
        "slug": slug,
        "title_zh_hk": row["title_zh_hk"],
        "title_en": row["title_en"],
        "title_ja": row["title_ja"],
        "author_zh_hk": row["author_zh_hk"],
        "author_en": row["author_en"],
        "author_ja": row["author_ja"],
        "synopsis_zh_hk": row["synopsis_zh_hk"],
        "synopsis_en": row["synopsis_en"],
        "genres_zh_hk": _parse_json_list(row["genres_zh_hk"]),
        "genres_en": _parse_json_list(row["genres_en"]),
        "demographic": row["demographic"],
        "status": row["status"],
        "coiao_class": row["coiao_class"],
        "reading_direction": row["reading_direction"],
        "cover_url": f"/api/catalog/covers/{slug}",
        "cover_safe_url": f"/api/catalog/covers/{slug}?safe=1",
        "license_id": row["license_id"],
        "territory": row["territory"],
        "copyright_notice": row["copyright_notice"],
        "official_license_badge_zh_hk": "正版授權",
        "official_license_badge_en": "Official License",
        "simulpub_day": row["simulpub_day"],
        "simulpub_time_hkt": row["simulpub_time_hkt"],
        "is_trending": bool(row["is_trending"]),
        "is_editor_pick": bool(row["is_editor_pick"]),
        "is_new_release": bool(row["is_new_release"]),
        "popularity_score": int(row["popularity_score"]),
        "publisher": serialize_publisher(row),
        "average_rating": round(float(avg_rating), 2) if avg_rating is not None else 0.0,
        "rating_count": int(row["rating_count"] or 0),
        "chapter_count": int(row["chapter_count"] or 0),
        "free_chapter_count": int(row["free_chapter_count"] or 0),
    }


_SERIES_BASE_SQL = """
SELECT
    s.*,
    p.code AS pub_code,
    p.name_zh_hk AS pub_name_zh_hk,
    p.name_en AS pub_name_en,
    p.name_ja AS pub_name_ja,
    p.territory AS pub_territory,
    p.license_prefix,
    p.website_url,
    p.feed_endpoint,
    p.creator_revenue_share_pct,
    (SELECT AVG(r.score) FROM ratings r WHERE r.series_id = s.id) AS avg_rating,
    (SELECT COUNT(*) FROM ratings r WHERE r.series_id = s.id) AS rating_count,
    (SELECT COUNT(*) FROM chapters c WHERE c.series_id = s.id) AS chapter_count,
    (SELECT COUNT(*) FROM chapters c WHERE c.series_id = s.id AND c.is_free_preview = 1) AS free_chapter_count
FROM series s
JOIN publishers p ON p.id = s.publisher_id
"""


def get_home_feed(*, db_path: Path) -> dict[str, Any]:
    with db_session(db_path) as conn:
        rows = conn.execute(
            _SERIES_BASE_SQL + " ORDER BY s.popularity_score DESC, s.id ASC"
        ).fetchall()

    all_items = [serialize_series_summary(r) for r in rows]
    trending = [s for s in all_items if s["is_trending"]]
    new_releases = [s for s in all_items if s["is_new_release"]]
    editor_picks = [s for s in all_items if s["is_editor_pick"]]

    simulpub_items = [s for s in all_items if s["simulpub_day"]]
    simulpub_items.sort(
        key=lambda s: (SIMULPUB_DAY_ORDER.get(str(s["simulpub_day"]), 99), str(s["simulpub_time_hkt"] or ""))
    )

    return {
        "trending": trending,
        "new_releases": new_releases,
        "simulpub_schedule": simulpub_items,
        "editor_picks": editor_picks,
    }


def list_series(
    *,
    db_path: Path,
    q: str | None = None,
    genre: str | None = None,
    demographic: str | None = None,
    status: str | None = None,
    coiao_class: str | None = None,
    publisher_id: int | None = None,
    sort: str | None = None,
) -> dict[str, Any]:
    conditions: list[str] = []
    params: list[Any] = []

    if demographic:
        conditions.append("UPPER(s.demographic) = UPPER(?)")
        params.append(demographic.strip())
    if status:
        conditions.append("UPPER(s.status) = UPPER(?)")
        params.append(status.strip())
    if coiao_class:
        conditions.append("UPPER(s.coiao_class) = UPPER(?)")
        params.append(coiao_class.strip())
    if publisher_id is not None:
        conditions.append("s.publisher_id = ?")
        params.append(int(publisher_id))

    where_clause = f" WHERE {' AND '.join(conditions)}" if conditions else ""

    sort_key = (sort or "popular").strip().lower()
    order_map = {
        "popular": "s.popularity_score DESC, s.id ASC",
        "newest": "s.is_new_release DESC, s.created_at DESC, s.id DESC",
        "rating": "COALESCE(avg_rating, 0) DESC, rating_count DESC, s.popularity_score DESC",
        "title": "s.title_zh_hk ASC, s.id ASC",
    }
    order_by = order_map.get(sort_key, order_map["popular"])

    with db_session(db_path) as conn:
        rows = conn.execute(_SERIES_BASE_SQL + where_clause + f" ORDER BY {order_by}", params).fetchall()

    items = [serialize_series_summary(r) for r in rows]

    if genre and genre.strip():
        needle = genre.strip().lower()
        items = [
            it
            for it in items
            if any(needle in g.lower() for g in it["genres_zh_hk"] + it["genres_en"])
        ]

    if q and q.strip():
        terms = [t.lower() for t in q.strip().split() if t.strip()]

        def _matches(it: dict[str, Any]) -> bool:
            haystack = " ".join(
                [
                    it["slug"],
                    it["title_zh_hk"],
                    it["title_en"],
                    it["title_ja"],
                    it["author_zh_hk"],
                    it["author_en"],
                    it["author_ja"],
                    it["synopsis_zh_hk"],
                    it["synopsis_en"],
                    " ".join(it["genres_zh_hk"]),
                    " ".join(it["genres_en"]),
                    it["license_id"],
                    it["publisher"]["name_zh_hk"],
                    it["publisher"]["name_en"],
                    it["publisher"]["name_ja"],
                ]
            ).lower()
            return all(term in haystack for term in terms)

        items = [it for it in items if _matches(it)]

    return {
        "items": items,
        "total": len(items),
    }


def get_series_detail(
    *,
    db_path: Path,
    slug: str,
    current_user: dict[str, Any] | None = None,
) -> dict[str, Any]:
    now = utc_now()
    now_iso = now.strftime("%Y-%m-%dT%H:%M:%SZ")
    cutoff_24h_iso = (now - timedelta(hours=24)).strftime("%Y-%m-%dT%H:%M:%SZ")

    with db_session(db_path) as conn:
        row = conn.execute(_SERIES_BASE_SQL + " WHERE s.slug = ?", (slug,)).fetchone()
        if row is None:
            raise CatalogError(
                status_code=404,
                code="SERIES_NOT_FOUND",
                message="Manga series not found.",
                message_zh_hk="找不到該漫畫作品。",
            )

        series_id = int(row["id"])
        series_summary = serialize_series_summary(row)
        publisher = series_summary["publisher"]

        vol_rows = conn.execute(
            "SELECT * FROM volumes WHERE series_id = ? ORDER BY volume_number ASC",
            (series_id,),
        ).fetchall()
        ch_rows = conn.execute(
            "SELECT * FROM chapters WHERE series_id = ? ORDER BY chapter_number ASC",
            (series_id,),
        ).fetchall()

        user_id = int(current_user["id"]) if current_user else None
        unlocked_chapter_ids: set[int] = set()
        unlocked_volume_ids: set[int] = set()
        chapter_sources: dict[int, str] = {}
        has_monthly_pass = False
        is_favorite = False
        user_rating: int | None = None
        rental_ticket_available = False
        progress_map: dict[int, dict[str, Any]] = {}

        if user_id is not None:
            fav = conn.execute(
                "SELECT id FROM favorites WHERE user_id = ? AND series_id = ?",
                (user_id, series_id),
            ).fetchone()
            is_favorite = fav is not None

            rat = conn.execute(
                "SELECT score FROM ratings WHERE user_id = ? AND series_id = ?",
                (user_id, series_id),
            ).fetchone()
            user_rating = int(rat["score"]) if rat is not None else None

            sub = conn.execute(
                """
                SELECT id FROM subscriptions
                WHERE user_id = ? AND status IN ('ACTIVE', 'CANCELING') AND current_period_end > ?
                LIMIT 1
                """,
                (user_id, now_iso),
            ).fetchone()
            has_monthly_pass = sub is not None

            recent_ticket = conn.execute(
                "SELECT id FROM rental_tickets WHERE user_id = ? AND claimed_at > ? LIMIT 1",
                (user_id, cutoff_24h_iso),
            ).fetchone()
            rental_ticket_available = recent_ticket is None

            ent_rows = conn.execute(
                """
                SELECT target_type, target_id, source
                FROM entitlements
                WHERE user_id = ? AND (expires_at IS NULL OR expires_at > ?)
                """,
                (user_id, now_iso),
            ).fetchall()
            for ent in ent_rows:
                if ent["target_type"] == "VOLUME":
                    unlocked_volume_ids.add(int(ent["target_id"]))
                elif ent["target_type"] == "CHAPTER":
                    cid = int(ent["target_id"])
                    unlocked_chapter_ids.add(cid)
                    chapter_sources[cid] = ent["source"]

            active_rentals = conn.execute(
                """
                SELECT chapter_id FROM rental_tickets
                WHERE user_id = ? AND status = 'ACTIVE' AND expires_at > ?
                """,
                (user_id, now_iso),
            ).fetchall()
            for rt in active_rentals:
                cid = int(rt["chapter_id"])
                unlocked_chapter_ids.add(cid)
                chapter_sources.setdefault(cid, "RENTAL_TICKET")

            prog_rows = conn.execute(
                "SELECT chapter_id, last_page, total_pages, completed, updated_at FROM reading_progress WHERE user_id = ? AND series_id = ?",
                (user_id, series_id),
            ).fetchall()
            for pr in prog_rows:
                progress_map[int(pr["chapter_id"])] = {
                    "chapter_id": int(pr["chapter_id"]),
                    "last_page": int(pr["last_page"]),
                    "total_pages": int(pr["total_pages"]),
                    "completed": bool(pr["completed"]),
                    "updated_at": pr["updated_at"],
                }

        chapters_by_volume: dict[int, list[int]] = {}
        chapters: list[dict[str, Any]] = []
        for ch in ch_rows:
            cid = int(ch["id"])
            vid = int(ch["volume_id"]) if ch["volume_id"] is not None else None
            if vid is not None:
                chapters_by_volume.setdefault(vid, []).append(cid)

            is_free = bool(ch["is_free_preview"])
            is_bc = bool(ch["is_back_catalog"])
            unlock_source: str | None = None
            if is_free:
                unlock_source = "FREE_PREVIEW"
            elif cid in chapter_sources:
                unlock_source = chapter_sources[cid]
            elif vid is not None and vid in unlocked_volume_ids:
                unlock_source = "VOLUME_PURCHASE"
            elif is_bc and has_monthly_pass:
                unlock_source = "MONTHLY_PASS"

            unlocked = unlock_source is not None
            if unlocked:
                unlocked_chapter_ids.add(cid)

            chapters.append(
                {
                    "id": cid,
                    "series_id": series_id,
                    "volume_id": vid,
                    "chapter_number": int(ch["chapter_number"]),
                    "title_zh_hk": ch["title_zh_hk"],
                    "title_en": ch["title_en"],
                    "title_ja": ch["title_ja"],
                    "is_free_preview": is_free,
                    "is_back_catalog": is_bc,
                    "wait_for_free_eligible": bool(ch["wait_for_free_eligible"]),
                    "price_coins": int(ch["price_coins"]),
                    "price_hkd_cents": int(ch["price_hkd_cents"]),
                    "page_count": int(ch["page_count"]),
                    "published_at": ch["published_at"],
                    "unlocked": unlocked,
                    "unlock_source": unlock_source,
                    "progress": progress_map.get(cid),
                }
            )

        volumes: list[dict[str, Any]] = []
        for vol in vol_rows:
            vid = int(vol["id"])
            volumes.append(
                {
                    "id": vid,
                    "series_id": series_id,
                    "volume_number": int(vol["volume_number"]),
                    "title_zh_hk": vol["title_zh_hk"],
                    "title_en": vol["title_en"],
                    "isbn_hk": vol["isbn_hk"],
                    "price_coins": int(vol["price_coins"]),
                    "price_hkd_cents": int(vol["price_hkd_cents"]),
                    "is_back_catalog": bool(vol["is_back_catalog"]),
                    "published_at": vol["published_at"],
                    "chapter_ids": chapters_by_volume.get(vid, []),
                    "unlocked": vid in unlocked_volume_ids,
                }
            )

    license_info = {
        "license_id": series_summary["license_id"],
        "territory": series_summary["territory"],
        "copyright_notice": series_summary["copyright_notice"],
        "badge_zh_hk": "正版授權",
        "badge_en": "Official License",
        "publisher_name_zh_hk": publisher["name_zh_hk"],
        "publisher_name_en": publisher["name_en"],
        "publisher_name_ja": publisher["name_ja"],
        "creator_revenue_share_pct": publisher["creator_revenue_share_pct"],
        "feed_endpoint": publisher["feed_endpoint"],
    }

    return {
        "series": series_summary,
        "publisher": publisher,
        "license_info": license_info,
        "volumes": volumes,
        "chapters": chapters,
        "user_entitlements": {
            "is_authenticated": current_user is not None,
            "is_favorite": is_favorite,
            "unlocked_chapter_ids": sorted(unlocked_chapter_ids),
            "unlocked_volume_ids": sorted(unlocked_volume_ids),
            "has_monthly_pass": has_monthly_pass,
            "rental_ticket_available": rental_ticket_available,
            "is_adult_verified": bool(current_user["is_adult_verified"]) if current_user else False,
            "coiao_warning_accepted": bool(current_user["coiao_warning_accepted"]) if current_user else False,
            "reading_progress": list(progress_map.values()),
        },
        "rating_summary": {
            "average_rating": series_summary["average_rating"],
            "rating_count": series_summary["rating_count"],
            "user_rating": user_rating,
        },
    }


def resolve_cover_path(*, db_path: Path, media_dir: Path, slug: str, safe: bool = False) -> Path:
    with db_session(db_path) as conn:
        row = conn.execute(
            "SELECT cover_path, cover_safe_path FROM series WHERE slug = ?",
            (slug,),
        ).fetchone()
        if row is None:
            raise CatalogError(
                status_code=404,
                code="COVER_NOT_FOUND",
                message="Series cover not found.",
                message_zh_hk="找不到作品封面。",
            )
        rel_path = row["cover_safe_path"] if safe else row["cover_path"]

    base = media_dir.resolve()
    candidate = (base / rel_path).resolve()
    if not candidate.is_relative_to(base) or not candidate.is_file():
        raise CatalogError(
            status_code=404,
            code="COVER_NOT_FOUND",
            message="Cover image file is unavailable.",
            message_zh_hk="封面圖片暫時無法載入。",
        )
    return candidate
