"""Monetization & HK Checkout API routes for 漫港 MangaHK."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field

from backend.app.auth.deps import get_current_user
from backend.app.commerce.service import (
    CommerceError,
    cancel_subscription,
    get_packages,
    get_wallet_summary,
    list_orders,
    process_checkout,
    unlock_content,
)
from backend.app.config import get_request_settings

router = APIRouter(prefix="/api/commerce", tags=["commerce"])


class CheckoutRequest(BaseModel):
    item_type: str = Field(..., min_length=1, max_length=32)
    item_id: str | int
    payment_method: str = Field(..., min_length=1, max_length=32)
    idempotency_key: str | None = Field(default=None, max_length=120)
    simulate_outcome: str = Field(default="SUCCESS", max_length=16)


class UnlockRequest(BaseModel):
    target_type: str = Field(..., min_length=1, max_length=16)
    target_id: int = Field(..., ge=1)
    method: str = Field(..., min_length=1, max_length=32)


@router.get("/packages")
def commerce_packages_endpoint() -> dict[str, Any]:
    return get_packages()


@router.get("/wallet")
def commerce_wallet_endpoint(
    request: Request,
    current_user: dict[str, Any] = Depends(get_current_user),
) -> dict[str, Any]:
    settings = get_request_settings(request)
    return get_wallet_summary(db_path=settings.db_path, user_id=int(current_user["id"]))


@router.post("/checkout")
def commerce_checkout_endpoint(
    payload: CheckoutRequest,
    request: Request,
    current_user: dict[str, Any] = Depends(get_current_user),
) -> dict[str, Any]:
    settings = get_request_settings(request)
    try:
        return process_checkout(
            db_path=settings.db_path,
            user_id=int(current_user["id"]),
            item_type=payload.item_type,
            item_id=payload.item_id,
            payment_method=payload.payment_method,
            idempotency_key=payload.idempotency_key,
            simulate_outcome=payload.simulate_outcome,
        )
    except CommerceError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.detail) from exc


@router.post("/unlock")
def commerce_unlock_endpoint(
    payload: UnlockRequest,
    request: Request,
    current_user: dict[str, Any] = Depends(get_current_user),
) -> dict[str, Any]:
    settings = get_request_settings(request)
    try:
        return unlock_content(
            db_path=settings.db_path,
            user_id=int(current_user["id"]),
            target_type=payload.target_type,
            target_id=payload.target_id,
            method=payload.method,
        )
    except CommerceError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.detail) from exc


@router.post("/subscription/cancel")
def commerce_cancel_subscription_endpoint(
    request: Request,
    current_user: dict[str, Any] = Depends(get_current_user),
) -> dict[str, Any]:
    settings = get_request_settings(request)
    try:
        return cancel_subscription(db_path=settings.db_path, user_id=int(current_user["id"]))
    except CommerceError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.detail) from exc


@router.get("/orders")
def commerce_orders_endpoint(
    request: Request,
    current_user: dict[str, Any] = Depends(get_current_user),
) -> dict[str, Any]:
    settings = get_request_settings(request)
    return list_orders(db_path=settings.db_path, user_id=int(current_user["id"]))
