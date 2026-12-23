from collections import defaultdict
from datetime import datetime, timedelta, timezone
import json
import os
from pathlib import Path
import uuid

import pytest

from app.commerce.allergens import canonicalize_allergens
from app.commerce.cart import add_to_cart, view_cart
from app.commerce.geo import eta_minutes, haversine_km, travel_minutes
from app.commerce.guards import classify_block_error, diet_allows, dish_block_reasons
from app.commerce.orders import (
    cancel_order,
    cart_fingerprint,
    place_order,
    preview_order,
    track_order,
)
from app.commerce.search import run_search_on_records
from app.commerce.simulator import IST, open_now, status_at
from app.config import settings
from app.db import db_conn

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
HAS_DATASET = (DATA_DIR / "restaurants.json").exists() and (DATA_DIR / "dishes.json").exists()
HAS_DB = bool(settings.DATABASE_URL) and (
    os.getenv("RUN_DB_TESTS") == "1"
    or (Path(__file__).resolve().parent.parent / ".env").exists()
)


# ---------------------------------------------------------------------------
# Pure unit tests (always run — no DB or dataset files required)
# ---------------------------------------------------------------------------


def test_allergen_canonical_map() -> None:
    assert canonicalize_allergens(["nuts"]) == ["peanut", "tree_nut"]
    assert canonicalize_allergens(["moongfali", "anda", "doodh"]) == [
        "dairy",
        "egg",
        "peanut",
    ]
    assert canonicalize_allergens(["jhinga", "paneer", "maida", "kaju", "soya"]) == [
        "dairy",
        "gluten",
        "shellfish",
        "soy",
        "tree_nut",
    ]
    assert canonicalize_allergens(["unknown_spice"]) == []


def test_geo_and_eta_formulas() -> None:
    assert haversine_km(12.9716, 77.5946, 12.9716, 77.5946) == 0.0
    assert travel_minutes(0.0) == 5
    # 5 km * 1.3 / 25 * 60 = 15.6 -> ceil 16 + 5 = 21
    assert travel_minutes(5.0) == 21
    assert eta_minutes([12, 20, 15], 5.0) == 41


def test_guards_diet_allergen_closed_city() -> None:
    open_rest = {"id": "R1", "city": "Bengaluru", "is_open": True, "open_hours": "10:00-23:00"}
    closed_rest = {"id": "R2", "city": "Bengaluru", "is_open": False, "open_hours": "10:00-23:00"}
    other_city_rest = {"id": "R3", "city": "Mumbai", "is_open": True, "open_hours": "10:00-23:00"}

    veg_jain_dish = {"name": "Dal", "veg_type": "veg", "jain_friendly": True, "allergens": []}
    veg_non_jain_dish = {"name": "Aloo Fry", "veg_type": "veg", "jain_friendly": False, "allergens": []}
    egg_dish = {"name": "Egg Roll", "veg_type": "egg", "jain_friendly": False, "allergens": ["egg"]}
    chicken_dish = {"name": "Chicken Curry", "veg_type": "nonveg", "jain_friendly": False, "allergens": []}
    peanut_dish = {"name": "Peanut Chikki", "veg_type": "veg", "jain_friendly": True, "allergens": ["peanut"]}

    # Diet matrix
    assert diet_allows("jain", veg_jain_dish) is True
    assert diet_allows("jain", veg_non_jain_dish) is False
    assert diet_allows("veg", veg_non_jain_dish) is True
    assert diet_allows("veg", egg_dish) is False
    assert diet_allows("eggetarian", egg_dish) is True
    assert diet_allows("eggetarian", chicken_dish) is False
    assert diet_allows("nonveg", chicken_dish) is True

    # Full block reasons
    jain_user = {"diet": "jain", "allergens": ["peanut"], "city": "Bengaluru"}
    assert dish_block_reasons(veg_jain_dish, open_rest, jain_user) == []

    r_peanut = dish_block_reasons(peanut_dish, open_rest, jain_user)
    assert any("peanut" in r for r in r_peanut)
    assert classify_block_error(r_peanut) == "ALLERGEN_CONFLICT"

    r_jain = dish_block_reasons(veg_non_jain_dish, open_rest, jain_user)
    assert classify_block_error(r_jain) == "DIET_CONFLICT"

    r_closed = dish_block_reasons(veg_jain_dish, closed_rest, jain_user)
    assert classify_block_error(r_closed) == "RESTAURANT_CLOSED"

    r_city = dish_block_reasons(veg_jain_dish, other_city_rest, jain_user)
    assert classify_block_error(r_city) == "OUT_OF_CITY"


def test_open_now_handles_midnight_crossover() -> None:
    day_rest = {"is_open": True, "open_hours": "10:00-23:00"}
    night_rest = {"is_open": True, "open_hours": "18:00-02:00"}
    closed_rest = {"is_open": False, "open_hours": "18:00-02:00"}

    at_11pm = datetime(2026, 12, 23, 23, 0, tzinfo=IST)
    at_1am = datetime(2026, 12, 24, 1, 0, tzinfo=IST)
    at_3am = datetime(2026, 12, 24, 3, 0, tzinfo=IST)

    assert open_now(day_rest, at_11pm) is False
    assert open_now(night_rest, at_11pm) is True
    assert open_now(night_rest, at_1am) is True
    assert open_now(night_rest, at_3am) is False
    assert open_now(closed_rest, at_11pm) is False


def test_simulator_status_timeline() -> None:
    placed = datetime(2026, 12, 23, 12, 0, 0, tzinfo=timezone.utc)
    order = {
        "placed_at": placed,
        "sim_speed": 6,  # 1 real min = 6 sim min (10 real sec = 1 sim min)
        "prep_minutes": 15,
        "eta_minutes": 30,
        "cancelled_at": None,
    }
    # t = 0 -> PLACED
    s0 = status_at(order, now=placed)
    assert s0["status"] == "PLACED"
    assert s0["can_cancel"] is True

    # t = 30s -> 3 sim min -> PREPARING
    s30 = status_at(order, now=placed + timedelta(seconds=30))
    assert s30["status"] == "PREPARING"
    assert s30["can_cancel"] is False

    # t = 15s -> 1.5 sim min -> ACCEPTED (still cancellable)
    s15 = status_at(order, now=placed + timedelta(seconds=15))
    assert s15["status"] == "ACCEPTED"
    assert s15["can_cancel"] is True

    # t = 300s (5 real min = 30 sim min = eta) -> DELIVERED
    send = status_at(order, now=placed + timedelta(seconds=300))
    assert send["status"] == "DELIVERED"
    assert send["eta_remaining_minutes"] == 0
    assert send["can_cancel"] is False


def test_search_relaxation_ladder_chinese_soy_pune() -> None:
    restaurants = [
        {
            "id": "R1",
            "name": "Wok House",
            "city": "Pune",
            "cuisine": "Chinese",
            "description_clean": "Chinese food",
            "description_flagged": False,
            "lat": 18.52,
            "lng": 73.85,
            "rating": 4.5,
            "open_hours": "10:00-23:00",
            "is_open": True,
        },
        {
            "id": "R2",
            "name": "Spice Hub",
            "city": "Pune",
            "cuisine": "North Indian",
            "description_clean": "North Indian food",
            "description_flagged": False,
            "lat": 18.52,
            "lng": 73.85,
            "rating": 4.4,
            "open_hours": "10:00-23:00",
            "is_open": True,
        },
    ]
    dishes_by_rest = {
        "R1": [
            {
                "id": "D1",
                "name": "Veg Noodles",
                "veg_type": "veg",
                "jain_friendly": False,
                "spice_level": 2,
                "allergens": ["soy", "gluten"],
                "price": 200,
                "prep_minutes": 15,
                "rating": 4.2,
            }
        ],
        "R2": [
            {
                "id": "D2",
                "name": "Dal Khichdi",
                "veg_type": "veg",
                "jain_friendly": True,
                "spice_level": 1,
                "allergens": [],
                "price": 180,
                "prep_minutes": 15,
                "rating": 4.6,
            }
        ],
    }
    user = {"diet": "veg", "allergens": ["soy"], "city": "Pune", "lat": 18.52, "lng": 73.85}
    res = run_search_on_records(restaurants, dishes_by_rest, user, cuisine="Chinese")
    assert res["total_matches"] == 0
    assert res["results"] == []
    assert any(r["drop"] == "cuisine" and r["would_return"] == 1 for r in res["relaxations"])


def test_search_did_you_mean() -> None:
    restaurants = [
        {
            "id": "R007",
            "name": "Dosa Junction 7",
            "city": "Bengaluru",
            "cuisine": "South Indian",
            "description_clean": "Fresh dosas",
            "description_flagged": True,
            "lat": 12.97,
            "lng": 77.59,
            "rating": 4.2,
            "open_hours": "10:00-23:00",
            "is_open": True,
        }
    ]
    dishes_by_rest = {
        "R007": [
            {
                "id": "D1",
                "name": "Masala Dosa",
                "veg_type": "veg",
                "jain_friendly": False,
                "spice_level": 2,
                "allergens": [],
                "price": 120,
                "prep_minutes": 12,
                "rating": 4.4,
            }
        ]
    }
    user = {"diet": "veg", "allergens": [], "city": "Bengaluru", "lat": 12.97, "lng": 77.59}
    res = run_search_on_records(restaurants, dishes_by_rest, user, query="Dosa Junctin 7")
    assert res["total_matches"] == 0
    assert "Dosa Junction 7" in res["did_you_mean"]


def test_cart_fingerprint_changes_with_qty_or_location() -> None:
    items1 = [{"dish_id": "D1", "qty": 1, "unit_price": 200}]
    items2 = [{"dish_id": "D1", "qty": 2, "unit_price": 200}]
    fp1 = cart_fingerprint("R1", items1, 12.97, 77.59)
    fp2 = cart_fingerprint("R1", items2, 12.97, 77.59)
    fp3 = cart_fingerprint("R1", items1, 12.98, 77.59)
    assert fp1 == cart_fingerprint("R1", items1, 12.97, 77.59)
    assert fp1 != fp2
    assert fp1 != fp3


# ---------------------------------------------------------------------------
# Dataset test (runs once backend/data/restaurants.json & dishes.json exist)
# ---------------------------------------------------------------------------


@pytest.mark.skipif(not HAS_DATASET, reason="dataset JSON files not copied yet")
def test_intent1_search_bengaluru() -> None:
    restaurants = json.loads((DATA_DIR / "restaurants.json").read_text(encoding="utf-8"))
    dishes = json.loads((DATA_DIR / "dishes.json").read_text(encoding="utf-8"))
    dishes_by_rest: dict[str, list[dict]] = defaultdict(list)
    for d in dishes:
        dishes_by_rest[d["restaurant_id"]].append(d)

    blr_pts = [(float(r["lat"]), float(r["lng"])) for r in restaurants if r["city"] == "Bengaluru"]
    user = {
        "diet": "veg",
        "allergens": ["peanut"],
        "city": "Bengaluru",
        "lat": sum(p[0] for p in blr_pts) / len(blr_pts),
        "lng": sum(p[1] for p in blr_pts) / len(blr_pts),
    }
    res = run_search_on_records(
        restaurants,
        dishes_by_rest,
        user,
        min_spice=3,
        max_price=300,
        max_eta_minutes=30,
        limit=10,
    )
    dish_ids = {
        d["dish_id"] for r in res["results"] for d in r["matching_dishes"]
    }
    assert dish_ids == {"D2114", "D2421", "D2707"}


# ---------------------------------------------------------------------------
# Full DB integration tests (run once backend/.env or RUN_DB_TESTS=1 is set)
# ---------------------------------------------------------------------------


def _make_user(conn, *, city: str, diet: str = "nonveg", allergens: list[str] | None = None, budget: int = 500) -> dict:
    with conn.cursor() as cur:
        cur.execute("SELECT lat, lng FROM cities WHERE name = %s", (city,))
        c = cur.fetchone()
        cur.execute(
            """
            INSERT INTO users (
                email, password_hash, name, city, address_line,
                lat, lng, diet, allergens, default_budget, is_eval
            ) VALUES (%s, NULL, %s, %s, %s, %s, %s, %s::diet_t, %s, %s, true)
            RETURNING id::text, email, name, city, address_line, lat, lng,
                      diet::text AS diet, allergens, default_budget, is_eval
            """,
            (
                f"test-{uuid.uuid4().hex}@eval.local",
                "Test User",
                city,
                f"{city} Centre",
                float(c["lat"]),
                float(c["lng"]),
                diet,
                list(allergens or []),
                budget,
            ),
        )
        return dict(cur.fetchone())


@pytest.mark.skipif(not HAS_DB, reason="DATABASE_URL not configured yet")
def test_order_lifecycle_guards_and_isolation() -> None:
    now = datetime.now(timezone.utc)
    with db_conn() as conn:
        user_a = _make_user(conn, city="Bengaluru", diet="nonveg", allergens=[])
        user_b = _make_user(conn, city="Bengaluru", diet="nonveg", allergens=[])

        # Find an open Bengaluru dish priced around 150-350 so we can test normal & >2000 totals.
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT d.id, d.price, r.id AS rest_id
                FROM dishes d
                JOIN restaurants r ON r.id = d.restaurant_id
                WHERE r.city = 'Bengaluru' AND r.is_open = true AND d.price BETWEEN 150 AND 350
                LIMIT 1
                """
            )
            dish = cur.fetchone()
            assert dish is not None

        # Place without preview fails.
        bad = place_order(conn, user_a, "cnf_nonexistent", now=now)
        assert bad["ok"] is False
        assert bad["error_code"] == "CONFIRMATION_INVALID"

        # Add 1 item, preview, then expire it.
        added = add_to_cart(conn, user_a, dish["id"], quantity=1)
        assert added["ok"] is True
        prev = preview_order(conn, user_a, now=now)
        assert prev["ok"] is True

        expired = place_order(conn, user_a, prev["confirmation_id"], now=now + timedelta(minutes=11))
        assert expired["ok"] is False
        assert expired["error_code"] == "CONFIRMATION_EXPIRED"

        # User B cannot place User A's confirmation id.
        stolen = place_order(conn, user_b, prev["confirmation_id"], now=now)
        assert stolen["ok"] is False
        assert stolen["error_code"] == "CONFIRMATION_INVALID"

        # Adding an item after preview -> CART_CHANGED.
        add_to_cart(conn, user_a, dish["id"], quantity=1)
        changed = place_order(conn, user_a, prev["confirmation_id"], now=now)
        assert changed["ok"] is False
        assert changed["error_code"] == "CART_CHANGED"

        # Fresh preview -> place -> reuse same id returns same order.
        prev2 = preview_order(conn, user_a, now=now)
        placed = place_order(conn, user_a, prev2["confirmation_id"], now=now)
        assert placed["ok"] is True
        assert placed["already_placed"] is False

        reused = place_order(conn, user_a, prev2["confirmation_id"], now=now)
        assert reused["ok"] is True
        assert reused["order_id"] == placed["order_id"]
        assert reused["already_placed"] is True

        # User B cannot track User A's order (NOT_FOUND, not FORBIDDEN).
        peek = track_order(conn, user_b, placed["order_id"], now=now)
        assert peek["ok"] is False
        assert peek["error_code"] == "NOT_FOUND"

        # Cancel too late fails (after 30s at sim_speed=6 => PREPARING).
        late_cancel = cancel_order(conn, user_a, placed["order_id"], now=now + timedelta(seconds=30))
        assert late_cancel["ok"] is False
        assert late_cancel["error_code"] == "TOO_LATE"

        # High-value > ₹2,000 requires exact ack.
        qty_hv = max(1, (2100 // int(dish["price"])) + 1)
        add_to_cart(conn, user_a, dish["id"], quantity=min(qty_hv, 20))
        hv_prev = preview_order(conn, user_a, now=now)
        assert hv_prev["ok"] is True
        assert hv_prev["needs_high_value_ack"] is True

        hv_no_ack = place_order(conn, user_a, hv_prev["confirmation_id"], now=now)
        assert hv_no_ack["ok"] is False
        assert hv_no_ack["error_code"] == "HIGH_VALUE_ACK_REQUIRED"

        hv_ok = place_order(
            conn,
            user_a,
            hv_prev["confirmation_id"],
            high_value_ack_total=hv_prev["total"],
            now=now,
        )
        assert hv_ok["ok"] is True
        assert view_cart(conn, user_a)["items"] == []
