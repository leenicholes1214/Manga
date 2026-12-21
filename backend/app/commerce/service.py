"""Hybrid monetization service: HKD coin packs, wallet ledger, checkout, chapter/volume unlocks, Monthly Pass & Wait-for-Free."""

from __future__ import annotations

import json
import secrets
from datetime import timedelta
from pathlib import Path
from typing import Any

from backend.app.commerce.providers import (
    ALL_HK_PAYMENT_METHODS,
    RECURRING_PAYMENT_METHOD_CODES,
    SUPPORTED_PAYMENT_METHOD_CODES,
    get_payment_provider,
)
from backend.app.db.connection import db_session, utc_now, utc_now_iso

COIN_PACKS: tuple[dict[str, Any], ...] = (
    {
        "id": "pack_hk28",
        "name_zh_hk": "輕量漫幣包（280 漫幣）",
        "name_en": "Starter Pack (280 Coins)",
        "price_hkd_cents": 2800,
        "price_hkd": 28.0,
        "base_coins": 280,
        "bonus_coins": 0,
        "total_coins": 280,
        "popular": False,
    },
    {
        "id": "pack_hk68",
        "name_zh_hk": "人氣漫幣包（720 漫幣）",
        "name_en": "Popular Pack (720 Coins)",
        "price_hkd_cents": 6800,
        "price_hkd": 68.0,
        "base_coins": 680,
        "bonus_coins": 40,
        "total_coins": 720,
        "popular": True,
    },
    {
        "id": "pack_hk128",
        "name_zh_hk": "超值漫幣包（1,400 漫幣）",
        "name_en": "Value Pack (1,400 Coins)",
        "price_hkd_cents": 12800,
        "price_hkd": 128.0,
        "base_coins": 1280,
        "bonus_coins": 120,
        "total_coins": 1400,
        "popular": False,
    },
    {
        "id": "pack_hk288",
        "name_zh_hk": "收藏家漫幣包（3,300 漫幣）",
        "name_en": "Collector Pack (3,300 Coins)",
        "price_hkd_cents": 28800,
        "price_hkd": 288.0,
        "base_coins": 2880,
        "bonus_coins": 420,
        "total_coins": 3300,
        "popular": False,
    },
)

COIN_PACKS_BY_ID: dict[str, dict[str, Any]] = {p["id"]: p for p in COIN_PACKS}

MONTHLY_PASS_PLAN: dict[str, Any] = {
    "id": "MONTHLY_PASS_HK",
    "plan_code": "MONTHLY_PASS_HK",
    "name_zh_hk": "漫港月費暢讀通行證",
    "name_en": "MangaHK Monthly Back-Catalog Pass",
    "description_zh_hk": "每月 HK$58 暢讀全站所有「過期精選 / 單行本回顧」章節（最新連載仍需單話解鎖或購買新卷）。僅支援信用卡、AlipayHK 或轉數快 eDDA 自動轉賬。",
    "description_en": "HK$58/month for unlimited reading of all Back-Catalog chapters across the platform (brand-new simulpub releases remain coin/volume unlock). Requires Card, AlipayHK, or FPS eDDA.",
    "price_hkd_cents": 5800,
    "price_hkd": 58.0,
    "billing_period_days": 30,
    "supported_payment_methods": sorted(RECURRING_PAYMENT_METHOD_CODES),
}


class CommerceError(Exception):
    """Domain error for commerce endpoints."""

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


def get_packages() -> dict[str, Any]:
    return {
        "coin_packs": list(COIN_PACKS),
        "monthly_pass": dict(MONTHLY_PASS_PLAN),
        "payment_methods": list(ALL_HK_PAYMENT_METHODS),
        "currency": "HKD",
    }


def _serialize_order(row: Any) -> dict[str, Any]:
    try:
        instructions = json.loads(row["payment_instructions_json"] or "{}")
    except (ValueError, TypeError):
        instructions = {}
    return {
        "id": int(row["id"]),
        "order_no": row["order_no"],
        "item_type": row["item_type"],
        "item_id": row["item_id"],
        "item_title_zh_hk": row["item_title_zh_hk"],
        "item_title_en": row["item_title_en"],
        "amount_hkd_cents": int(row["amount_hkd_cents"]),
        "amount_hkd": round(int(row["amount_hkd_cents"]) / 100.0, 2),
        "currency": row["currency"],
        "payment_method": row["payment_method"],
        "provider": row["provider"],
        "status": row["status"],
        "idempotency_key": row["idempotency_key"],
        "creator_share_hkd_cents": int(row["creator_share_hkd_cents"]),
        "creator_share_hkd": round(int(row["creator_share_hkd_cents"]) / 100.0, 2),
        "payment_instructions": instructions,
        "paid_at": row["paid_at"],
        "created_at": row["created_at"],
    }


def _serialize_subscription(row: Any | None) -> dict[str, Any] | None:
    if row is None:
        return None
    return {
        "id": int(row["id"]),
        "plan_code": row["plan_code"],
        "status": row["status"],
        "payment_method": row["payment_method"],
        "price_hkd_cents": int(row["price_hkd_cents"]),
        "price_hkd": round(int(row["price_hkd_cents"]) / 100.0, 2),
        "started_at": row["started_at"],
        "current_period_end": row["current_period_end"],
        "cancel_at_period_end": bool(row["cancel_at_period_end"]),
        "canceled_at": row["canceled_at"],
    }


def get_wallet_summary(*, db_path: Path, user_id: int) -> dict[str, Any]:
    now = utc_now()
    now_iso = now.strftime("%Y-%m-%dT%H:%M:%SZ")
    cutoff_24h_iso = (now - timedelta(hours=24)).strftime("%Y-%m-%dT%H:%M:%SZ")

    with db_session(db_path) as conn:
        w = conn.execute("SELECT balance_coins FROM coin_wallets WHERE user_id = ?", (user_id,)).fetchone()
        balance_coins = int(w["balance_coins"]) if w is not None else 0

        tx_rows = conn.execute(
            """
            SELECT id, delta_coins, balance_after, tx_type, reference_type, reference_id,
                   description_zh_hk, description_en, created_at
            FROM coin_transactions
            WHERE user_id = ?
            ORDER BY id DESC
            LIMIT 50
            """,
            (user_id,),
        ).fetchall()
        transactions = [
            {
                "id": int(r["id"]),
                "delta_coins": int(r["delta_coins"]),
                "balance_after": int(r["balance_after"]),
                "tx_type": r["tx_type"],
                "reference_type": r["reference_type"],
                "reference_id": r["reference_id"],
                "description_zh_hk": r["description_zh_hk"],
                "description_en": r["description_en"],
                "created_at": r["created_at"],
            }
            for r in tx_rows
        ]

        sub_row = conn.execute(
            """
            SELECT * FROM subscriptions
            WHERE user_id = ? AND status IN ('ACTIVE', 'CANCELING') AND current_period_end > ?
            ORDER BY current_period_end DESC
            LIMIT 1
            """,
            (user_id, now_iso),
        ).fetchone()

        recent_ticket = conn.execute(
            """
            SELECT id, chapter_id, claimed_at, expires_at
            FROM rental_tickets
            WHERE user_id = ? AND claimed_at > ?
            ORDER BY claimed_at DESC
            LIMIT 1
            """,
            (user_id, cutoff_24h_iso),
        ).fetchone()

        active_rentals = conn.execute(
            """
            SELECT rt.id, rt.chapter_id, rt.claimed_at, rt.expires_at,
                   c.chapter_number, c.title_zh_hk, c.title_en, s.slug AS series_slug
            FROM rental_tickets rt
            JOIN chapters c ON c.id = rt.chapter_id
            JOIN series s ON s.id = c.series_id
            WHERE rt.user_id = ? AND rt.status = 'ACTIVE' AND rt.expires_at > ?
            ORDER BY rt.expires_at DESC
            """,
            (user_id, now_iso),
        ).fetchall()

    return {
        "balance_coins": balance_coins,
        "transactions": transactions,
        "subscription": _serialize_subscription(sub_row),
        "rental_ticket": {
            "available": recent_ticket is None,
            "last_claimed_at": recent_ticket["claimed_at"] if recent_ticket else None,
            "active_rentals": [
                {
                    "id": int(r["id"]),
                    "chapter_id": int(r["chapter_id"]),
                    "series_slug": r["series_slug"],
                    "chapter_number": int(r["chapter_number"]),
                    "title_zh_hk": r["title_zh_hk"],
                    "title_en": r["title_en"],
                    "claimed_at": r["claimed_at"],
                    "expires_at": r["expires_at"],
                }
                for r in active_rentals
            ],
        },
    }


def process_checkout(
    *,
    db_path: Path,
    user_id: int,
    item_type: str,
    item_id: str | int,
    payment_method: str,
    idempotency_key: str | None = None,
    simulate_outcome: str = "SUCCESS",
) -> dict[str, Any]:
    norm_type = (item_type or "").strip().upper()
    norm_method = (payment_method or "").strip().lower()
    norm_item_id = str(item_id).strip()
    clean_idem = (idempotency_key or "").strip()[:120] or None

    if norm_type not in {"COIN_PACK", "VOLUME", "CHAPTER", "MONTHLY_PASS"}:
        raise CommerceError(
            status_code=400,
            code="INVALID_ITEM_TYPE",
            message="Unsupported checkout item_type.",
            message_zh_hk="不支援的購買項目類型。",
        )

    if norm_method not in SUPPORTED_PAYMENT_METHOD_CODES:
        raise CommerceError(
            status_code=400,
            code="INVALID_PAYMENT_METHOD",
            message=f"Unsupported HK payment method: {norm_method}",
            message_zh_hk=f"不支援的香港付款方式：{norm_method}",
        )

    if norm_type == "MONTHLY_PASS" and norm_method not in RECURRING_PAYMENT_METHOD_CODES:
        raise CommerceError(
            status_code=400,
            code="RECURRING_NOT_SUPPORTED",
            message=(
                f"Payment method '{norm_method}' only supports one-time HKD payments and cannot be used for "
                "recurring Monthly Pass subscriptions. Please use Card, AlipayHK, or FPS eDDA."
            ),
            message_zh_hk=(
                f"付款方式「{norm_method}」僅支援單次港幣付款，無法用於自動續期月費暢讀通行證。"
                "請改用信用卡、AlipayHK 或轉數快 eDDA，或改為購買漫幣 / 單行本。"
            ),
            extra={"payment_method": norm_method, "supported_recurring": sorted(RECURRING_PAYMENT_METHOD_CODES)},
        )

    provider = get_payment_provider()
    now = utc_now()
    now_iso = now.strftime("%Y-%m-%dT%H:%M:%SZ")

    with db_session(db_path, immediate=True) as conn:
        # 1. Idempotency check
        if clean_idem:
            existing_order = conn.execute(
                "SELECT * FROM orders WHERE idempotency_key = ?",
                (clean_idem,),
            ).fetchone()
            if existing_order is not None:
                if int(existing_order["user_id"]) != user_id:
                    raise CommerceError(
                        status_code=409,
                        code="IDEMPOTENCY_CONFLICT",
                        message="Idempotency key already used by another account.",
                        message_zh_hk="重複的交易識別碼衝突。",
                    )
                order_dict = _serialize_order(existing_order)
                w = conn.execute("SELECT balance_coins FROM coin_wallets WHERE user_id = ?", (user_id,)).fetchone()
                sub_row = conn.execute(
                    "SELECT * FROM subscriptions WHERE user_id = ? AND status IN ('ACTIVE', 'CANCELING') AND current_period_end > ? ORDER BY current_period_end DESC LIMIT 1",
                    (user_id, now_iso),
                ).fetchone()
                return {
                    "order": order_dict,
                    "payment_instructions": order_dict["payment_instructions"],
                    "fulfilled": order_dict["status"] == "PAID",
                    "idempotent_replay": True,
                    "wallet_balance_coins": int(w["balance_coins"]) if w else 0,
                    "subscription": _serialize_subscription(sub_row),
                }

        # 2. Resolve item & price
        amount_hkd_cents = 0
        title_zh_hk = ""
        title_en = ""
        creator_share_pct = 70
        coins_to_credit = 0
        target_int_id: int | None = None

        if norm_type == "COIN_PACK":
            pack = COIN_PACKS_BY_ID.get(norm_item_id)
            if pack is None:
                raise CommerceError(
                    status_code=404,
                    code="COIN_PACK_NOT_FOUND",
                    message="Coin pack not found.",
                    message_zh_hk="找不到該漫幣禮包。",
                )
            amount_hkd_cents = int(pack["price_hkd_cents"])
            title_zh_hk = pack["name_zh_hk"]
            title_en = pack["name_en"]
            coins_to_credit = int(pack["total_coins"])
            creator_share_pct = 70
        elif norm_type == "MONTHLY_PASS":
            amount_hkd_cents = int(MONTHLY_PASS_PLAN["price_hkd_cents"])
            title_zh_hk = MONTHLY_PASS_PLAN["name_zh_hk"]
            title_en = MONTHLY_PASS_PLAN["name_en"]
            norm_item_id = MONTHLY_PASS_PLAN["plan_code"]
            creator_share_pct = 70
        elif norm_type == "VOLUME":
            try:
                target_int_id = int(norm_item_id)
            except ValueError as exc:
                raise CommerceError(
                    status_code=400,
                    code="INVALID_ITEM_ID",
                    message="Volume ID must be an integer.",
                    message_zh_hk="單行本編號無效。",
                ) from exc
            vol = conn.execute(
                """
                SELECT v.*, p.creator_revenue_share_pct
                FROM volumes v
                JOIN series s ON s.id = v.series_id
                JOIN publishers p ON p.id = s.publisher_id
                WHERE v.id = ?
                """,
                (target_int_id,),
            ).fetchone()
            if vol is None:
                raise CommerceError(
                    status_code=404,
                    code="VOLUME_NOT_FOUND",
                    message="Volume not found.",
                    message_zh_hk="找不到該單行本。",
                )
            amount_hkd_cents = int(vol["price_hkd_cents"])
            title_zh_hk = vol["title_zh_hk"]
            title_en = vol["title_en"]
            creator_share_pct = int(vol["creator_revenue_share_pct"])
        else:  # CHAPTER
            try:
                target_int_id = int(norm_item_id)
            except ValueError as exc:
                raise CommerceError(
                    status_code=400,
                    code="INVALID_ITEM_ID",
                    message="Chapter ID must be an integer.",
                    message_zh_hk="章節編號無效。",
                ) from exc
            ch = conn.execute(
                """
                SELECT c.*, p.creator_revenue_share_pct
                FROM chapters c
                JOIN series s ON s.id = c.series_id
                JOIN publishers p ON p.id = s.publisher_id
                WHERE c.id = ?
                """,
                (target_int_id,),
            ).fetchone()
            if ch is None:
                raise CommerceError(
                    status_code=404,
                    code="CHAPTER_NOT_FOUND",
                    message="Chapter not found.",
                    message_zh_hk="找不到該章節。",
                )
            amount_hkd_cents = int(ch["price_hkd_cents"])
            title_zh_hk = ch["title_zh_hk"]
            title_en = ch["title_en"]
            creator_share_pct = int(ch["creator_revenue_share_pct"])

        creator_share_cents = (amount_hkd_cents * creator_share_pct) // 100
        order_no = f"MHK{now.strftime('%Y%m%d%H%M%S')}{secrets.token_hex(3).upper()}"

        exec_result = provider.execute_payment(
            order_no=order_no,
            amount_hkd_cents=amount_hkd_cents,
            payment_method=norm_method,
            item_title_zh_hk=title_zh_hk,
            item_title_en=title_en,
            simulate_outcome=simulate_outcome,
        )

        paid_at = now_iso if exec_result.status == "PAID" else None
        cur = conn.execute(
            """
            INSERT INTO orders (
                order_no, user_id, item_type, item_id, item_title_zh_hk, item_title_en,
                amount_hkd_cents, currency, payment_method, provider, status,
                idempotency_key, payment_instructions_json, creator_share_hkd_cents,
                paid_at, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, 'HKD', ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                order_no,
                user_id,
                norm_type,
                norm_item_id,
                title_zh_hk,
                title_en,
                amount_hkd_cents,
                norm_method,
                exec_result.provider,
                exec_result.status,
                clean_idem,
                json.dumps(exec_result.payment_instructions, ensure_ascii=False),
                creator_share_cents if exec_result.status == "PAID" else 0,
                paid_at,
                now_iso,
                now_iso,
            ),
        )
        order_id = int(cur.lastrowid)

        conn.execute(
            """
            INSERT INTO payment_events (
                order_id, event_type, provider, external_event_id, payload_json, processed_at, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                order_id,
                "payment.succeeded" if exec_result.status == "PAID" else "payment.failed",
                exec_result.provider,
                exec_result.external_event_id,
                json.dumps(exec_result.payment_instructions, ensure_ascii=False),
                now_iso,
                now_iso,
            ),
        )

        fulfilled = exec_result.status == "PAID"

        # 3. Fulfill item if PAID
        if fulfilled:
            if norm_type == "COIN_PACK":
                conn.execute(
                    "INSERT OR IGNORE INTO coin_wallets (user_id, balance_coins, updated_at) VALUES (?, 0, ?)",
                    (user_id, now_iso),
                )
                w_row = conn.execute("SELECT balance_coins FROM coin_wallets WHERE user_id = ?", (user_id,)).fetchone()
                new_balance = int(w_row["balance_coins"]) + coins_to_credit
                conn.execute(
                    "UPDATE coin_wallets SET balance_coins = ?, updated_at = ? WHERE user_id = ?",
                    (new_balance, now_iso, user_id),
                )
                conn.execute(
                    """
                    INSERT INTO coin_transactions (
                        user_id, delta_coins, balance_after, tx_type,
                        reference_type, reference_id, description_zh_hk, description_en, created_at
                    ) VALUES (?, ?, ?, 'TOPUP', 'ORDER', ?, ?, ?, ?)
                    """,
                    (user_id, coins_to_credit, new_balance, order_no, title_zh_hk, title_en, now_iso),
                )
            elif norm_type == "CHAPTER" and target_int_id is not None:
                exists_ent = conn.execute(
                    "SELECT id FROM entitlements WHERE user_id = ? AND target_type = 'CHAPTER' AND target_id = ? AND expires_at IS NULL",
                    (user_id, target_int_id),
                ).fetchone()
                if exists_ent is None:
                    conn.execute(
                        """
                        INSERT INTO entitlements (user_id, target_type, target_id, source, order_id, granted_at, expires_at)
                        VALUES (?, 'CHAPTER', ?, 'PURCHASE_DIRECT', ?, ?, NULL)
                        """,
                        (user_id, target_int_id, order_id, now_iso),
                    )
            elif norm_type == "VOLUME" and target_int_id is not None:
                exists_ent = conn.execute(
                    "SELECT id FROM entitlements WHERE user_id = ? AND target_type = 'VOLUME' AND target_id = ? AND expires_at IS NULL",
                    (user_id, target_int_id),
                ).fetchone()
                if exists_ent is None:
                    conn.execute(
                        """
                        INSERT INTO entitlements (user_id, target_type, target_id, source, order_id, granted_at, expires_at)
                        VALUES (?, 'VOLUME', ?, 'PURCHASE_DIRECT', ?, ?, NULL)
                        """,
                        (user_id, target_int_id, order_id, now_iso),
                    )
            elif norm_type == "MONTHLY_PASS":
                period_end = (now + timedelta(days=30)).strftime("%Y-%m-%dT%H:%M:%SZ")
                active_sub = conn.execute(
                    "SELECT id FROM subscriptions WHERE user_id = ? AND status IN ('ACTIVE', 'CANCELING') AND current_period_end > ?",
                    (user_id, now_iso),
                ).fetchone()
                if active_sub is not None:
                    conn.execute(
                        """
                        UPDATE subscriptions
                        SET status = 'ACTIVE', payment_method = ?, current_period_end = ?,
                            cancel_at_period_end = 0, canceled_at = NULL, updated_at = ?
                        WHERE id = ?
                        """,
                        (norm_method, period_end, now_iso, int(active_sub["id"])),
                    )
                else:
                    conn.execute(
                        """
                        INSERT INTO subscriptions (
                            user_id, plan_code, status, payment_method, price_hkd_cents,
                            started_at, current_period_end, cancel_at_period_end, created_at, updated_at
                        ) VALUES (?, ?, 'ACTIVE', ?, ?, ?, ?, 0, ?, ?)
                        """,
                        (
                            user_id,
                            MONTHLY_PASS_PLAN["plan_code"],
                            norm_method,
                            amount_hkd_cents,
                            now_iso,
                            period_end,
                            now_iso,
                            now_iso,
                        ),
                    )

        order_row = conn.execute("SELECT * FROM orders WHERE id = ?", (order_id,)).fetchone()
        w_after = conn.execute("SELECT balance_coins FROM coin_wallets WHERE user_id = ?", (user_id,)).fetchone()
        sub_after = conn.execute(
            "SELECT * FROM subscriptions WHERE user_id = ? AND status IN ('ACTIVE', 'CANCELING') AND current_period_end > ? ORDER BY current_period_end DESC LIMIT 1",
            (user_id, now_iso),
        ).fetchone()

    order_dict = _serialize_order(order_row)
    return {
        "order": order_dict,
        "payment_instructions": exec_result.payment_instructions,
        "fulfilled": fulfilled,
        "idempotent_replay": False,
        "wallet_balance_coins": int(w_after["balance_coins"]) if w_after else 0,
        "subscription": _serialize_subscription(sub_after),
    }


def unlock_content(
    *,
    db_path: Path,
    user_id: int,
    target_type: str,
    target_id: int,
    method: str,
) -> dict[str, Any]:
    norm_type = (target_type or "").strip().upper()
    norm_method = (method or "").strip().upper()

    if norm_type not in {"CHAPTER", "VOLUME"}:
        raise CommerceError(
            status_code=400,
            code="INVALID_TARGET_TYPE",
            message="target_type must be CHAPTER or VOLUME.",
            message_zh_hk="解鎖目標類型必須為 CHAPTER 或 VOLUME。",
        )
    if norm_method not in {"COINS", "RENTAL_TICKET"}:
        raise CommerceError(
            status_code=400,
            code="INVALID_UNLOCK_METHOD",
            message="method must be COINS or RENTAL_TICKET.",
            message_zh_hk="解鎖方式必須為 COINS 或 RENTAL_TICKET。",
        )

    now = utc_now()
    now_iso = now.strftime("%Y-%m-%dT%H:%M:%SZ")
    cutoff_24h_iso = (now - timedelta(hours=24)).strftime("%Y-%m-%dT%H:%M:%SZ")

    with db_session(db_path, immediate=True) as conn:
        if norm_method == "RENTAL_TICKET":
            if norm_type != "CHAPTER":
                raise CommerceError(
                    status_code=400,
                    code="RENTAL_CHAPTER_ONLY",
                    message="Wait-for-Free rental tickets can only be used on eligible chapters.",
                    message_zh_hk="每日免費租借券只適用於合資格章節，不可用於整卷單行本。",
                )
            ch = conn.execute("SELECT * FROM chapters WHERE id = ?", (target_id,)).fetchone()
            if ch is None:
                raise CommerceError(
                    status_code=404,
                    code="CHAPTER_NOT_FOUND",
                    message="Chapter not found.",
                    message_zh_hk="找不到該章節。",
                )
            if not bool(ch["wait_for_free_eligible"]):
                raise CommerceError(
                    status_code=400,
                    code="RENTAL_NOT_ELIGIBLE",
                    message="This chapter is not eligible for Wait-for-Free rental tickets (e.g. brand-new simulpub release).",
                    message_zh_hk="本章節（例如最新日本同步連載話數）不適用每日免費租借券，請使用漫幣解鎖。",
                )

            recent = conn.execute(
                "SELECT id, claimed_at FROM rental_tickets WHERE user_id = ? AND claimed_at > ? LIMIT 1",
                (user_id, cutoff_24h_iso),
            ).fetchone()
            if recent is not None:
                raise CommerceError(
                    status_code=429,
                    code="RENTAL_TICKET_COOLDOWN",
                    message="You have already used your daily Wait-for-Free rental ticket within the last 24 hours.",
                    message_zh_hk="您於過去 24 小時內已使用每日免費租借券，請等待冷卻時間完結或使用漫幣解鎖。",
                )

            expires_at = (now + timedelta(hours=24)).strftime("%Y-%m-%dT%H:%M:%SZ")
            conn.execute(
                """
                INSERT INTO rental_tickets (user_id, chapter_id, claimed_at, expires_at, status)
                VALUES (?, ?, ?, ?, 'ACTIVE')
                """,
                (user_id, target_id, now_iso, expires_at),
            )
            return {
                "ok": True,
                "unlocked": True,
                "method": "RENTAL_TICKET",
                "target_type": "CHAPTER",
                "target_id": target_id,
                "expires_at": expires_at,
                "coins_spent": 0,
            }

        # method == "COINS"
        if norm_type == "CHAPTER":
            row = conn.execute("SELECT * FROM chapters WHERE id = ?", (target_id,)).fetchone()
            if row is None:
                raise CommerceError(
                    status_code=404,
                    code="CHAPTER_NOT_FOUND",
                    message="Chapter not found.",
                    message_zh_hk="找不到該章節。",
                )
            price_coins = int(row["price_coins"])
            desc_zh = f"漫幣解鎖章節：{row['title_zh_hk']}"
            desc_en = f"Coin unlock chapter: {row['title_en']}"
            tx_type = "SPEND_CHAPTER"
        else:
            row = conn.execute("SELECT * FROM volumes WHERE id = ?", (target_id,)).fetchone()
            if row is None:
                raise CommerceError(
                    status_code=404,
                    code="VOLUME_NOT_FOUND",
                    message="Volume not found.",
                    message_zh_hk="找不到該單行本。",
                )
            price_coins = int(row["price_coins"])
            desc_zh = f"漫幣購買單行本：{row['title_zh_hk']}"
            desc_en = f"Coin purchase volume: {row['title_en']}"
            tx_type = "SPEND_VOLUME"

        existing_ent = conn.execute(
            "SELECT id FROM entitlements WHERE user_id = ? AND target_type = ? AND target_id = ? AND expires_at IS NULL",
            (user_id, norm_type, target_id),
        ).fetchone()
        conn.execute(
            "INSERT OR IGNORE INTO coin_wallets (user_id, balance_coins, updated_at) VALUES (?, 0, ?)",
            (user_id, now_iso),
        )
        w = conn.execute("SELECT balance_coins FROM coin_wallets WHERE user_id = ?", (user_id,)).fetchone()
        current_balance = int(w["balance_coins"])

        if existing_ent is not None:
            return {
                "ok": True,
                "unlocked": True,
                "already_owned": True,
                "method": "COINS",
                "target_type": norm_type,
                "target_id": target_id,
                "coins_spent": 0,
                "balance_coins": current_balance,
            }

        if current_balance < price_coins:
            raise CommerceError(
                status_code=402,
                code="INSUFFICIENT_COINS",
                message=f"Insufficient coins. Required {price_coins}, available {current_balance}.",
                message_zh_hk=f"漫幣餘額不足（需要 {price_coins} 漫幣，目前只有 {current_balance} 漫幣），請先充值。",
                extra={"required_coins": price_coins, "balance_coins": current_balance},
            )

        new_balance = current_balance - price_coins
        conn.execute(
            "UPDATE coin_wallets SET balance_coins = ?, updated_at = ? WHERE user_id = ?",
            (new_balance, now_iso, user_id),
        )
        conn.execute(
            """
            INSERT INTO coin_transactions (
                user_id, delta_coins, balance_after, tx_type,
                reference_type, reference_id, description_zh_hk, description_en, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (user_id, -price_coins, new_balance, tx_type, norm_type, str(target_id), desc_zh, desc_en, now_iso),
        )
        conn.execute(
            """
            INSERT INTO entitlements (user_id, target_type, target_id, source, order_id, granted_at, expires_at)
            VALUES (?, ?, ?, 'PURCHASE_COINS', NULL, ?, NULL)
            """,
            (user_id, norm_type, target_id, now_iso),
        )

    return {
        "ok": True,
        "unlocked": True,
        "already_owned": False,
        "method": "COINS",
        "target_type": norm_type,
        "target_id": target_id,
        "coins_spent": price_coins,
        "balance_coins": new_balance,
    }


def cancel_subscription(*, db_path: Path, user_id: int) -> dict[str, Any]:
    now_iso = utc_now_iso()
    with db_session(db_path, immediate=True) as conn:
        sub = conn.execute(
            """
            SELECT * FROM subscriptions
            WHERE user_id = ? AND status IN ('ACTIVE', 'CANCELING') AND current_period_end > ?
            ORDER BY current_period_end DESC
            LIMIT 1
            """,
            (user_id, now_iso),
        ).fetchone()
        if sub is None:
            raise CommerceError(
                status_code=404,
                code="SUBSCRIPTION_NOT_FOUND",
                message="No active Monthly Pass subscription found.",
                message_zh_hk="目前沒有生效中的月費暢讀通行證。",
            )
        conn.execute(
            """
            UPDATE subscriptions
            SET status = 'CANCELING', cancel_at_period_end = 1, canceled_at = ?, updated_at = ?
            WHERE id = ?
            """,
            (now_iso, now_iso, int(sub["id"])),
        )
        updated = conn.execute("SELECT * FROM subscriptions WHERE id = ?", (int(sub["id"]),)).fetchone()

    return {
        "ok": True,
        "subscription": _serialize_subscription(updated),
    }


def list_orders(*, db_path: Path, user_id: int) -> dict[str, Any]:
    with db_session(db_path) as conn:
        rows = conn.execute(
            "SELECT * FROM orders WHERE user_id = ? ORDER BY created_at DESC, id DESC",
            (user_id,),
        ).fetchall()
    orders = [_serialize_order(r) for r in rows]
    paid = [o for o in orders if o["status"] == "PAID"]
    total_spent_cents = sum(o["amount_hkd_cents"] for o in paid)
    creator_share_cents = sum(o["creator_share_hkd_cents"] for o in paid)

    return {
        "orders": orders,
        "items": orders,
        "total": len(orders),
        "creator_support_summary": {
            "total_spent_hkd_cents": total_spent_cents,
            "total_spent_hkd": round(total_spent_cents / 100.0, 2),
            "creator_share_hkd_cents": creator_share_cents,
            "creator_share_hkd": round(creator_share_cents / 100.0, 2),
            "paid_orders_count": len(paid),
        },
    }
