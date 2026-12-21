"""Runtime configuration for 漫港 MangaHK."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_SECRET_KEY = "mangahk-dev-secret-key-2026-change-in-production"


def _resolve_path(raw: str) -> Path:
    path = Path(raw).expanduser()
    if path.is_absolute():
        return path
    return (PROJECT_ROOT / path).resolve()


def _parse_bool(raw: str | None, default: bool = False) -> bool:
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


@dataclass(frozen=True)
class Settings:
    host: str = "127.0.0.1"
    port: int = 8000
    db_path: Path = PROJECT_ROOT / "data" / "mangahk.db"
    media_dir: Path = PROJECT_ROOT / "data" / "private_media"
    secret_key: str = DEFAULT_SECRET_KEY
    frontend_dir: Path = PROJECT_ROOT / "frontend"
    max_devices: int = 3
    session_ttl_days: int = 30
    signed_url_ttl_seconds: int = 120
    cookie_secure: bool = False
    log_level: str = "info"

    def ensure_directories(self) -> None:
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.media_dir.mkdir(parents=True, exist_ok=True)


def load_settings() -> Settings:
    """Load Settings dynamically from MANGAHK_* environment variables."""
    return Settings(
        host=os.environ.get("MANGAHK_HOST", "127.0.0.1").strip() or "127.0.0.1",
        port=int(os.environ.get("MANGAHK_PORT", "8000")),
        db_path=_resolve_path(os.environ.get("MANGAHK_DB_PATH", "data/mangahk.db")),
        media_dir=_resolve_path(os.environ.get("MANGAHK_MEDIA_DIR", "data/private_media")),
        secret_key=os.environ.get("MANGAHK_SECRET_KEY", DEFAULT_SECRET_KEY),
        frontend_dir=_resolve_path(os.environ.get("MANGAHK_FRONTEND_DIR", "frontend")),
        max_devices=max(1, int(os.environ.get("MANGAHK_MAX_DEVICES", "3"))),
        session_ttl_days=max(1, int(os.environ.get("MANGAHK_SESSION_TTL_DAYS", "30"))),
        signed_url_ttl_seconds=max(10, int(os.environ.get("MANGAHK_SIGNED_URL_TTL_SECONDS", "120"))),
        cookie_secure=_parse_bool(os.environ.get("MANGAHK_COOKIE_SECURE"), default=False),
        log_level=os.environ.get("MANGAHK_LOG_LEVEL", "info").strip().lower() or "info",
    )


def get_db_path() -> Path:
    return load_settings().db_path


def get_media_dir() -> Path:
    return load_settings().media_dir


def get_secret_key() -> str:
    return load_settings().secret_key


def get_request_settings(request: Any) -> Settings:
    """Return the Settings attached to FastAPI app.state, falling back to load_settings()."""
    app = getattr(request, "app", None)
    state = getattr(app, "state", None)
    settings = getattr(state, "settings", None)
    if isinstance(settings, Settings):
        return settings
    return load_settings()
