"""DRM-Lite Reader service: COIAO Class II gating, entitlement verification, signed URLs, watermarking & 4x4 scrambling."""

from __future__ import annotations

import io
from pathlib import Path
from typing import Any

from PIL import Image

from backend.app.db.connection import db_session, utc_now
from backend.app.media.scramble import scramble_image
from backend.app.media.watermark import apply_watermark
from backend.app.reader.signing import sign_page_url, verify_page_signature

COIAO_STATUTORY_WARNING_ZH_HK = (
    "警告：本物品內容可能令人反感；不可將本物品派發、傳閱、出售、出租、交給或出借予年齡未滿18歲的人士，"
    "或將本物品向該等人士出示、播放或放映。（香港法例第390章《淫褻及不雅物品管制條例》第二類不雅物品）"
)
COIAO_STATUTORY_WARNING_EN = (
    "WARNING: THIS ARTICLE CONTAINS MATERIAL WHICH MAY OFFEND AND MAY NOT BE DISTRIBUTED, CIRCULATED, "
    "SOLD, HIRED, GIVEN, LENT, SHOWN, PLAYED OR PROJECTED TO A PERSON UNDER THE AGE OF 18 YEARS. "
    "(Hong Kong Cap. 390 COIAO Class II Indecent Article)"
)


class ReaderError(Exception):
    """Domain error for reader endpoints."""

    def __init__(
        self,
        status_code: int,
        code: str,
        message: str,
        message_zh_hk: str,
        extra: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.detail: dict[str, Any] = {
            "code": code,
            "message": message,
            "message_zh_hk": message_zh_hk,
        }
        if extra:
            self.detail.update(extra)


def _build_watermark_text(uid: str) -> str:
    today = utc_now().strftime("%Y-%m-%d")
    if uid == "guest":
        return f"MangaHK · GUEST · {today}"
    return f"MangaHK · U#{uid} · {today}"


def get_chapter_manifest(
    *,
    db_path: Path,
    chapter_id: int,
    current_user: dict[str, Any] | None,
    secret_key: str,
    signed_url_ttl_seconds: int = 120,
    coiao_ack: bool = False,
) -> dict[str, Any]:
    now_iso = utc_now().strftime("%Y-%m-%dT%H:%M:%SZ")

    with db_session(db_path) as conn:
        row = conn.execute(
            """
            SELECT c.*, s.slug AS series_slug, s.title_zh_hk AS series_title_zh_hk,
                   s.title_en AS series_title_en, s.title_ja AS series_title_ja,
                   s.coiao_class, s.reading_direction, s.license_id, s.copyright_notice
            FROM chapters c
            JOIN series s ON s.id = c.series_id
            WHERE c.id = ?
            """,
            (chapter_id,),
        ).fetchone()
        if row is None:
            raise ReaderError(
                status_code=404,
                code="CHAPTER_NOT_FOUND",
                message="Chapter not found.",
                message_zh_hk="找不到該章節。",
            )

        # 1. HK COIAO Class II (18+) statutory age gate
        if row["coiao_class"] == "CLASS_II_18":
            is_verified = (
                current_user is not None
                and bool(current_user.get("is_adult_verified"))
                and (bool(current_user.get("coiao_warning_accepted")) or coiao_ack)
            )
            if not is_verified:
                raise ReaderError(
                    status_code=403,
                    code="COIAO_AGE_GATE_REQUIRED",
                    message=COIAO_STATUTORY_WARNING_EN,
                    message_zh_hk=COIAO_STATUTORY_WARNING_ZH_HK,
                    extra={
                        "coiao_class": "CLASS_II_18",
                        "requires_login": current_user is None,
                        "statutory_warning_zh_hk": COIAO_STATUTORY_WARNING_ZH_HK,
                        "statutory_warning_en": COIAO_STATUTORY_WARNING_EN,
                    },
                )

        # 2. Access entitlement check
        is_free_preview = bool(row["is_free_preview"])
        is_back_catalog = bool(row["is_back_catalog"])
        volume_id = int(row["volume_id"]) if row["volume_id"] is not None else None
        entitled = is_free_preview
        unlock_source = "FREE_PREVIEW" if is_free_preview else None

        if not entitled and current_user is not None:
            user_id = int(current_user["id"])

            ch_ent = conn.execute(
                """
                SELECT source FROM entitlements
                WHERE user_id = ? AND target_type = 'CHAPTER' AND target_id = ?
                  AND (expires_at IS NULL OR expires_at > ?)
                LIMIT 1
                """,
                (user_id, chapter_id, now_iso),
            ).fetchone()
            if ch_ent is not None:
                entitled = True
                unlock_source = ch_ent["source"]

            if not entitled and volume_id is not None:
                vol_ent = conn.execute(
                    """
                    SELECT source FROM entitlements
                    WHERE user_id = ? AND target_type = 'VOLUME' AND target_id = ?
                      AND (expires_at IS NULL OR expires_at > ?)
                    LIMIT 1
                    """,
                    (user_id, volume_id, now_iso),
                ).fetchone()
                if vol_ent is not None:
                    entitled = True
                    unlock_source = "VOLUME_PURCHASE"

            if not entitled and is_back_catalog:
                sub = conn.execute(
                    """
                    SELECT id FROM subscriptions
                    WHERE user_id = ? AND status IN ('ACTIVE', 'CANCELING') AND current_period_end > ?
                    LIMIT 1
                    """,
                    (user_id, now_iso),
                ).fetchone()
                if sub is not None:
                    entitled = True
                    unlock_source = "MONTHLY_PASS"

            if not entitled:
                rt = conn.execute(
                    """
                    SELECT id FROM rental_tickets
                    WHERE user_id = ? AND chapter_id = ? AND status = 'ACTIVE' AND expires_at > ?
                    LIMIT 1
                    """,
                    (user_id, chapter_id, now_iso),
                ).fetchone()
                if rt is not None:
                    entitled = True
                    unlock_source = "RENTAL_TICKET"

        if not entitled:
            raise ReaderError(
                status_code=402,
                code="ENTITLEMENT_REQUIRED",
                message="Please unlock this chapter with coins, a Wait-for-Free ticket, a Volume purchase, or Monthly Pass.",
                message_zh_hk="請使用漫幣、每日免費租借券、購買單行本或月費暢讀通行證解鎖本章節。",
                extra={
                    "chapter_id": chapter_id,
                    "volume_id": volume_id,
                    "price_coins": int(row["price_coins"]),
                    "price_hkd_cents": int(row["price_hkd_cents"]),
                    "wait_for_free_eligible": bool(row["wait_for_free_eligible"]),
                    "is_back_catalog": is_back_catalog,
                },
            )

        # 3. Prev / Next chapters in same series
        series_id = int(row["series_id"])
        ch_num = int(row["chapter_number"])
        prev_row = conn.execute(
            "SELECT id FROM chapters WHERE series_id = ? AND chapter_number < ? ORDER BY chapter_number DESC LIMIT 1",
            (series_id, ch_num),
        ).fetchone()
        next_row = conn.execute(
            "SELECT id FROM chapters WHERE series_id = ? AND chapter_number > ? ORDER BY chapter_number ASC LIMIT 1",
            (series_id, ch_num),
        ).fetchone()

        page_rows = conn.execute(
            "SELECT * FROM pages WHERE chapter_id = ? ORDER BY page_number ASC",
            (chapter_id,),
        ).fetchall()

    uid_str = str(current_user["id"]) if current_user is not None else "guest"
    watermark_text = _build_watermark_text(uid_str)

    pages: list[dict[str, Any]] = []
    for p in page_rows:
        pid = int(p["id"])
        signed_url, _, _ = sign_page_url(
            page_id=pid,
            uid=uid_str,
            secret_key=secret_key,
            ttl_seconds=signed_url_ttl_seconds,
        )
        pages.append(
            {
                "page_id": pid,
                "page_number": int(p["page_number"]),
                "width": int(p["width"]),
                "height": int(p["height"]),
                "is_spread": bool(p["is_spread"]),
                "scramble_seed": int(p["scramble_seed"]),
                "signed_url": signed_url,
            }
        )

    return {
        "chapter": {
            "id": chapter_id,
            "series_id": series_id,
            "series_slug": row["series_slug"],
            "series_title_zh_hk": row["series_title_zh_hk"],
            "series_title_en": row["series_title_en"],
            "series_title_ja": row["series_title_ja"],
            "coiao_class": row["coiao_class"],
            "license_id": row["license_id"],
            "copyright_notice": row["copyright_notice"],
            "chapter_number": ch_num,
            "title_zh_hk": row["title_zh_hk"],
            "title_en": row["title_en"],
            "title_ja": row["title_ja"],
            "reading_direction": row["reading_direction"],
            "page_count": len(pages),
            "unlock_source": unlock_source,
            "next_chapter_id": int(next_row["id"]) if next_row is not None else None,
            "prev_chapter_id": int(prev_row["id"]) if prev_row is not None else None,
        },
        "watermark_text": watermark_text,
        "tile_grid": 4,
        "pages": pages,
    }


def render_protected_page(
    *,
    db_path: Path,
    media_dir: Path,
    page_id: int,
    exp: str | None,
    sig: str | None,
    uid: str | None,
    current_user: dict[str, Any] | None,
    secret_key: str,
) -> bytes:
    valid, reason = verify_page_signature(
        page_id=page_id,
        exp=exp,
        sig=sig,
        uid=uid,
        secret_key=secret_key,
    )
    if not valid:
        raise ReaderError(
            status_code=403,
            code=reason,
            message="Signed page URL is invalid or expired.",
            message_zh_hk="頁面簽名連結無效或已過期，請重新載入章節。",
        )

    assert uid is not None
    if uid != "guest":
        if current_user is None or str(current_user["id"]) != str(uid):
            raise ReaderError(
                status_code=403,
                code="SIGNED_URL_USER_MISMATCH",
                message="This signed page URL belongs to a different user session.",
                message_zh_hk="此頁面簽名連結與目前登入帳戶不符。",
            )

    with db_session(db_path) as conn:
        page_row = conn.execute(
            "SELECT id, file_path, scramble_seed FROM pages WHERE id = ?",
            (page_id,),
        ).fetchone()
        if page_row is None:
            raise ReaderError(
                status_code=404,
                code="PAGE_NOT_FOUND",
                message="Manga page not found.",
                message_zh_hk="找不到該漫畫頁面。",
            )

    base = media_dir.resolve()
    candidate = (base / page_row["file_path"]).resolve()
    if not candidate.is_relative_to(base) or not candidate.is_file():
        raise ReaderError(
            status_code=404,
            code="PAGE_FILE_MISSING",
            message="Protected page file is unavailable.",
            message_zh_hk="漫畫頁面檔案暫時無法載入。",
        )

    watermark_text = _build_watermark_text(uid)
    with Image.open(candidate) as raw_img:
        watermarked = apply_watermark(raw_img.convert("RGB"), watermark_text)
        scrambled = scramble_image(watermarked, seed=int(page_row["scramble_seed"]), grid=4)
        buf = io.BytesIO()
        scrambled.save(buf, format="PNG", optimize=False)
        return buf.getvalue()
