"""Community API routes (ratings & spoiler-tagged chapter comments) for 漫港 MangaHK."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, Field

from backend.app.auth.deps import get_current_user
from backend.app.community.service import (
    CommunityError,
    create_chapter_comment,
    list_chapter_comments,
    rate_series,
)
from backend.app.config import get_request_settings

router = APIRouter(prefix="/api/community", tags=["community"])


class RateSeriesRequest(BaseModel):
    score: int = Field(..., ge=1, le=5)


class CreateCommentRequest(BaseModel):
    body: str = Field(..., min_length=1, max_length=1000)
    is_spoiler: bool = False


@router.post("/series/{series_id}/ratings")
def rate_series_endpoint(
    series_id: int,
    payload: RateSeriesRequest,
    request: Request,
    current_user: dict[str, Any] = Depends(get_current_user),
) -> dict[str, Any]:
    settings = get_request_settings(request)
    try:
        return rate_series(
            db_path=settings.db_path,
            user_id=int(current_user["id"]),
            series_id=series_id,
            score=payload.score,
        )
    except CommunityError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.detail) from exc


@router.get("/chapters/{chapter_id}/comments")
def list_comments_endpoint(chapter_id: int, request: Request) -> dict[str, Any]:
    settings = get_request_settings(request)
    try:
        return list_chapter_comments(db_path=settings.db_path, chapter_id=chapter_id)
    except CommunityError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.detail) from exc


@router.post("/chapters/{chapter_id}/comments", status_code=status.HTTP_201_CREATED)
def create_comment_endpoint(
    chapter_id: int,
    payload: CreateCommentRequest,
    request: Request,
    current_user: dict[str, Any] = Depends(get_current_user),
) -> dict[str, Any]:
    settings = get_request_settings(request)
    try:
        return create_chapter_comment(
            db_path=settings.db_path,
            user_id=int(current_user["id"]),
            chapter_id=chapter_id,
            body=payload.body,
            is_spoiler=payload.is_spoiler,
        )
    except CommunityError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.detail) from exc
