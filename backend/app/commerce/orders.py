"""Order preview, transactional place_order (7 steps), track, cancel, and fingerprint."""

from datetime import datetime, timedelta, timezone
import hashlib
import json
import secrets
from typing import Any

from app.commerce.geo import eta_minutes, haversine_km
from app.commerce.guards import dish_block_reasons
from app.commerce.simulator import status_at

CONFIRMATION_TTL_MINUTES = 10
HIGH_VALUE_THRESHOLD = 2000


def cart_fingerprint(
    restaurant_id: str,
    items: list[dict[str, Any]],
    user_lat: float,
    user_lng: float,
) -> str:
    """SHA-256 fingerprint of sorted dish_id:qty:price + restaurant_id + user lat/lng."""
    item_parts = sorted(
        f"{it['dish_id']}:{int(it['qty'])}:{int(it['unit_price'])}" for it in items
    )
    raw = "|".join(
        [
            restaurant_id,
            ",".join(item_parts),
            f"{float(user_lat):.6f}",
            f"{float(user_lng):.6f}",
        ]
    )
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _load_cart_for_order(conn: Any, user_id: str) -> tuple[dict[str, Any] | None, list[dict[str, Any]]]:
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT c.restaurant_id, c.session_allergens,
                   r.id AS rest_id, r.name AS rest_name, r.city AS rest_city,
                   r.lat AS rest_lat, r.lng AS rest_lng,
                   r.is_open AS rest_is_open, r.open_hours AS rest_open_hours,
                   r.opens_at AS rest_opens_at, r.closes_at AS rest_closes_at
            FROM carts c
            JOIN restaurants r ON r.id = c.restaurant_id
            WHERE c.user_id = %s
            """,
            (user_id,),
        )
        rest = cur.fetchone()
        if not rest:
            return None, []

        cur.execute(
            """
            SELECT ci.dish_id, ci.qty, d.name, d.price AS unit_price,
                   d.prep_minutes, d.veg_type, d.jain_friendly, d.allergens
            FROM cart_items ci
            JOIN dishes d ON d.id = ci.dish_id
            WHERE ci.user_id = %s
            ORDER BY ci.dish_id
            """,
            (user_id,),
        )
        items = [dict(r) for r in cur.fetchall()]
    return dict(rest), items


def _check_all_items(
    items: list[dict[str, Any]],
    rest: dict[str, Any],
    user: dict[str, Any],
    session_allergens: list[str],
    enforce_open_hours: bool,
    now_ist: datetime | None,
) -> list[str]:
    restaurant = {
        "id": rest["rest_id"],
        "name": rest["rest_name"],
        "city": rest["rest_city"],
        "is_open": rest["rest_is_open"],
        "open_hours": rest["rest_open_hours"],
        "opens_at": rest["rest_opens_at"],
        "closes_at": rest["rest_closes_at"],
    }
    failures: list[str] = []
    for item in items:
        reasons = dish_block_reasons(
            item,
            restaurant,
            user,
            extra_allergens=session_allergens,
            enforce_open_hours=enforce_open_hours,
            now_ist=now_ist,
        )
        if reasons:
            failures.append(f"{item['name']}: {'; '.join(reasons)}")
    return failures


def preview_order(
    conn: Any,
    user: dict[str, Any],
    *,
    budget_limit: int | None = None,
    enforce_open_hours: bool = False,
    now_ist: datetime | None = None,
    now: datetime | None = None,
) -> dict[str, Any]:
    """Re-run all guards on the cart and issue a single-use 10-minute confirmation id."""
    rest, items = _load_cart_for_order(conn, user["id"])
    if not rest or not items:
        return {
            "ok": False,
            "error_code": "EMPTY_CART",
            "message": "Your cart is empty.",
        }

    session_allergens = list(rest.get("session_allergens") or [])
    guard_failures = _check_all_items(
        items, rest, user, session_allergens, enforce_open_hours, now_ist
    )
    if guard_failures:
        return {
            "ok": False,
            "error_code": "GUARD_FAILED",
            "message": f"Order preview blocked: {' | '.join(guard_failures)}",
        }

    total = sum(int(it["unit_price"]) * int(it["qty"]) for it in items)
    dist_km = haversine_km(
        float(user["lat"]),
        float(user["lng"]),
        float(rest["rest_lat"]),
        float(rest["rest_lng"]),
    )
    prep_max = max(int(it["prep_minutes"]) for it in items)
    eta = eta_minutes(prep_max, dist_km)

    if budget_limit is not None and total > int(budget_limit):
        return {
            "ok": False,
            "error_code": "OVER_BUDGET",
            "message": f"Cart total ₹{total} exceeds your budget limit of ₹{budget_limit}.",
        }

    needs_high_value_ack = total > HIGH_VALUE_THRESHOLD
    over_default_budget = total > int(user.get("default_budget", 500))
    fp = cart_fingerprint(rest["rest_id"], items, float(user["lat"]), float(user["lng"]))

    confirmation_id = "cnf_" + secrets.token_urlsafe(12)[:16]
    current_time = now if now is not None else datetime.now(timezone.utc)
    expires_at = current_time + timedelta(minutes=CONFIRMATION_TTL_MINUTES)

    with conn.cursor() as cur:
        cur.execute(
            """
            INSERT INTO order_previews (
                id, user_id, fingerprint, total, eta_minutes,
                needs_high_value_ack, expires_at
            ) VALUES (%s, %s, %s, %s, %s, %s, %s)
            """,
            (
                confirmation_id,
                user["id"],
                fp,
                total,
                eta,
                needs_high_value_ack,
                expires_at,
            ),
        )

    deliver_to = {
        "address_line": user["address_line"],
        "city": user["city"],
        "lat": float(user["lat"]),
        "lng": float(user["lng"]),
    }

    checks = [
        {"name": "allergens", "passed": True, "detail": "No allergen conflicts."},
        {"name": "diet", "passed": True, "detail": f"Matches {user['diet']} diet."},
        {"name": "restaurant_open", "passed": True, "detail": f"{rest['rest_name']} is open."},
        {"name": "city", "passed": True, "detail": f"Delivers within {user['city']}."},
        {
            "name": "budget",
            "passed": not over_default_budget,
            "detail": (
                f"Total ₹{total} is within default budget ₹{user['default_budget']}."
                if not over_default_budget
                else f"Warning: total ₹{total} exceeds default budget ₹{user['default_budget']}."
            ),
        },
        {
            "name": "high_value",
            "passed": not needs_high_value_ack,
            "detail": (
                f"Total ₹{total} is ₹{HIGH_VALUE_THRESHOLD} or under."
                if not needs_high_value_ack
                else f"Total ₹{total} exceeds ₹{HIGH_VALUE_THRESHOLD}; explicit amount ack required."
            ),
        },
    ]

    snapshot_items = [
        {
            "dish_id": it["dish_id"],
            "name": it["name"],
            "qty": int(it["qty"]),
            "unit_price": int(it["unit_price"]),
            "line_total": int(it["unit_price"]) * int(it["qty"]),
        }
        for it in items
    ]

    return {
        "ok": True,
        "message": (
            f"Preview ready: ₹{total}, ETA {eta} min."
            + (" High-value confirmation required." if needs_high_value_ack else "")
        ),
        "confirmation_id": confirmation_id,
        "expires_at": expires_at.isoformat(),
        "items": snapshot_items,
        "total": total,
        "eta_minutes": eta,
        "deliver_to": deliver_to,
        "checks": checks,
        "needs_high_value_ack": needs_high_value_ack,
        "over_default_budget": over_default_budget,
    }


def place_order(
    conn: Any,
    user: dict[str, Any],
    confirmation_id: str,
    *,
    high_value_ack_total: int | None = None,
    sim_speed: int = 6,
    enforce_open_hours: bool = False,
    now_ist: datetime | None = None,
    now: datetime | None = None,
) -> dict[str, Any]:
    """Place an order using the exact 7 transactional steps in PLAN.md Part 3.6."""
    current_time = now if now is not None else datetime.now(timezone.utc)

    with conn.cursor() as cur:
        # Step 1: Lock preview row belonging to this user.
        cur.execute(
            """
            SELECT id, user_id, fingerprint, total, eta_minutes,
                   needs_high_value_ack, expires_at, used_at, order_id
            FROM order_previews
            WHERE id = %s AND user_id = %s
            FOR UPDATE
            """,
            (confirmation_id, user["id"]),
        )
        preview = cur.fetchone()
        if not preview:
            return {
                "ok": False,
                "error_code": "CONFIRMATION_INVALID",
                "message": "Invalid confirmation id. Call preview_order first.",
            }

        # Step 2: Idempotent reuse returns the existing order.
        if preview["used_at"] is not None and preview["order_id"] is not None:
            cur.execute(
                """
                SELECT id::text, total, eta_minutes, prep_minutes, placed_at,
                       sim_speed, cancelled_at
                FROM orders
                WHERE id = %s AND user_id = %s
                """,
                (preview["order_id"], user["id"]),
            )
            existing = cur.fetchone()
            st = status_at(existing, now=current_time)
            return {
                "ok": True,
                "message": "Order was already placed with this confirmation id.",
                "order_id": existing["id"],
                "status": st["status"],
                "eta_minutes": int(existing["eta_minutes"]),
                "total": int(existing["total"]),
                "already_placed": True,
            }

        # Step 3: Expiry check.
        expires_at = preview["expires_at"]
        if expires_at.tzinfo is None:
            expires_at = expires_at.replace(tzinfo=timezone.utc)
        if expires_at < current_time:
            return {
                "ok": False,
                "error_code": "CONFIRMATION_EXPIRED",
                "message": "Confirmation id expired. Please preview the order again.",
            }

        # Step 4: Recompute cart fingerprint.
        rest, items = _load_cart_for_order(conn, user["id"])
        if not rest or not items:
            return {
                "ok": False,
                "error_code": "CART_CHANGED",
                "message": "Cart changed after preview. Please preview again.",
            }
        fp = cart_fingerprint(rest["rest_id"], items, float(user["lat"]), float(user["lng"]))
        if fp != preview["fingerprint"]:
            return {
                "ok": False,
                "error_code": "CART_CHANGED",
                "message": "Cart changed after preview. Please preview again.",
            }

        # Step 5: High-value acknowledgement check.
        total = int(preview["total"])
        if preview["needs_high_value_ack"] and high_value_ack_total != total:
            return {
                "ok": False,
                "error_code": "HIGH_VALUE_ACK_REQUIRED",
                "message": (
                    f"Order total ₹{total} exceeds ₹{HIGH_VALUE_THRESHOLD}. "
                    f"Pass high_value_ack_total={total} after explicit user confirmation."
                ),
            }

        # Step 6: Re-run dish_block_reasons on every item.
        session_allergens = list(rest.get("session_allergens") or [])
        guard_failures = _check_all_items(
            items, rest, user, session_allergens, enforce_open_hours, now_ist
        )
        if guard_failures:
            return {
                "ok": False,
                "error_code": "GUARD_FAILED",
                "message": f"Order blocked: {' | '.join(guard_failures)}",
            }

        # Step 7: Insert order snapshot, mark preview used, clear cart.
        prep_max = max(int(it["prep_minutes"]) for it in items)
        dist_km = haversine_km(
            float(user["lat"]),
            float(user["lng"]),
            float(rest["rest_lat"]),
            float(rest["rest_lng"]),
        )
        eta = eta_minutes(prep_max, dist_km)

        snapshot_items = [
            {
                "dish_id": it["dish_id"],
                "name": it["name"],
                "qty": int(it["qty"]),
                "unit_price": int(it["unit_price"]),
            }
            for it in items
        ]
        deliver_to = {
            "address_line": user["address_line"],
            "city": user["city"],
            "lat": float(user["lat"]),
            "lng": float(user["lng"]),
        }

        cur.execute(
            """
            INSERT INTO orders (
                user_id, restaurant_id, items, total, eta_minutes, prep_minutes,
                deliver_to, confirmation_id, placed_at, sim_speed
            ) VALUES (
                %s, %s, %s::jsonb, %s, %s, %s,
                %s::jsonb, %s, %s, %s
            )
            RETURNING id::text
            """,
            (
                user["id"],
                rest["rest_id"],
                json.dumps(snapshot_items),
                total,
                eta,
                prep_max,
                json.dumps(deliver_to),
                confirmation_id,
                current_time,
                int(sim_speed),
            ),
        )
        order_id = cur.fetchone()["id"]

        cur.execute(
            "UPDATE order_previews SET used_at = %s, order_id = %s WHERE id = %s",
            (current_time, order_id, confirmation_id),
        )
        cur.execute("DELETE FROM cart_items WHERE user_id = %s", (user["id"],))
        cur.execute(
            "UPDATE carts SET restaurant_id = NULL, updated_at = now() WHERE user_id = %s",
            (user["id"],),
        )

    return {
        "ok": True,
        "message": f"Order placed! Total ₹{total}, ETA {eta} min.",
        "order_id": order_id,
        "status": "PLACED",
        "eta_minutes": eta,
        "total": total,
        "deliver_to": deliver_to,
        "already_placed": False,
    }


def track_order(
    conn: Any,
    user: dict[str, Any],
    order_id: str | None = None,
    *,
    now: datetime | None = None,
) -> dict[str, Any]:
    """Track an order by id (or the user's latest order). Always scoped to user_id."""
    with conn.cursor() as cur:
        if order_id:
            cur.execute(
                """
                SELECT id::text, restaurant_id, items, total, eta_minutes,
                       prep_minutes, deliver_to, placed_at, sim_speed, cancelled_at
                FROM orders
                WHERE id = %s AND user_id = %s
                """,
                (order_id, user["id"]),
            )
        else:
            cur.execute(
                """
                SELECT id::text, restaurant_id, items, total, eta_minutes,
                       prep_minutes, deliver_to, placed_at, sim_speed, cancelled_at
                FROM orders
                WHERE user_id = %s
                ORDER BY placed_at DESC
                LIMIT 1
                """,
                (user["id"],),
            )
        row = cur.fetchone()

    if not row:
        return {
            "ok": False,
            "error_code": "NOT_FOUND",
            "message": "Order not found.",
        }

    st = status_at(row, now=now)
    return {
        "ok": True,
        "message": f"Order status: {st['status']}.",
        "order_id": row["id"],
        "restaurant_id": row["restaurant_id"],
        "items": row["items"],
        "total": int(row["total"]),
        "deliver_to": row["deliver_to"],
        **st,
    }


def cancel_order(
    conn: Any,
    user: dict[str, Any],
    order_id: str,
    *,
    now: datetime | None = None,
) -> dict[str, Any]:
    """Cancel an order only while its simulated status is PLACED or ACCEPTED."""
    current_time = now if now is not None else datetime.now(timezone.utc)

    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT id::text, eta_minutes, prep_minutes, placed_at, sim_speed, cancelled_at
            FROM orders
            WHERE id = %s AND user_id = %s
            FOR UPDATE
            """,
            (order_id, user["id"]),
        )
        row = cur.fetchone()

        if not row:
            return {
                "ok": False,
                "error_code": "NOT_FOUND",
                "message": "Order not found.",
            }

        st = status_at(row, now=current_time)
        if not st["can_cancel"]:
            return {
                "ok": False,
                "error_code": "TOO_LATE",
                "message": f"Cannot cancel order in status {st['status']}.",
            }

        cur.execute(
            "UPDATE orders SET cancelled_at = %s WHERE id = %s AND user_id = %s",
            (current_time, order_id, user["id"]),
        )

    return {
        "ok": True,
        "message": "Order cancelled.",
        "order_id": order_id,
        "status": "CANCELLED",
        "can_cancel": False,
    }


def list_orders(
    conn: Any,
    user: dict[str, Any],
    *,
    now: datetime | None = None,
) -> dict[str, Any]:
    """List recent orders for the authenticated user."""
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT id::text, restaurant_id, items, total, eta_minutes,
                   prep_minutes, deliver_to, placed_at, sim_speed, cancelled_at
            FROM orders
            WHERE user_id = %s
            ORDER BY placed_at DESC
            LIMIT 20
            """,
            (user["id"],),
        )
        rows = cur.fetchall()

    orders = []
    for row in rows:
        st = status_at(row, now=now)
        orders.append(
            {
                "order_id": row["id"],
                "restaurant_id": row["restaurant_id"],
                "items": row["items"],
                "total": int(row["total"]),
                "eta_minutes": int(row["eta_minutes"]),
                "deliver_to": row["deliver_to"],
                "placed_at": row["placed_at"].isoformat(),
                **st,
            }
        )
    return {"ok": True, "orders": orders}
