"""FastAPI application factory for 漫港 MangaHK."""

from __future__ import annotations

import importlib
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, AsyncIterator

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse

from backend.app.auth.routes import router as auth_router
from backend.app.config import Settings, load_settings
from backend.app.db.connection import db_session
from backend.app.db.schema import init_db

APP_VERSION = "1.0.0"

OPTIONAL_ROUTER_SPECS: tuple[tuple[str, str, str], ...] = (
    ("catalog", "backend.app.catalog.routes", "router"),
    ("reader", "backend.app.reader.routes", "router"),
    ("library", "backend.app.library.routes", "router"),
    ("community", "backend.app.community.routes", "router"),
    ("commerce", "backend.app.commerce.routes", "router"),
)


def _is_missing_optional_module(exc: ModuleNotFoundError, module_path: str) -> bool:
    """Return True only if ModuleNotFoundError refers to the optional module itself."""
    missing_name = exc.name or ""
    if not missing_name:
        return False
    return module_path == missing_name or module_path.startswith(f"{missing_name}.")


def _mount_optional_routers(app: FastAPI) -> list[str]:
    mounted: list[str] = ["auth"]
    app.include_router(auth_router)

    for module_key, module_path, attr_name in OPTIONAL_ROUTER_SPECS:
        try:
            module = importlib.import_module(module_path)
        except ModuleNotFoundError as exc:
            if _is_missing_optional_module(exc, module_path):
                continue
            raise
        router = getattr(module, attr_name)
        app.include_router(router)
        mounted.append(module_key)

    return mounted


def create_app(settings: Settings | None = None) -> FastAPI:
    """Create and configure the 漫港 MangaHK FastAPI application."""
    resolved_settings = settings or load_settings()

    @asynccontextmanager
    async def lifespan(app_instance: FastAPI) -> AsyncIterator[None]:
        active_settings: Settings = app_instance.state.settings
        active_settings.ensure_directories()
        init_db(active_settings.db_path)
        yield

    app = FastAPI(
        title="漫港 MangaHK",
        description="Hong Kong Authorized Japanese Manga Platform API",
        version=APP_VERSION,
        lifespan=lifespan,
    )
    app.state.settings = resolved_settings

    app.add_middleware(
        CORSMiddleware,
        allow_origin_regex=(
            r"^https?://(localhost|127\.0\.0\.1)(:\d+)?$"
            r"|^capacitor://localhost$"
            r"|^ionic://localhost$"
        ),
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.middleware("http")
    async def security_headers_middleware(request: Request, call_next: Any) -> Any:
        response = await call_next(request)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
        return response

    mounted_modules = _mount_optional_routers(app)
    app.state.mounted_modules = mounted_modules

    @app.get("/api/health", tags=["system"])
    def health_check(request: Request) -> dict[str, Any]:
        active_settings: Settings = request.app.state.settings
        db_ready = False
        try:
            with db_session(active_settings.db_path) as conn:
                row = conn.execute("SELECT 1 AS ok").fetchone()
                db_ready = row is not None and int(row["ok"]) == 1
        except Exception:
            db_ready = False

        return {
            "status": "ok" if db_ready else "degraded",
            "brand": "漫港 MangaHK",
            "version": APP_VERSION,
            "db_ready": db_ready,
            "mounted_modules": list(request.app.state.mounted_modules),
        }

    # Catch-all frontend SPA / static route registered AFTER all API routes.
    # SECURITY INVARIANT: MANGAHK_MEDIA_DIR is NEVER mounted or served here.
    @app.get("/{full_path:path}", include_in_schema=False)
    def serve_frontend(full_path: str, request: Request) -> Any:
        if full_path == "api" or full_path.startswith("api/"):
            raise HTTPException(
                status_code=404,
                detail={"code": "NOT_FOUND", "message": "API endpoint not found."},
            )

        lowered_path = full_path.lower().lstrip("/")
        if (
            ".." in lowered_path
            or "private_media" in lowered_path
            or lowered_path == "data"
            or lowered_path.startswith("data/")
            or lowered_path.endswith(".db")
            or lowered_path.endswith(".sqlite")
        ):
            raise HTTPException(
                status_code=404,
                detail={"code": "NOT_FOUND", "message": "Resource not found."},
            )

        active_settings: Settings = request.app.state.settings
        frontend_dir: Path = active_settings.frontend_dir.resolve()
        index_file = frontend_dir / "index.html"

        if not index_file.is_file():
            if full_path == "":
                return JSONResponse(
                    {
                        "brand": "漫港 MangaHK",
                        "status": "api_ready",
                        "health": "/api/health",
                    }
                )
            raise HTTPException(
                status_code=404,
                detail={"code": "NOT_FOUND", "message": "Resource not found."},
            )

        if full_path:
            candidate = (frontend_dir / full_path).resolve()
            if candidate.is_relative_to(frontend_dir) and candidate.is_file():
                if candidate.name == "sw.js":
                    return FileResponse(
                        candidate,
                        media_type="application/javascript",
                        headers={
                            "Cache-Control": "no-cache",
                            "Service-Worker-Allowed": "/",
                        },
                    )
                if candidate.name == "manifest.webmanifest":
                    return FileResponse(
                        candidate,
                        media_type="application/manifest+json",
                    )
                return FileResponse(candidate)

        return FileResponse(index_file)

    return app
