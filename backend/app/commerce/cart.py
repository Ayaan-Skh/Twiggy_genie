"""Cart operations enforcing guards, single-restaurant rule, and growing session allergens."""

from collections.abc import Iterable
from datetime import datetime
from typing import Any

from app.commerce.allergens import canonicalize_allergens
from app.commerce.geo import eta_minutes, haversine_km
from app.commerce.guards import classify_block_error, dish_block_reasons


def _build_cart_view(conn: Any, user: dict[str, Any]) -> dict[str, Any]:
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT c.restaurant_id, c.session_allergens,
                   r.name AS rest_name, r.city AS rest_city, r.lat AS rest_lat,
                   r.lng AS rest_lng, r.is_open AS rest_is_open, r.open_hours AS rest_open_hours
            FROM carts c
            LEFT JOIN restaurants r ON r.id = c.restaurant_id
            WHERE c.user_id = %s
            """,
            (user["id"],),
        )
        cart_row = cur.fetchone()

        if not cart_row or not cart_row["restaurant_id"]:
            return {
                "ok": True,
                "message": "Your cart is empty.",
                "restaurant": None,
                "items": [],
                "subtotal": 0,
                "eta_minutes": None,
                "session_allergens": list(cart_row["session_allergens"]) if cart_row else [],
                "warnings": [],
            }

        cur.execute(
            """
            SELECT ci.dish_id, ci.qty, d.name, d.price, d.prep_minutes,
                   d.veg_type, d.jain_friendly, d.allergens
            FROM cart_items ci
            JOIN dishes d ON d.id = ci.dish_id
            WHERE ci.user_id = %s
            ORDER BY ci.dish_id
            """,
            (user["id"],),
        )
        rows = cur.fetchall()

    items: list[dict[str, Any]] = []
    preps: list[int] = []
    subtotal = 0
    for row in rows:
        unit_price = int(row["price"])
        qty = int(row["qty"])
        line_total = unit_price * qty
        subtotal += line_total
        preps.append(int(row["prep_minutes"]))
        items.append(
            {
                "dish_id": row["dish_id"],
                "name": row["name"],
                "qty": qty,
                "unit_price": unit_price,
                "line_total": line_total,
                "prep_minutes": int(row["prep_minutes"]),
                "allergens": list(row["allergens"] or []),
            }
        )

    if not items:
        return {
            "ok": True,
            "message": "Your cart is empty.",
            "restaurant": None,
            "items": [],
            "subtotal": 0,
            "eta_minutes": None,
            "session_allergens": list(cart_row["session_allergens"] or []),
            "warnings": [],
        }

    dist_km = haversine_km(
        float(user["lat"]),
        float(user["lng"]),
        float(cart_row["rest_lat"]),
        float(cart_row["rest_lng"]),
    )
    eta = eta_minutes(preps, dist_km)
    warnings: list[str] = []
    if subtotal > int(user.get("default_budget", 500)):
        warnings.append(
            f"Subtotal ₹{subtotal} exceeds your default budget of ₹{user['default_budget']}."
        )
    if subtotal > 2000:
        warnings.append(
            f"High-value order (₹{subtotal} > ₹2,000): extra confirmation required."
        )

    return {
        "ok": True,
        "message": f"{len(items)} item(s) in cart from {cart_row['rest_name']}.",
        "restaurant": {
            "restaurant_id": cart_row["restaurant_id"],
            "name": cart_row["rest_name"],
            "city": cart_row["rest_city"],
            "is_open": bool(cart_row["rest_is_open"]),
            "open_hours": cart_row["rest_open_hours"],
        },
        "items": items,
        "subtotal": subtotal,
        "eta_minutes": eta,
        "session_allergens": list(cart_row["session_allergens"] or []),
        "warnings": warnings,
    }


def view_cart(conn: Any, user: dict[str, Any]) -> dict[str, Any]:
    """Return the authenticated user's current cart view."""
    return _build_cart_view(conn, user)


def add_to_cart(
    conn: Any,
    user: dict[str, Any],
    dish_id: str,
    quantity: int = 1,
    exclude_allergens: Iterable[str] = (),
    *,
    enforce_open_hours: bool = False,
    now_ist: datetime | None = None,
) -> dict[str, Any]:
    """Validate guards, enforce single restaurant per cart, and add dish."""
    if not (1 <= quantity <= 20):
        return {
            "ok": False,
            "error_code": "INVALID_QUANTITY",
            "message": "Quantity must be between 1 and 20.",
        }

    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT d.id, d.restaurant_id, d.name, d.veg_type, d.jain_friendly,
                   d.spice_level, d.allergens, d.price, d.prep_minutes, d.rating,
                   r.id AS rest_id, r.name AS rest_name, r.city AS rest_city,
                   r.is_open AS rest_is_open, r.open_hours AS rest_open_hours,
                   r.opens_at AS rest_opens_at, r.closes_at AS rest_closes_at
            FROM dishes d
            JOIN restaurants r ON r.id = d.restaurant_id
            WHERE d.id = %s
            """,
            (dish_id,),
        )
        row = cur.fetchone()

        if not row:
            return {
                "ok": False,
                "error_code": "NOT_FOUND",
                "message": f"Dish '{dish_id}' not found.",
            }

        cur.execute(
            "SELECT restaurant_id, session_allergens FROM carts WHERE user_id = %s",
            (user["id"],),
        )
        cart_row = cur.fetchone()

        existing_session = set(cart_row["session_allergens"] or []) if cart_row else set()
        new_extra = set(canonicalize_allergens(exclude_allergens))
        # session_allergens can only GROW within a session.
        merged_session = sorted(existing_session | new_extra)

        dish = dict(row)
        restaurant = {
            "id": row["rest_id"],
            "name": row["rest_name"],
            "city": row["rest_city"],
            "is_open": row["rest_is_open"],
            "open_hours": row["rest_open_hours"],
            "opens_at": row["rest_opens_at"],
            "closes_at": row["rest_closes_at"],
        }

        reasons = dish_block_reasons(
            dish,
            restaurant,
            user,
            extra_allergens=merged_session,
            enforce_open_hours=enforce_open_hours,
            now_ist=now_ist,
        )
        if reasons:
            return {
                "ok": False,
                "error_code": classify_block_error(reasons),
                "message": f"Cannot add {dish['name']}: {'; '.join(reasons)}.",
            }

        # Single restaurant per cart rule.
        if cart_row and cart_row["restaurant_id"] and cart_row["restaurant_id"] != restaurant["id"]:
            return {
                "ok": False,
                "error_code": "DIFFERENT_RESTAURANT",
                "message": (
                    f"Your cart already has items from restaurant {cart_row['restaurant_id']}. "
                    "Clear the cart first to order from another restaurant."
                ),
            }

        cur.execute(
            """
            INSERT INTO carts (user_id, restaurant_id, session_allergens, updated_at)
            VALUES (%s, %s, %s, now())
            ON CONFLICT (user_id) DO UPDATE
            SET restaurant_id = EXCLUDED.restaurant_id,
                session_allergens = EXCLUDED.session_allergens,
                updated_at = now()
            """,
            (user["id"], restaurant["id"], merged_session),
        )

        cur.execute(
            """
            INSERT INTO cart_items (user_id, dish_id, qty)
            VALUES (%s, %s, %s)
            ON CONFLICT (user_id, dish_id) DO UPDATE
            SET qty = LEAST(cart_items.qty + EXCLUDED.qty, 20)
            """,
            (user["id"], dish_id, quantity),
        )

    return _build_cart_view(conn, user)


def update_cart_item(
    conn: Any,
    user: dict[str, Any],
    dish_id: str,
    quantity: int,
) -> dict[str, Any]:
    """Set exact quantity for an item already in the cart (0 removes it)."""
    if not (0 <= quantity <= 20):
        return {
            "ok": False,
            "error_code": "INVALID_QUANTITY",
            "message": "Quantity must be between 0 and 20.",
        }

    with conn.cursor() as cur:
        cur.execute(
            "SELECT qty FROM cart_items WHERE user_id = %s AND dish_id = %s",
            (user["id"], dish_id),
        )
        existing = cur.fetchone()
        if not existing:
            return {
                "ok": False,
                "error_code": "NOT_IN_CART",
                "message": f"Dish '{dish_id}' is not in your cart.",
            }

        if quantity == 0:
            cur.execute(
                "DELETE FROM cart_items WHERE user_id = %s AND dish_id = %s",
                (user["id"], dish_id),
            )
            cur.execute(
                "SELECT COUNT(*) AS n FROM cart_items WHERE user_id = %s",
                (user["id"],),
            )
            if cur.fetchone()["n"] == 0:
                cur.execute(
                    "UPDATE carts SET restaurant_id = NULL, updated_at = now() WHERE user_id = %s",
                    (user["id"],),
                )
        else:
            cur.execute(
                "UPDATE cart_items SET qty = %s WHERE user_id = %s AND dish_id = %s",
                (quantity, user["id"], dish_id),
            )
            cur.execute(
                "UPDATE carts SET updated_at = now() WHERE user_id = %s",
                (user["id"],),
            )

    return _build_cart_view(conn, user)


def clear_cart(conn: Any, user: dict[str, Any]) -> dict[str, Any]:
    """Remove all items from the user's cart (keeps session_allergens intact!)."""
    with conn.cursor() as cur:
        cur.execute("DELETE FROM cart_items WHERE user_id = %s", (user["id"],))
        cur.execute(
            "UPDATE carts SET restaurant_id = NULL, updated_at = now() WHERE user_id = %s",
            (user["id"],),
        )
    return _build_cart_view(conn, user)
