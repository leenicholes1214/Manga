"""DRM-Lite Reader API routes for 漫港 MangaHK."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response

from backend.app.auth.deps import get_optional_user
from backend.app.config import get_request_settings
from backend.app.reader.service import ReaderError, get_chapter_manifest, render_protected_page

router = APIRouter(prefix="/api/reader", tags=["reader"])


@router.get("/chapters/{chapter_id}/manifest")
def reader_chapter_manifest_endpoint(
    chapter_id: int,
    request: Request,
    coiao_ack: bool = Query(default=False),
    current_user: dict[str, Any] | None = Depends(get_optional_user),
) -> dict[str, Any]:
    settings = get_request_settings(request)
    try:
        return get_chapter_manifest(
            db_path=settings.db_path,
            chapter_id=chapter_id,
            current_user=current_user,
            secret_key=settings.secret_key,
            signed_url_ttl_seconds=settings.signed_url_ttl_seconds,
            coiao_ack=coiao_ack,
        )
    except ReaderError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.detail) from exc


@router.get("/pages/{page_id}")
def reader_protected_page_endpoint(
    page_id: int,
    request: Request,
    exp: str | None = Query(default=None),
    sig: str | None = Query(default=None),
    uid: str | None = Query(default=None),
    current_user: dict[str, Any] | None = Depends(get_optional_user),
) -> Response:
    settings = get_request_settings(request)
    try:
        png_bytes = render_protected_page(
            db_path=settings.db_path,
            media_dir=settings.media_dir,
            page_id=page_id,
            exp=exp,
            sig=sig,
            uid=uid,
            current_user=current_user,
            secret_key=settings.secret_key,
        )
    except ReaderError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.detail) from exc

    return Response(
        content=png_bytes,
        media_type="image/png",
        headers={
            "Cache-Control": "private, no-store",
            "Pragma": "no-cache",
            "X-MangaHK-DRM": "tile-4x4-watermarked",
        },
    )
