from typing import Any

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field

from app.auth import get_current_user
from app.commerce.cart import add_to_cart, clear_cart, update_cart_item, view_cart
from app.commerce.search import get_menu, search_restaurants
from app.config import settings
from app.db import db_conn

router = APIRouter(prefix="/api", tags=["commerce"])


class AddCartItemRequest(BaseModel):
    dish_id: str
    quantity: int = Field(default=1, ge=1, le=20)
    exclude_allergens: list[str] = Field(default_factory=list)


class UpdateCartItemRequest(BaseModel):
    quantity: int = Field(..., ge=0, le=20)


@router.get("/search")
def api_search_restaurants(
    query: str | None = None,
    cuisine: str | None = None,
    veg_only: bool = False,
    max_price: int | None = None,
    min_rating: float | None = None,
    max_eta_minutes: int | None = None,
    min_spice: int | None = Query(default=None, ge=0, le=5),
    max_spice: int | None = Query(default=None, ge=0, le=5),
    exclude_allergens: list[str] = Query(default_factory=list),
    limit: int = Query(default=5, ge=1, le=10),
    user: dict[str, Any] = Depends(get_current_user),
) -> dict[str, Any]:
    with db_conn() as conn:
        return search_restaurants(
            conn,
            user,
            query=query,
            cuisine=cuisine,
            veg_only=veg_only,
            max_price=max_price,
            min_rating=min_rating,
            max_eta_minutes=max_eta_minutes,
            min_spice=min_spice,
            max_spice=max_spice,
            exclude_allergens=exclude_allergens,
            limit=limit,
            enforce_open_hours=settings.ENFORCE_OPEN_HOURS,
        )


@router.get("/restaurants/{restaurant_id}/menu")
def api_get_menu(
    restaurant_id: str,
    user: dict[str, Any] = Depends(get_current_user),
) -> dict[str, Any]:
    with db_conn() as conn:
        return get_menu(
            conn,
            user,
            restaurant_id,
            enforce_open_hours=settings.ENFORCE_OPEN_HOURS,
        )


@router.get("/cart")
def api_view_cart(user: dict[str, Any] = Depends(get_current_user)) -> dict[str, Any]:
    with db_conn() as conn:
        return view_cart(conn, user)


@router.post("/cart/items")
def api_add_cart_item(
    payload: AddCartItemRequest,
    user: dict[str, Any] = Depends(get_current_user),
) -> dict[str, Any]:
    with db_conn() as conn:
        return add_to_cart(
            conn,
            user,
            payload.dish_id,
            quantity=payload.quantity,
            exclude_allergens=payload.exclude_allergens,
            enforce_open_hours=settings.ENFORCE_OPEN_HOURS,
        )


@router.patch("/cart/items/{dish_id}")
def api_update_cart_item(
    dish_id: str,
    payload: UpdateCartItemRequest,
    user: dict[str, Any] = Depends(get_current_user),
) -> dict[str, Any]:
    with db_conn() as conn:
        return update_cart_item(conn, user, dish_id, payload.quantity)


@router.delete("/cart")
def api_clear_cart(user: dict[str, Any] = Depends(get_current_user)) -> dict[str, Any]:
    with db_conn() as conn:
        return clear_cart(conn, user)
