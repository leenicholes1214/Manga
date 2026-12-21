"""FastAPI authentication dependencies exported for M1, M2, and M3 routers."""

from __future__ import annotations

from typing import Any

from fastapi import HTTPException, Request

from backend.app.auth.service import SESSION_COOKIE_NAME, resolve_user_by_token
from backend.app.config import get_request_settings


def extract_token(request: Request) -> str | None:
    """Extract raw session token from Authorization Bearer header or HttpOnly cookie."""
    auth_header = request.headers.get("authorization") or ""
    if auth_header.lower().startswith("bearer "):
        token = auth_header[7:].strip()
        if token:
            return token
    cookie_token = request.cookies.get(SESSION_COOKIE_NAME)
    if cookie_token:
        return cookie_token.strip() or None
    return None


def get_optional_user(request: Request) -> dict[str, Any] | None:
    """Return the authenticated user dict (with session_id & device_id) or None."""
    raw_token = extract_token(request)
    if not raw_token:
        return None
    settings = get_request_settings(request)
    return resolve_user_by_token(db_path=settings.db_path, raw_token=raw_token)


def get_current_user(request: Request) -> dict[str, Any]:
    """Require an authenticated user; raise 401 AUTH_REQUIRED otherwise."""
    user = get_optional_user(request)
    if user is None:
        raise HTTPException(
            status_code=401,
            detail={
                "code": "AUTH_REQUIRED",
                "message": "Authentication required.",
                "message_zh_hk": "請先登入帳戶。",
            },
        )
    return user
