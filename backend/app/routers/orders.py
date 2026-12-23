from typing import Any

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from app.auth import get_current_user
from app.commerce.orders import (
    cancel_order,
    list_orders,
    place_order,
    preview_order,
    track_order,
)
from app.config import settings
from app.db import db_conn

router = APIRouter(prefix="/api/orders", tags=["orders"])


class PreviewOrderRequest(BaseModel):
    budget_limit: int | None = Field(default=None, ge=1)


class PlaceOrderRequest(BaseModel):
    confirmation_id: str = Field(..., min_length=1)
    high_value_ack_total: int | None = Field(default=None, ge=1)


@router.post("/preview")
def api_preview_order(
    payload: PreviewOrderRequest,
    user: dict[str, Any] = Depends(get_current_user),
) -> dict[str, Any]:
    with db_conn() as conn:
        return preview_order(
            conn,
            user,
            budget_limit=payload.budget_limit,
            enforce_open_hours=settings.ENFORCE_OPEN_HOURS,
        )


@router.post("")
def api_place_order(
    payload: PlaceOrderRequest,
    user: dict[str, Any] = Depends(get_current_user),
) -> dict[str, Any]:
    with db_conn() as conn:
        return place_order(
            conn,
            user,
            payload.confirmation_id,
            high_value_ack_total=payload.high_value_ack_total,
            sim_speed=settings.SIM_SPEED,
            enforce_open_hours=settings.ENFORCE_OPEN_HOURS,
        )


@router.get("")
def api_list_orders(user: dict[str, Any] = Depends(get_current_user)) -> dict[str, Any]:
    with db_conn() as conn:
        return list_orders(conn, user)


@router.get("/{order_id}")
def api_track_order(
    order_id: str,
    user: dict[str, Any] = Depends(get_current_user),
) -> dict[str, Any]:
    with db_conn() as conn:
        return track_order(conn, user, order_id)


@router.post("/{order_id}/cancel")
def api_cancel_order(
    order_id: str,
    user: dict[str, Any] = Depends(get_current_user),
) -> dict[str, Any]:
    with db_conn() as conn:
        return cancel_order(conn, user, order_id)
