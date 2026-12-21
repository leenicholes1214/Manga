"""Library & sync API routes for 漫港 MangaHK."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, Field

from backend.app.auth.deps import get_current_user
from backend.app.config import get_request_settings
from backend.app.library.service import (
    LibraryError,
    add_favorite,
    create_bookmark,
    delete_bookmark,
    get_user_library,
    remove_favorite,
    upsert_reading_progress,
)

router = APIRouter(prefix="/api/library", tags=["library"])


class ProgressUpdateRequest(BaseModel):
    last_page: int = Field(..., ge=1)
    total_pages: int = Field(..., ge=1)


class CreateBookmarkRequest(BaseModel):
    chapter_id: int = Field(..., ge=1)
    page_number: int = Field(..., ge=1)
    note: str = Field(default="", max_length=300)


@router.get("")
def get_library_endpoint(
    request: Request,
    current_user: dict[str, Any] = Depends(get_current_user),
) -> dict[str, Any]:
    settings = get_request_settings(request)
    return get_user_library(db_path=settings.db_path, user_id=int(current_user["id"]))


@router.post("/favorites/{series_id}")
def add_favorite_endpoint(
    series_id: int,
    request: Request,
    current_user: dict[str, Any] = Depends(get_current_user),
) -> dict[str, Any]:
    settings = get_request_settings(request)
    try:
        return add_favorite(
            db_path=settings.db_path,
            user_id=int(current_user["id"]),
            series_id=series_id,
        )
    except LibraryError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.detail) from exc


@router.delete("/favorites/{series_id}")
def remove_favorite_endpoint(
    series_id: int,
    request: Request,
    current_user: dict[str, Any] = Depends(get_current_user),
) -> dict[str, Any]:
    settings = get_request_settings(request)
    return remove_favorite(
        db_path=settings.db_path,
        user_id=int(current_user["id"]),
        series_id=series_id,
    )


@router.put("/progress/{chapter_id}")
def update_progress_endpoint(
    chapter_id: int,
    payload: ProgressUpdateRequest,
    request: Request,
    current_user: dict[str, Any] = Depends(get_current_user),
) -> dict[str, Any]:
    settings = get_request_settings(request)
    try:
        return upsert_reading_progress(
            db_path=settings.db_path,
            user_id=int(current_user["id"]),
            chapter_id=chapter_id,
            last_page=payload.last_page,
            total_pages=payload.total_pages,
        )
    except LibraryError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.detail) from exc


@router.post("/bookmarks", status_code=status.HTTP_201_CREATED)
def create_bookmark_endpoint(
    payload: CreateBookmarkRequest,
    request: Request,
    current_user: dict[str, Any] = Depends(get_current_user),
) -> dict[str, Any]:
    settings = get_request_settings(request)
    try:
        return create_bookmark(
            db_path=settings.db_path,
            user_id=int(current_user["id"]),
            chapter_id=payload.chapter_id,
            page_number=payload.page_number,
            note=payload.note,
        )
    except LibraryError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.detail) from exc


@router.delete("/bookmarks/{bookmark_id}")
def delete_bookmark_endpoint(
    bookmark_id: int,
    request: Request,
    current_user: dict[str, Any] = Depends(get_current_user),
) -> dict[str, Any]:
    settings = get_request_settings(request)
    try:
        return delete_bookmark(
            db_path=settings.db_path,
            user_id=int(current_user["id"]),
            bookmark_id=bookmark_id,
        )
    except LibraryError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.detail) from exc
