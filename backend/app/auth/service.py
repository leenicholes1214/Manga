"""Auth service: PBKDF2-HMAC-SHA256 hashing, SHA-256 session tokens, max-3 device limit, COIAO adult gate."""

from __future__ import annotations

import hashlib
import hmac
import secrets
import sqlite3
from datetime import timedelta
from pathlib import Path
from typing import Any

from backend.app.db.connection import db_session, utc_now, utc_now_iso

PBKDF2_ITERATIONS = 200_000
SESSION_COOKIE_NAME = "mangahk_session"


class AuthError(Exception):
    """Domain error with HTTP status and structured bilingual error payload."""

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


def hash_password(password: str) -> str:
    """Hash password with PBKDF2-HMAC-SHA256 and a random 16-byte salt."""
    salt = secrets.token_bytes(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, PBKDF2_ITERATIONS)
    return f"pbkdf2_sha256${PBKDF2_ITERATIONS}${salt.hex()}${dk.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    """Verify password against stored PBKDF2-HMAC-SHA256 hash using constant-time comparison."""
    try:
        scheme, iter_str, salt_hex, dk_hex = stored_hash.split("$", 3)
        if scheme != "pbkdf2_sha256":
            return False
        iterations = int(iter_str)
        salt = bytes.fromhex(salt_hex)
    except (ValueError, TypeError):
        return False

    computed = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iterations).hex()
    return hmac.compare_digest(computed, dk_hex)


def generate_session_token() -> tuple[str, str]:
    """Return (raw_token, sha256_hex_hash). Only the hash is stored in SQLite."""
    raw_token = secrets.token_urlsafe(32)
    return raw_token, hash_session_token(raw_token)


def hash_session_token(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def normalize_device_fingerprint(device_fingerprint: str | None, device_name: str | None) -> str:
    raw = (device_fingerprint or device_name or "Web Browser").strip().lower()
    return raw[:128] if raw else "web browser"


def serialize_user(row: sqlite3.Row | dict[str, Any]) -> dict[str, Any]:
    return {
        "id": int(row["id"]),
        "email": row["email"],
        "display_name": row["display_name"],
        "locale": row["locale"],
        "is_adult_verified": bool(row["is_adult_verified"]),
        "coiao_warning_accepted": bool(row["coiao_warning_accepted"]),
        "adult_verified_at": row["adult_verified_at"],
        "mtr_safe_mode": bool(row["mtr_safe_mode"]),
        "created_at": row["created_at"],
    }


def serialize_device(row: sqlite3.Row | dict[str, Any], current_device_id: int | None = None) -> dict[str, Any]:
    dev_id = int(row["id"])
    return {
        "id": dev_id,
        "device_name": row["device_name"],
        "device_fingerprint": row["device_fingerprint"],
        "user_agent": row["user_agent"],
        "is_active": bool(row["is_active"]),
        "last_seen_at": row["last_seen_at"],
        "created_at": row["created_at"],
        "is_current": current_device_id is not None and dev_id == current_device_id,
    }


def _register_or_reuse_device(
    conn: sqlite3.Connection,
    *,
    user_id: int,
    device_name: str | None,
    device_fingerprint: str | None,
    user_agent: str,
    max_devices: int,
    now_iso: str,
) -> dict[str, Any]:
    fp = normalize_device_fingerprint(device_fingerprint, device_name)
    display_name = (device_name or "Web Browser").strip()[:80] or "Web Browser"

    existing = conn.execute(
        "SELECT * FROM devices WHERE user_id = ? AND device_fingerprint = ?",
        (user_id, fp),
    ).fetchone()

    if existing is not None and int(existing["is_active"]) == 1:
        conn.execute(
            """
            UPDATE devices
            SET device_name = ?, user_agent = ?, last_seen_at = ?
            WHERE id = ?
            """,
            (display_name, user_agent, now_iso, int(existing["id"])),
        )
        updated = conn.execute("SELECT * FROM devices WHERE id = ?", (int(existing["id"]),)).fetchone()
        assert updated is not None
        return serialize_device(updated, current_device_id=int(updated["id"]))

    active_row = conn.execute(
        "SELECT COUNT(*) AS cnt FROM devices WHERE user_id = ? AND is_active = 1",
        (user_id,),
    ).fetchone()
    active_count = int(active_row["cnt"]) if active_row is not None else 0

    if active_count >= max_devices:
        raise AuthError(
            status_code=403,
            code="DEVICE_LIMIT_EXCEEDED",
            message=f"Maximum {max_devices} active devices reached. Please revoke an existing device first.",
            message_zh_hk=f"每個帳戶最多同時綁定 {max_devices} 部裝置，請先移除一部舊裝置再登入。",
            extra={"max_devices": max_devices, "active_devices": active_count},
        )

    if existing is not None:
        conn.execute(
            """
            UPDATE devices
            SET is_active = 1, revoked_at = NULL, device_name = ?, user_agent = ?, last_seen_at = ?
            WHERE id = ?
            """,
            (display_name, user_agent, now_iso, int(existing["id"])),
        )
        device_id = int(existing["id"])
    else:
        cur = conn.execute(
            """
            INSERT INTO devices (
                user_id, device_name, device_fingerprint, user_agent,
                is_active, last_seen_at, created_at
            ) VALUES (?, ?, ?, ?, 1, ?, ?)
            """,
            (user_id, display_name, fp, user_agent, now_iso, now_iso),
        )
        device_id = int(cur.lastrowid)

    created = conn.execute("SELECT * FROM devices WHERE id = ?", (device_id,)).fetchone()
    assert created is not None
    return serialize_device(created, current_device_id=device_id)


def _create_session(
    conn: sqlite3.Connection,
    *,
    user_id: int,
    device_id: int,
    session_ttl_days: int,
    now_iso: str,
) -> str:
    raw_token, token_hash = generate_session_token()
    expires_at = (utc_now() + timedelta(days=session_ttl_days)).strftime("%Y-%m-%dT%H:%M:%SZ")
    conn.execute(
        """
        INSERT INTO user_sessions (user_id, device_id, token_hash, expires_at, created_at)
        VALUES (?, ?, ?, ?, ?)
        """,
        (user_id, device_id, token_hash, expires_at, now_iso),
    )
    return raw_token


def register_user(
    *,
    db_path: Path,
    email: str,
    password: str,
    display_name: str,
    device_name: str | None = None,
    device_fingerprint: str | None = None,
    user_agent: str = "",
    max_devices: int = 3,
    session_ttl_days: int = 30,
) -> dict[str, Any]:
    normalized_email = email.strip().lower()
    clean_display = display_name.strip()[:80]
    now_iso = utc_now_iso()
    pw_hash = hash_password(password)

    with db_session(db_path, immediate=True) as conn:
        existing = conn.execute("SELECT id FROM users WHERE email = ?", (normalized_email,)).fetchone()
        if existing is not None:
            raise AuthError(
                status_code=409,
                code="EMAIL_EXISTS",
                message="An account with this email already exists.",
                message_zh_hk="此電郵地址已註冊帳戶。",
            )

        try:
            cur = conn.execute(
                """
                INSERT INTO users (
                    email, password_hash, display_name, locale,
                    is_adult_verified, coiao_warning_accepted, adult_verified_at,
                    mtr_safe_mode, created_at, updated_at
                ) VALUES (?, ?, ?, 'zh-HK', 0, 0, NULL, 0, ?, ?)
                """,
                (normalized_email, pw_hash, clean_display, now_iso, now_iso),
            )
        except sqlite3.IntegrityError as exc:
            raise AuthError(
                status_code=409,
                code="EMAIL_EXISTS",
                message="An account with this email already exists.",
                message_zh_hk="此電郵地址已註冊帳戶。",
            ) from exc
        user_id = int(cur.lastrowid)
        conn.execute(
            "INSERT INTO coin_wallets (user_id, balance_coins, updated_at) VALUES (?, 0, ?)",
            (user_id, now_iso),
        )

        device = _register_or_reuse_device(
            conn,
            user_id=user_id,
            device_name=device_name,
            device_fingerprint=device_fingerprint,
            user_agent=user_agent,
            max_devices=max_devices,
            now_iso=now_iso,
        )
        raw_token = _create_session(
            conn,
            user_id=user_id,
            device_id=device["id"],
            session_ttl_days=session_ttl_days,
            now_iso=now_iso,
        )
        user_row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
        assert user_row is not None
        return {
            "user": serialize_user(user_row),
            "token": raw_token,
            "device": device,
        }


def login_user(
    *,
    db_path: Path,
    email: str,
    password: str,
    device_name: str | None = None,
    device_fingerprint: str | None = None,
    user_agent: str = "",
    max_devices: int = 3,
    session_ttl_days: int = 30,
) -> dict[str, Any]:
    normalized_email = email.strip().lower()

    with db_session(db_path) as conn:
        user_row = conn.execute("SELECT * FROM users WHERE email = ?", (normalized_email,)).fetchone()

    if user_row is None or not verify_password(password, user_row["password_hash"]):
        raise AuthError(
            status_code=401,
            code="INVALID_CREDENTIALS",
            message="Invalid email or password.",
            message_zh_hk="電郵或密碼錯誤，請重試。",
        )

    user_id = int(user_row["id"])
    now_iso = utc_now_iso()

    with db_session(db_path, immediate=True) as conn:
        fresh_user = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
        if fresh_user is None:
            raise AuthError(
                status_code=401,
                code="INVALID_CREDENTIALS",
                message="Invalid email or password.",
                message_zh_hk="電郵或密碼錯誤，請重試。",
            )

        device = _register_or_reuse_device(
            conn,
            user_id=user_id,
            device_name=device_name,
            device_fingerprint=device_fingerprint,
            user_agent=user_agent,
            max_devices=max_devices,
            now_iso=now_iso,
        )
        raw_token = _create_session(
            conn,
            user_id=user_id,
            device_id=device["id"],
            session_ttl_days=session_ttl_days,
            now_iso=now_iso,
        )
        return {
            "user": serialize_user(fresh_user),
            "token": raw_token,
            "device": device,
        }


def logout_session(*, db_path: Path, session_id: int) -> None:
    now_iso = utc_now_iso()
    with db_session(db_path) as conn:
        conn.execute(
            "UPDATE user_sessions SET revoked_at = ? WHERE id = ? AND revoked_at IS NULL",
            (now_iso, session_id),
        )


def resolve_user_by_token(*, db_path: Path, raw_token: str) -> dict[str, Any] | None:
    token_hash = hash_session_token(raw_token)
    now_iso = utc_now_iso()
    with db_session(db_path) as conn:
        row = conn.execute(
            """
            SELECT u.id, u.email, u.display_name, u.locale,
                   u.is_adult_verified, u.coiao_warning_accepted, u.adult_verified_at,
                   u.mtr_safe_mode, u.created_at,
                   s.id AS session_id, s.device_id AS device_id
            FROM user_sessions s
            JOIN users u ON u.id = s.user_id
            JOIN devices d ON d.id = s.device_id
            WHERE s.token_hash = ?
              AND s.revoked_at IS NULL
              AND s.expires_at > ?
              AND d.is_active = 1
            """,
            (token_hash, now_iso),
        ).fetchone()
        if row is None:
            return None
        user_dict = serialize_user(row)
        user_dict["session_id"] = int(row["session_id"])
        user_dict["device_id"] = int(row["device_id"])
        return user_dict


def get_me_summary(*, db_path: Path, current_user: dict[str, Any]) -> dict[str, Any]:
    user_id = int(current_user["id"])
    current_device_id = int(current_user["device_id"])
    now = utc_now()
    now_iso = now.strftime("%Y-%m-%dT%H:%M:%SZ")
    cutoff_24h_iso = (now - timedelta(hours=24)).strftime("%Y-%m-%dT%H:%M:%SZ")

    with db_session(db_path) as conn:
        user_row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
        if user_row is None:
            raise AuthError(
                status_code=401,
                code="AUTH_REQUIRED",
                message="Authentication required.",
                message_zh_hk="請先登入帳戶。",
            )

        device_rows = conn.execute(
            """
            SELECT * FROM devices
            WHERE user_id = ? AND is_active = 1
            ORDER BY last_seen_at DESC, id DESC
            """,
            (user_id,),
        ).fetchall()
        devices = [serialize_device(d, current_device_id=current_device_id) for d in device_rows]

        wallet_row = conn.execute(
            "SELECT balance_coins FROM coin_wallets WHERE user_id = ?",
            (user_id,),
        ).fetchone()
        wallet_balance_coins = int(wallet_row["balance_coins"]) if wallet_row is not None else 0

        sub_row = conn.execute(
            """
            SELECT id, plan_code, status, payment_method, price_hkd_cents,
                   started_at, current_period_end, cancel_at_period_end, canceled_at
            FROM subscriptions
            WHERE user_id = ?
              AND status IN ('ACTIVE', 'CANCELING')
              AND current_period_end > ?
            ORDER BY current_period_end DESC
            LIMIT 1
            """,
            (user_id, now_iso),
        ).fetchone()
        subscription: dict[str, Any] | None = None
        if sub_row is not None:
            subscription = {
                "id": int(sub_row["id"]),
                "plan_code": sub_row["plan_code"],
                "status": sub_row["status"],
                "payment_method": sub_row["payment_method"],
                "price_hkd_cents": int(sub_row["price_hkd_cents"]),
                "started_at": sub_row["started_at"],
                "current_period_end": sub_row["current_period_end"],
                "cancel_at_period_end": bool(sub_row["cancel_at_period_end"]),
                "canceled_at": sub_row["canceled_at"],
            }

        recent_ticket = conn.execute(
            """
            SELECT id FROM rental_tickets
            WHERE user_id = ? AND claimed_at > ?
            LIMIT 1
            """,
            (user_id, cutoff_24h_iso),
        ).fetchone()
        rental_ticket_available = recent_ticket is None

        return {
            "user": serialize_user(user_row),
            "devices": devices,
            "wallet_balance_coins": wallet_balance_coins,
            "subscription": subscription,
            "rental_ticket_available": rental_ticket_available,
        }


def verify_adult_coiao(
    *,
    db_path: Path,
    user_id: int,
    confirm_age_18: bool,
    coiao_warning_accepted: bool,
) -> dict[str, Any]:
    if not (confirm_age_18 and coiao_warning_accepted):
        raise AuthError(
            status_code=400,
            code="COIAO_CONFIRMATION_REQUIRED",
            message="You must confirm you are aged 18 or above and accept the HK COIAO statutory warning.",
            message_zh_hk="您必須確認年滿18歲並接受香港《淫褻及不雅物品管制條例》法定警告字句。",
        )

    now_iso = utc_now_iso()
    with db_session(db_path) as conn:
        conn.execute(
            """
            UPDATE users
            SET is_adult_verified = 1,
                coiao_warning_accepted = 1,
                adult_verified_at = ?,
                updated_at = ?
            WHERE id = ?
            """,
            (now_iso, now_iso, user_id),
        )
        user_row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
        assert user_row is not None
        return serialize_user(user_row)


def list_active_devices(
    *,
    db_path: Path,
    user_id: int,
    current_device_id: int | None,
    max_devices: int = 3,
) -> dict[str, Any]:
    with db_session(db_path) as conn:
        rows = conn.execute(
            """
            SELECT * FROM devices
            WHERE user_id = ? AND is_active = 1
            ORDER BY last_seen_at DESC, id DESC
            """,
            (user_id,),
        ).fetchall()
        devices = [serialize_device(r, current_device_id=current_device_id) for r in rows]
        return {
            "devices": devices,
            "active_count": len(devices),
            "max_devices": max_devices,
        }


def revoke_device(*, db_path: Path, user_id: int, device_id: int) -> dict[str, Any]:
    now_iso = utc_now_iso()
    with db_session(db_path, immediate=True) as conn:
        row = conn.execute(
            "SELECT id, is_active FROM devices WHERE id = ? AND user_id = ?",
            (device_id, user_id),
        ).fetchone()
        if row is None:
            raise AuthError(
                status_code=404,
                code="DEVICE_NOT_FOUND",
                message="Device not found.",
                message_zh_hk="找不到該裝置。",
            )

        conn.execute(
            """
            UPDATE devices
            SET is_active = 0, revoked_at = ?
            WHERE id = ? AND user_id = ?
            """,
            (now_iso, device_id, user_id),
        )
        conn.execute(
            """
            UPDATE user_sessions
            SET revoked_at = ?
            WHERE device_id = ? AND user_id = ? AND revoked_at IS NULL
            """,
            (now_iso, device_id, user_id),
        )
        return {"ok": True, "revoked_device_id": device_id}
