"""HMAC-SHA256 short-lived signed URL generator and verifier for DRM-lite manga pages."""

from __future__ import annotations

import hashlib
import hmac
import time


def compute_page_signature(page_id: int, uid: str, exp: int, secret_key: str) -> str:
    payload = f"{page_id}:{uid}:{exp}".encode("utf-8")
    return hmac.new(secret_key.encode("utf-8"), payload, hashlib.sha256).hexdigest()


def sign_page_url(
    *,
    page_id: int,
    uid: str,
    secret_key: str,
    ttl_seconds: int = 120,
    now_ts: int | None = None,
) -> tuple[str, int, str]:
    """Return (signed_url, exp_timestamp, hex_signature)."""
    clamped_ttl = max(10, min(120, int(ttl_seconds)))
    base_ts = int(time.time()) if now_ts is None else int(now_ts)
    exp = base_ts + clamped_ttl
    sig = compute_page_signature(page_id=page_id, uid=uid, exp=exp, secret_key=secret_key)
    url = f"/api/reader/pages/{page_id}?exp={exp}&sig={sig}&uid={uid}"
    return url, exp, sig


def verify_page_signature(
    *,
    page_id: int,
    exp: str | int | None,
    sig: str | None,
    uid: str | None,
    secret_key: str,
    now_ts: int | None = None,
    max_future_ttl: int = 300,
) -> tuple[bool, str]:
    """Validate signed URL parameters; returns (is_valid, reason_code)."""
    if exp is None or not sig or not uid:
        return False, "INVALID_SIGNED_URL"
    try:
        exp_int = int(exp)
    except (ValueError, TypeError):
        return False, "INVALID_SIGNED_URL"

    current_ts = int(time.time()) if now_ts is None else int(now_ts)
    if exp_int < current_ts:
        return False, "SIGNED_URL_EXPIRED"
    if exp_int > current_ts + max_future_ttl:
        return False, "INVALID_SIGNED_URL"

    expected = compute_page_signature(page_id=page_id, uid=str(uid), exp=exp_int, secret_key=secret_key)
    if not hmac.compare_digest(expected, str(sig)):
        return False, "INVALID_SIGNED_URL"

    return True, "OK"
