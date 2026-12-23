from typing import Any

from fastapi import APIRouter, Depends, HTTPException, status

from app.auth import get_current_user
from app.db import db_conn
from app.schemas import ProfileResponse, ProfileUpdateRequest, resolve_locality

router = APIRouter(prefix="/api", tags=["profile"])


@router.get("/profile", response_model=ProfileResponse)
def get_profile(user: dict[str, Any] = Depends(get_current_user)) -> ProfileResponse:
    """Return the authenticated user's profile."""
    return ProfileResponse(**user)


@router.put("/profile", response_model=ProfileResponse)
def update_profile(
    payload: ProfileUpdateRequest,
    user: dict[str, Any] = Depends(get_current_user),
) -> ProfileResponse:
    """Update mutable profile fields for the authenticated user."""
    city = payload.city if payload.city is not None else user["city"]
    address_line = user["address_line"]
    lat = float(user["lat"])
    lng = float(user["lng"])

    if payload.locality is not None:
        try:
            loc = resolve_locality(city, payload.locality)
        except ValueError as exc:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=str(exc),
            ) from exc
        address_line = f"{loc['name']}, {city}"
        lat = float(loc["lat"])
        lng = float(loc["lng"])
    elif payload.city is not None and payload.city != user["city"]:
        # Changing city requires specifying a locality in the new city.
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Please provide a locality when changing city.",
        )

    name = payload.name.strip() if payload.name is not None else user["name"]
    diet = payload.diet if payload.diet is not None else user["diet"]
    allergens = (
        list(payload.allergens) if payload.allergens is not None else list(user["allergens"])
    )
    default_budget = (
        payload.default_budget
        if payload.default_budget is not None
        else int(user["default_budget"])
    )

    with db_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                UPDATE users
                SET name = %s,
                    city = %s,
                    address_line = %s,
                    lat = %s,
                    lng = %s,
                    diet = %s::diet_t,
                    allergens = %s,
                    default_budget = %s
                WHERE id = %s
                RETURNING id::text, email, name, city, address_line, lat, lng,
                          diet::text AS diet, allergens, default_budget, is_eval
                """,
                (
                    name,
                    city,
                    address_line,
                    lat,
                    lng,
                    diet,
                    allergens,
                    default_budget,
                    user["id"],
                ),
            )
            updated = cur.fetchone()

    return ProfileResponse(**updated)
