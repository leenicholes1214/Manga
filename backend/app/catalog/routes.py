"""Catalog & discovery API routes for 漫港 MangaHK."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import FileResponse

from backend.app.auth.deps import get_optional_user
from backend.app.catalog.service import (
    CatalogError,
    get_home_feed,
    get_series_detail,
    list_series,
    resolve_cover_path,
)
from backend.app.config import get_request_settings

router = APIRouter(prefix="/api/catalog", tags=["catalog"])


@router.get("/home")
def catalog_home_endpoint(request: Request) -> dict[str, Any]:
    settings = get_request_settings(request)
    return get_home_feed(db_path=settings.db_path)


@router.get("/series")
def catalog_series_list_endpoint(
    request: Request,
    q: str | None = Query(default=None),
    genre: str | None = Query(default=None),
    demographic: str | None = Query(default=None),
    status: str | None = Query(default=None),
    coiao_class: str | None = Query(default=None),
    publisher_id: int | None = Query(default=None),
    sort: str | None = Query(default="popular"),
) -> dict[str, Any]:
    settings = get_request_settings(request)
    return list_series(
        db_path=settings.db_path,
        q=q,
        genre=genre,
        demographic=demographic,
        status=status,
        coiao_class=coiao_class,
        publisher_id=publisher_id,
        sort=sort,
    )


@router.get("/series/{slug}")
def catalog_series_detail_endpoint(
    slug: str,
    request: Request,
    current_user: dict[str, Any] | None = Depends(get_optional_user),
) -> dict[str, Any]:
    settings = get_request_settings(request)
    try:
        return get_series_detail(
            db_path=settings.db_path,
            slug=slug,
            current_user=current_user,
        )
    except CatalogError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.detail) from exc


@router.get("/covers/{series_slug}")
def catalog_cover_endpoint(
    series_slug: str,
    request: Request,
    safe: bool = Query(default=False),
) -> FileResponse:
    settings = get_request_settings(request)
    try:
        cover_file = resolve_cover_path(
            db_path=settings.db_path,
            media_dir=settings.media_dir,
            slug=series_slug,
            safe=safe,
        )
    except CatalogError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.detail) from exc
    return FileResponse(
        cover_file,
        media_type="image/png",
        headers={"Cache-Control": "public, max-age=300"},
    )
