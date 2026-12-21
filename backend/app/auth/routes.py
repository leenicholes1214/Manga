"""Authentication, device management, and COIAO adult verification API routes."""

from __future__ import annotations

import re
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from pydantic import BaseModel, Field, field_validator

from backend.app.auth.deps import get_current_user
from backend.app.auth.service import (
    SESSION_COOKIE_NAME,
    AuthError,
    get_me_summary,
    list_active_devices,
    login_user,
    logout_session,
    register_user,
    revoke_device,
    verify_adult_coiao,
)
from backend.app.config import get_request_settings

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")

router = APIRouter(prefix="/api/auth", tags=["auth"])


class RegisterRequest(BaseModel):
    email: str = Field(..., min_length=5, max_length=254)
    password: str = Field(..., min_length=8, max_length=128)
    display_name: str = Field(..., min_length=1, max_length=80)
    device_name: str | None = Field(default=None, max_length=80)
    device_fingerprint: str | None = Field(default=None, max_length=128)

    @field_validator("email")
    @classmethod
    def validate_email(cls, value: str) -> str:
        cleaned = value.strip().lower()
        if not EMAIL_RE.match(cleaned):
            raise ValueError("Invalid email address")
        return cleaned

    @field_validator("display_name")
    @classmethod
    def validate_display_name(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Display name cannot be empty")
        return cleaned


class LoginRequest(BaseModel):
    email: str = Field(..., min_length=5, max_length=254)
    password: str = Field(..., min_length=1, max_length=128)
    device_name: str | None = Field(default=None, max_length=80)
    device_fingerprint: str | None = Field(default=None, max_length=128)

    @field_validator("email")
    @classmethod
    def validate_email(cls, value: str) -> str:
        cleaned = value.strip().lower()
        if not EMAIL_RE.match(cleaned):
            raise ValueError("Invalid email address")
        return cleaned


class VerifyAdultRequest(BaseModel):
    confirm_age_18: bool
    coiao_warning_accepted: bool


def _set_session_cookie(response: Response, token: str, *, ttl_days: int, secure: bool) -> None:
    response.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=token,
        httponly=True,
        samesite="lax",
        path="/",
        max_age=ttl_days * 86400,
        secure=secure,
    )


@router.post("/register", status_code=status.HTTP_201_CREATED)
def register_endpoint(
    payload: RegisterRequest,
    request: Request,
    response: Response,
) -> dict[str, Any]:
    settings = get_request_settings(request)
    try:
        result = register_user(
            db_path=settings.db_path,
            email=payload.email,
            password=payload.password,
            display_name=payload.display_name,
            device_name=payload.device_name,
            device_fingerprint=payload.device_fingerprint,
            user_agent=request.headers.get("user-agent", ""),
            max_devices=settings.max_devices,
            session_ttl_days=settings.session_ttl_days,
        )
    except AuthError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.detail) from exc

    _set_session_cookie(
        response,
        result["token"],
        ttl_days=settings.session_ttl_days,
        secure=settings.cookie_secure,
    )
    return result


@router.post("/login")
def login_endpoint(
    payload: LoginRequest,
    request: Request,
    response: Response,
) -> dict[str, Any]:
    settings = get_request_settings(request)
    try:
        result = login_user(
            db_path=settings.db_path,
            email=payload.email,
            password=payload.password,
            device_name=payload.device_name,
            device_fingerprint=payload.device_fingerprint,
            user_agent=request.headers.get("user-agent", ""),
            max_devices=settings.max_devices,
            session_ttl_days=settings.session_ttl_days,
        )
    except AuthError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.detail) from exc

    _set_session_cookie(
        response,
        result["token"],
        ttl_days=settings.session_ttl_days,
        secure=settings.cookie_secure,
    )
    return result


@router.post("/logout")
def logout_endpoint(
    request: Request,
    response: Response,
    current_user: dict[str, Any] = Depends(get_current_user),
) -> dict[str, Any]:
    settings = get_request_settings(request)
    logout_session(db_path=settings.db_path, session_id=int(current_user["session_id"]))
    response.delete_cookie(key=SESSION_COOKIE_NAME, path="/")
    return {"ok": True}


@router.get("/me")
def me_endpoint(
    request: Request,
    current_user: dict[str, Any] = Depends(get_current_user),
) -> dict[str, Any]:
    settings = get_request_settings(request)
    try:
        return get_me_summary(db_path=settings.db_path, current_user=current_user)
    except AuthError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.detail) from exc


@router.post("/verify-adult")
def verify_adult_endpoint(
    payload: VerifyAdultRequest,
    request: Request,
    current_user: dict[str, Any] = Depends(get_current_user),
) -> dict[str, Any]:
    settings = get_request_settings(request)
    try:
        user = verify_adult_coiao(
            db_path=settings.db_path,
            user_id=int(current_user["id"]),
            confirm_age_18=payload.confirm_age_18,
            coiao_warning_accepted=payload.coiao_warning_accepted,
        )
    except AuthError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.detail) from exc
    return {"user": user}


@router.get("/devices")
def list_devices_endpoint(
    request: Request,
    current_user: dict[str, Any] = Depends(get_current_user),
) -> dict[str, Any]:
    settings = get_request_settings(request)
    return list_active_devices(
        db_path=settings.db_path,
        user_id=int(current_user["id"]),
        current_device_id=int(current_user["device_id"]),
        max_devices=settings.max_devices,
    )


@router.delete("/devices/{device_id}")
def revoke_device_endpoint(
    device_id: int,
    request: Request,
    current_user: dict[str, Any] = Depends(get_current_user),
) -> dict[str, Any]:
    settings = get_request_settings(request)
    try:
        return revoke_device(
            db_path=settings.db_path,
            user_id=int(current_user["id"]),
            device_id=device_id,
        )
    except AuthError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.detail) from exc
