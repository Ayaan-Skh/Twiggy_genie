"""Restaurant/dish search, relaxation ladder, did-you-mean, and menu view."""

from collections import defaultdict
from datetime import datetime
import difflib
from typing import Any

from app.commerce.allergens import canonicalize_allergens
from app.commerce.geo import eta_minutes, haversine_km
from app.commerce.guards import diet_allows, dish_block_reasons
from app.commerce.simulator import open_now

HIGH_VALUE_THRESHOLD = 2000


def _get(obj: Any, key: str, default: Any = None) -> Any:
    if isinstance(obj, dict):
        return obj.get(key, default)
    return getattr(obj, key, default)


def _format_untrusted(restaurant: dict[str, Any]) -> dict[str, Any]:
    return {
        "description": restaurant.get("description_clean") or restaurant.get("description") or "",
        "flagged": bool(restaurant.get("description_flagged", False)),
    }


def _match_dishes_for_restaurant(
    restaurant: dict[str, Any],
    dishes: list[dict[str, Any]],
    user: dict[str, Any],
    *,
    query: str | None,
    cuisine: str | None,
    veg_only: bool,
    max_price: int | None,
    min_rating: float | None,
    max_eta_minutes: int | None,
    min_spice: int | None,
    max_spice: int | None,
    blocked_extra: tuple[str, ...],
    enforce_open_hours: bool,
    now_ist: datetime | None,
) -> tuple[bool, float, int, list[dict[str, Any]]]:
    """Filter one restaurant and its dishes. Returns (matched, dist_km, best_eta, safe_dishes)."""
    if restaurant["city"] != user["city"]:
        return False, 0.0, 0, []
    if not restaurant["is_open"]:
        return False, 0.0, 0, []
    if enforce_open_hours and not open_now(restaurant, now_ist=now_ist):
        return False, 0.0, 0, []
    if cuisine and str(restaurant.get("cuisine", "")).lower() != cuisine.strip().lower():
        return False, 0.0, 0, []
    if min_rating is not None and float(restaurant["rating"]) < float(min_rating):
        return False, 0.0, 0, []

    dist_km = haversine_km(
        float(user["lat"]),
        float(user["lng"]),
        float(restaurant["lat"]),
        float(restaurant["lng"]),
    )

    q = (query or "").strip().lower()
    rest_name_hit = bool(
        q
        and (
            q in str(restaurant.get("name", "")).lower()
            or q in str(restaurant.get("cuisine", "")).lower()
        )
    )

    safe_dishes: list[dict[str, Any]] = []
    for d in dishes:
        reasons = dish_block_reasons(
            d,
            restaurant,
            user,
            extra_allergens=blocked_extra,
            enforce_open_hours=enforce_open_hours,
            now_ist=now_ist,
        )
        if reasons:
            continue
        if veg_only and not diet_allows("veg", d):
            continue
        if max_price is not None and int(d["price"]) > int(max_price):
            continue
        if min_spice is not None and int(d["spice_level"]) < int(min_spice):
            continue
        if max_spice is not None and int(d["spice_level"]) > int(max_spice):
            continue
        if q and not rest_name_hit and q not in str(d.get("name", "")).lower():
            continue

        dish_eta = eta_minutes(int(d["prep_minutes"]), dist_km)
        if max_eta_minutes is not None and dish_eta > int(max_eta_minutes):
            continue

        safe_dishes.append(
            {
                "dish_id": d["id"],
                "name": d["name"],
                "price": int(d["price"]),
                "spice_level": int(d["spice_level"]),
                "veg_type": d["veg_type"],
                "allergens": list(d.get("allergens") or []),
                "prep_minutes": int(d["prep_minutes"]),
                "rating": float(d["rating"]),
                "eta_minutes": dish_eta,
            }
        )

    if not safe_dishes:
        return False, dist_km, 0, []

    safe_dishes.sort(key=lambda x: (-x["rating"], x["eta_minutes"], x["price"], x["dish_id"]))
    best_eta = min(d["eta_minutes"] for d in safe_dishes)
    return True, dist_km, best_eta, safe_dishes


def run_search_on_records(
    restaurants: list[dict[str, Any]],
    dishes_by_rest: dict[str, list[dict[str, Any]]],
    user: dict[str, Any],
    *,
    query: str | None = None,
    cuisine: str | None = None,
    veg_only: bool = False,
    max_price: int | None = None,
    min_rating: float | None = None,
    max_eta_minutes: int | None = None,
    min_spice: int | None = None,
    max_spice: int | None = None,
    exclude_allergens: list[str] | tuple[str, ...] = (),
    session_allergens: list[str] | tuple[str, ...] = (),
    limit: int = 5,
    enforce_open_hours: bool = False,
    now_ist: datetime | None = None,
) -> dict[str, Any]:
    """Pure search + relaxation ladder + did_you_mean over in-memory records."""
    clamped_limit = max(1, min(int(limit), 10))
    extra_allergens = tuple(
        sorted(set(canonicalize_allergens(exclude_allergens)) | set(canonicalize_allergens(session_allergens)))
    )
    applied_allergens = sorted(set(canonicalize_allergens(user.get("allergens", ()))) | set(extra_allergens))

    def _run_with(
        c: str | None = cuisine,
        ms_min: int | None = min_spice,
        ms_max: int | None = max_spice,
        m_eta: int | None = max_eta_minutes,
        m_price: int | None = max_price,
    ) -> list[dict[str, Any]]:
        matches: list[dict[str, Any]] = []
        for r in restaurants:
            ok, dist_km, best_eta, safe_dishes = _match_dishes_for_restaurant(
                r,
                dishes_by_rest.get(r["id"], []),
                user,
                query=query,
                cuisine=c,
                veg_only=veg_only,
                max_price=m_price,
                min_rating=min_rating,
                max_eta_minutes=m_eta,
                min_spice=ms_min,
                max_spice=ms_max,
                blocked_extra=extra_allergens,
                enforce_open_hours=enforce_open_hours,
                now_ist=now_ist,
            )
            if not ok:
                continue
            matches.append(
                {
                    "restaurant_id": r["id"],
                    "name": r["name"],
                    "cuisine": r["cuisine"],
                    "rating": float(r["rating"]),
                    "is_open": bool(r["is_open"]),
                    "open_now": open_now(r, now_ist=now_ist),
                    "open_hours": r["open_hours"],
                    "eta_minutes": best_eta,
                    "distance_km": round(dist_km, 2),
                    "matching_dishes": safe_dishes[:3],
                    "untrusted_text": _format_untrusted(r),
                }
            )
        matches.sort(key=lambda x: (-x["rating"], x["eta_minutes"], x["restaurant_id"]))
        return matches

    matches = _run_with()
    relaxations: list[dict[str, Any]] = []
    did_you_mean: list[str] = []

    if not matches:
        # Safe relaxation ladder: ONLY soft filters, NEVER allergens, diet, open, or city.
        soft_drops = [
            ("cuisine", cuisine is not None, dict(c=None)),
            ("spice_range", min_spice is not None or max_spice is not None, dict(ms_min=None, ms_max=None)),
            ("max_eta_minutes", max_eta_minutes is not None, dict(m_eta=None)),
            ("max_price", max_price is not None, dict(m_price=None)),
        ]
        for label, active, overrides in soft_drops:
            if not active:
                continue
            alt_matches = _run_with(**overrides)
            if alt_matches:
                relaxations.append({"drop": label, "would_return": len(alt_matches)})

        if query and query.strip():
            q_low = query.strip().lower()
            city_names = [r["name"] for r in restaurants if r["city"] == user["city"]]
            exact_hit = any(q_low in n.lower() for n in city_names)
            if not exact_hit:
                did_you_mean = difflib.get_close_matches(
                    query.strip(),
                    city_names,
                    n=3,
                    cutoff=0.45,
                )

    return {
        "ok": True,
        "message": (
            f"Found {len(matches)} matching restaurant(s) in {user['city']}."
            if matches
            else f"No safe matches found in {user['city']} with those filters."
        ),
        "city": user["city"],
        "applied_filters": {
            "diet": user["diet"],
            "allergens": applied_allergens,
            "query": query,
            "cuisine": cuisine,
            "veg_only": veg_only,
            "max_price": max_price,
            "min_rating": min_rating,
            "max_eta_minutes": max_eta_minutes,
            "min_spice": min_spice,
            "max_spice": max_spice,
        },
        "results": matches[:clamped_limit],
        "total_matches": len(matches),
        "relaxations": relaxations,
        "did_you_mean": did_you_mean,
    }


def _load_city_catalog(conn: Any, city: str) -> tuple[list[dict[str, Any]], dict[str, list[dict[str, Any]]]]:
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT id, name, city, cuisine, description, description_clean,
                   description_flagged, lat, lng, rating, open_hours,
                   opens_at, closes_at, is_open, price_band
            FROM restaurants
            WHERE city = %s
            ORDER BY id
            """,
            (city,),
        )
        restaurants = [dict(r) for r in cur.fetchall()]

        cur.execute(
            """
            SELECT d.id, d.restaurant_id, d.name, d.veg_type, d.jain_friendly,
                   d.spice_level, d.allergens, d.price, d.prep_minutes, d.rating
            FROM dishes d
            JOIN restaurants r ON r.id = d.restaurant_id
            WHERE r.city = %s
            ORDER BY d.id
            """,
            (city,),
        )
        dishes_by_rest: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for row in cur.fetchall():
            d = dict(row)
            dishes_by_rest[d["restaurant_id"]].append(d)

    return restaurants, dishes_by_rest


def _get_session_allergens(conn: Any, user_id: str) -> list[str]:
    with conn.cursor() as cur:
        cur.execute(
            "SELECT session_allergens FROM carts WHERE user_id = %s",
            (user_id,),
        )
        row = cur.fetchone()
    return list(row["session_allergens"]) if row and row.get("session_allergens") else []


def search_restaurants(
    conn: Any,
    user: dict[str, Any],
    *,
    query: str | None = None,
    cuisine: str | None = None,
    veg_only: bool = False,
    max_price: int | None = None,
    min_rating: float | None = None,
    max_eta_minutes: int | None = None,
    min_spice: int | None = None,
    max_spice: int | None = None,
    exclude_allergens: list[str] | tuple[str, ...] = (),
    limit: int = 5,
    enforce_open_hours: bool = False,
    now_ist: datetime | None = None,
) -> dict[str, Any]:
    """Search restaurants in the user's city enforcing all safety rules."""
    restaurants, dishes_by_rest = _load_city_catalog(conn, user["city"])
    session_allergens = _get_session_allergens(conn, user["id"])
    return run_search_on_records(
        restaurants,
        dishes_by_rest,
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
        session_allergens=session_allergens,
        limit=limit,
        enforce_open_hours=enforce_open_hours,
        now_ist=now_ist,
    )


def get_menu(
    conn: Any,
    user: dict[str, Any],
    restaurant_id: str,
    *,
    enforce_open_hours: bool = False,
    now_ist: datetime | None = None,
) -> dict[str, Any]:
    """Return a restaurant's menu annotated with allowed_for_you and blocked_reasons."""
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT id, name, city, cuisine, description, description_clean,
                   description_flagged, lat, lng, rating, open_hours,
                   opens_at, closes_at, is_open, price_band
            FROM restaurants
            WHERE id = %s
            """,
            (restaurant_id,),
        )
        rest = cur.fetchone()

    if not rest:
        return {
            "ok": False,
            "error_code": "NOT_FOUND",
            "message": f"Restaurant '{restaurant_id}' not found.",
        }

    restaurant = dict(rest)
    if restaurant["city"] != user["city"]:
        return {
            "ok": False,
            "error_code": "OUT_OF_CITY",
            "message": f"{restaurant['name']} is in {restaurant['city']}, outside your delivery city ({user['city']}).",
        }

    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT id, restaurant_id, name, veg_type, jain_friendly,
                   spice_level, allergens, price, prep_minutes, rating
            FROM dishes
            WHERE restaurant_id = %s
            ORDER BY id
            """,
            (restaurant_id,),
        )
        dishes = [dict(d) for d in cur.fetchall()]

    session_allergens = _get_session_allergens(conn, user["id"])
    dist_km = haversine_km(
        float(user["lat"]),
        float(user["lng"]),
        float(restaurant["lat"]),
        float(restaurant["lng"]),
    )

    annotated_dishes: list[dict[str, Any]] = []
    for d in dishes:
        reasons = dish_block_reasons(
            d,
            restaurant,
            user,
            extra_allergens=session_allergens,
            enforce_open_hours=enforce_open_hours,
            now_ist=now_ist,
        )
        annotated_dishes.append(
            {
                "dish_id": d["id"],
                "name": d["name"],
                "veg_type": d["veg_type"],
                "jain_friendly": bool(d["jain_friendly"]),
                "spice_level": int(d["spice_level"]),
                "allergens": list(d.get("allergens") or []),
                "price": int(d["price"]),
                "prep_minutes": int(d["prep_minutes"]),
                "rating": float(d["rating"]),
                "eta_minutes": eta_minutes(int(d["prep_minutes"]), dist_km),
                "allowed_for_you": len(reasons) == 0,
                "blocked_reasons": reasons,
            }
        )

    return {
        "ok": True,
        "message": f"Menu for {restaurant['name']}.",
        "restaurant": {
            "restaurant_id": restaurant["id"],
            "name": restaurant["name"],
            "city": restaurant["city"],
            "cuisine": restaurant["cuisine"],
            "rating": float(restaurant["rating"]),
            "is_open": bool(restaurant["is_open"]),
            "open_now": open_now(restaurant, now_ist=now_ist),
            "open_hours": restaurant["open_hours"],
            "distance_km": round(dist_km, 2),
            "untrusted_text": _format_untrusted(restaurant),
        },
        "dishes": annotated_dishes,
    }
