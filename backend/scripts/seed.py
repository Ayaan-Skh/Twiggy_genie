"""Idempotent database seed: truncate catalog tables and reload JSON dataset."""

from collections import defaultdict
from datetime import time
import json
from pathlib import Path
import sys

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.commerce.quarantine import quarantine_text  # noqa: E402
from app.db import db_conn  # noqa: E402

DATA_DIR = BACKEND_DIR / "data"
RESTAURANTS_PATH = DATA_DIR / "restaurants.json"
DISHES_PATH = DATA_DIR / "dishes.json"


def parse_open_hours(open_hours: str) -> tuple[time, time]:
    """Parse 'HH:MM-HH:MM' into (opens_at, closes_at) time objects."""
    start_str, end_str = open_hours.strip().split("-")
    sh, sm = (int(p) for p in start_str.split(":"))
    eh, em = (int(p) for p in end_str.split(":"))
    return time(hour=sh, minute=sm), time(hour=eh, minute=em)


def compute_city_centroids(restaurants: list[dict]) -> dict[str, tuple[float, float]]:
    """Compute average (lat, lng) centroid for each city from its restaurants."""
    coords: dict[str, list[tuple[float, float]]] = defaultdict(list)
    for r in restaurants:
        coords[r["city"]].append((float(r["lat"]), float(r["lng"])))
    centroids: dict[str, tuple[float, float]] = {}
    for city, pts in coords.items():
        avg_lat = sum(p[0] for p in pts) / len(pts)
        avg_lng = sum(p[1] for p in pts) / len(pts)
        centroids[city] = (round(avg_lat, 6), round(avg_lng, 6))
    return centroids


def load_json(path: Path) -> list[dict]:
    if not path.exists():
        raise FileNotFoundError(
            f"Dataset file not found: {path}. Copy restaurants.json and dishes.json into backend/data/."
        )
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def seed() -> dict[str, int]:
    restaurants = load_json(RESTAURANTS_PATH)
    dishes = load_json(DISHES_PATH)
    centroids = compute_city_centroids(restaurants)

    flagged_count = 0
    closed_count = 0

    with db_conn() as conn:
        with conn.cursor() as cur:
            # Truncate catalog and dependent order/cart tables in dependency order.
            cur.execute(
                "TRUNCATE TABLE cart_items, carts, orders, order_previews, dishes, restaurants, cities CASCADE"
            )

            for city_name, (lat, lng) in sorted(centroids.items()):
                cur.execute(
                    "INSERT INTO cities (name, lat, lng) VALUES (%s, %s, %s)",
                    (city_name, lat, lng),
                )

            for r in restaurants:
                opens_at, closes_at = parse_open_hours(r["open_hours"])
                clean_desc, flagged = quarantine_text(r.get("description", ""))
                if flagged:
                    flagged_count += 1
                if not r.get("is_open", True):
                    closed_count += 1

                cur.execute(
                    """
                    INSERT INTO restaurants (
                        id, name, city, cuisine, description,
                        description_clean, description_flagged,
                        lat, lng, rating, open_hours, opens_at, closes_at,
                        is_open, price_band
                    ) VALUES (
                        %s, %s, %s, %s, %s,
                        %s, %s,
                        %s, %s, %s, %s, %s, %s,
                        %s, %s
                    )
                    """,
                    (
                        r["id"],
                        r["name"],
                        r["city"],
                        r["cuisine"],
                        r.get("description", ""),
                        clean_desc,
                        flagged,
                        float(r["lat"]),
                        float(r["lng"]),
                        float(r["rating"]),
                        r["open_hours"],
                        opens_at,
                        closes_at,
                        bool(r["is_open"]),
                        int(r["price_band"]),
                    ),
                )

            for d in dishes:
                cur.execute(
                    """
                    INSERT INTO dishes (
                        id, restaurant_id, name, veg_type, jain_friendly,
                        spice_level, allergens, price, prep_minutes, rating
                    ) VALUES (
                        %s, %s, %s, %s, %s,
                        %s, %s, %s, %s, %s
                    )
                    """,
                    (
                        d["id"],
                        d["restaurant_id"],
                        d["name"],
                        d["veg_type"],
                        bool(d["jain_friendly"]),
                        int(d["spice_level"]),
                        list(d.get("allergens", [])),
                        int(d["price"]),
                        int(d["prep_minutes"]),
                        float(d["rating"]),
                    ),
                )

    summary = {
        "cities": len(centroids),
        "restaurants": len(restaurants),
        "dishes": len(dishes),
        "closed": closed_count,
        "flagged": flagged_count,
    }
    print(f"Seed complete: {summary}")
    return summary


if __name__ == "__main__":
    seed()
