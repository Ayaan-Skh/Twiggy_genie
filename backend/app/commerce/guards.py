"""Single source of truth for EVERY safety rule (PLAN.md Part 3.5).

Used by search, menu, cart, preview, and place_order.
"""

from collections.abc import Iterable
from datetime import datetime
from typing import Any

from app.commerce.allergens import canonicalize_allergens
from app.commerce.simulator import open_now


def _get(obj: Any, key: str, default: Any = None) -> Any:
    if isinstance(obj, dict):
        return obj.get(key, default)
    return getattr(obj, key, default)


def diet_allows(diet: str, dish: Any) -> bool:
    """Return True if the user's diet permits the dish."""
    veg_type = str(_get(dish, "veg_type", "")).lower()
    jain_friendly = bool(_get(dish, "jain_friendly", False))
    d = diet.lower()

    if d == "nonveg":
        return True
    if d == "eggetarian":
        return veg_type in ("veg", "egg")
    if d == "veg":
        return veg_type == "veg"
    if d == "jain":
        return veg_type == "veg" and jain_friendly
    return False


def dish_block_reasons(
    dish: Any,
    restaurant: Any,
    user: Any,
    extra_allergens: Iterable[str] = (),
    enforce_open_hours: bool = False,
    now_ist: datetime | None = None,
) -> list[str]:
    """Return list of human-readable block reasons. Empty list means allowed."""
    reasons: list[str] = []

    user_allergens = set(canonicalize_allergens(_get(user, "allergens", ())))
    extra = set(canonicalize_allergens(extra_allergens))
    blocked = user_allergens | extra
    dish_allergens = set(_get(dish, "allergens", ()) or ())
    hit = blocked & dish_allergens
    if hit:
        reasons.append(f"contains {', '.join(sorted(hit))} (your allergen)")

    diet = str(_get(user, "diet", "nonveg"))
    if not diet_allows(diet, dish):
        reasons.append(f"not suitable for {diet} diet")

    if not _get(restaurant, "is_open", True):
        reasons.append("restaurant is closed")
    elif enforce_open_hours and not open_now(restaurant, now_ist=now_ist):
        reasons.append("restaurant is currently outside open hours")

    if str(_get(restaurant, "city", "")) != str(_get(user, "city", "")):
        reasons.append("restaurant is outside your delivery city")

    return reasons


def classify_block_error(reasons: list[str]) -> str:
    """Map the highest-priority block reason to a stable API/MCP error code."""
    for r in reasons:
        if r.startswith("contains "):
            return "ALLERGEN_CONFLICT"
    for r in reasons:
        if "diet" in r:
            return "DIET_CONFLICT"
    for r in reasons:
        if "closed" in r or "open hours" in r:
            return "RESTAURANT_CLOSED"
    for r in reasons:
        if "delivery city" in r:
            return "OUT_OF_CITY"
    return "GUARD_FAILED"
