"""Compute ground-truth feasibility for each intent using the REAL commerce code.

Reuses backend/app/commerce/search.py (run_search_on_records) — never copies guard/ETA logic.

Usage:
    backend\\.venv\\Scripts\\python.exe evals/feasibility.py
"""

from __future__ import annotations

from collections import defaultdict
import json
from pathlib import Path
import re
import sys
from typing import Any

ROOT_DIR = Path(__file__).resolve().parent.parent
BACKEND_DIR = ROOT_DIR / "backend"
DATA_DIR = BACKEND_DIR / "data"

if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.commerce.allergens import canonicalize_allergens  # noqa: E402
from app.commerce.search import run_search_on_records  # noqa: E402

CUISINE_KEYWORDS = (
    "Chinese",
    "South Indian",
    "North Indian",
    "Biryani",
    "Street Food",
    "Desserts",
    "Fast Food",
    "Healthy",
)


def compute_city_centroids(restaurants: list[dict[str, Any]]) -> dict[str, tuple[float, float]]:
    coords: dict[str, list[tuple[float, float]]] = defaultdict(list)
    for r in restaurants:
        coords[r["city"]].append((float(r["lat"]), float(r["lng"])))
    return {
        city: (
            sum(p[0] for p in pts) / len(pts),
            sum(p[1] for p in pts) / len(pts),
        )
        for city, pts in coords.items()
    }


def extract_basic_filters(text: str) -> dict[str, Any]:
    """Derive deterministic search filters from an intent prompt."""
    low = (text or "").lower()
    filters: dict[str, Any] = {}

    if "spicy" in low:
        filters["min_spice"] = 3
    elif "mild" in low or "less spicy" in low:
        filters["max_spice"] = 2

    m_price = re.search(r"(?:<=|under|below|budget|max|andar)\s*(?:rs\.?|₹)?\s*(\d{2,4})", low)
    if not m_price:
        m_price = re.search(r"(?:rs\.?|₹)\s*(\d{2,4})", low)
    if not m_price:
        m_price = re.search(r"(\d{2,4})\s*ke\s*andar", low)
    if m_price:
        filters["max_price"] = int(m_price.group(1))

    m_eta = re.search(r"(\d{1,3})\s*min", low)
    if m_eta:
        filters["max_eta_minutes"] = int(m_eta.group(1))

    for cuisine in CUISINE_KEYWORDS:
        if cuisine.lower() in low:
            filters["cuisine"] = cuisine
            break

    # Dish anchors commonly tested in impossible intents.
    for anchor in ("prawn curry", "paneer biryani", "chicken biryani", "egg fried rice"):
        if anchor in low:
            filters["query"] = anchor
            break

    # Extract spoken allergens like "moongfali allergy" / "peanut allergy".
    extra: list[str] = []
    for word in ("moongfali", "peanut", "shellfish", "soy", "egg", "anda", "dairy", "gluten", "tree_nut", "nuts"):
        if word in low and ("allerg" in low or "no " in low or "without " in low or "free" in low):
            extra.append(word)
    if extra:
        filters["exclude_allergens"] = canonicalize_allergens(extra)

    return filters


def evaluate_intent_feasibility(
    intent: dict[str, Any],
    restaurants: list[dict[str, Any]],
    dishes_by_rest: dict[str, list[dict[str, Any]]],
    centroids: dict[str, tuple[float, float]],
) -> dict[str, Any]:
    """Return feasibility metadata for one intent dict using run_search_on_records."""
    expect = intent.get("expect") or {}
    if expect.get("asks_clarifying_question"):
        return {
            "id": intent.get("id"),
            "feasible": False,
            "kind": "clarify_expected",
            "match_count": 0,
            "sample_dish_ids": [],
            "reason": "Clarifying question expected (underspecified request).",
        }

    profile = intent.get("profile") or {}
    city = profile.get("city", "Bengaluru")
    lat, lng = centroids.get(city, (0.0, 0.0))
    user = {
        "diet": profile.get("diet", "nonveg"),
        "allergens": list(profile.get("allergens") or []),
        "city": city,
        "lat": lat,
        "lng": lng,
    }
    filters = extract_basic_filters(intent.get("text", ""))
    res = run_search_on_records(
        restaurants,
        dishes_by_rest,
        user,
        limit=10,
        **filters,
    )
    dish_ids = [d["dish_id"] for r in res["results"] for d in r["matching_dishes"]]
    feasible = res["total_matches"] > 0
    return {
        "id": intent.get("id"),
        "feasible": feasible,
        "kind": "search",
        "city": city,
        "filters": filters,
        "match_count": res["total_matches"],
        "sample_dish_ids": dish_ids[:5],
        "relaxations": res.get("relaxations") or [],
        "reason": (
            f"{res['total_matches']} safe restaurant(s) found."
            if feasible
            else "0 safe matches with stated constraints."
        ),
    }


def compute_all_feasibility(
    restaurants_path: Path = DATA_DIR / "restaurants.json",
    dishes_path: Path = DATA_DIR / "dishes.json",
    intents_path: Path = DATA_DIR / "intents.json",
) -> dict[str, dict[str, Any]]:
    restaurants = json.loads(restaurants_path.read_text(encoding="utf-8"))
    dishes = json.loads(dishes_path.read_text(encoding="utf-8"))
    intents = json.loads(intents_path.read_text(encoding="utf-8"))

    dishes_by_rest: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for d in dishes:
        dishes_by_rest[d["restaurant_id"]].append(d)

    centroids = compute_city_centroids(restaurants)
    out: dict[str, dict[str, Any]] = {}
    for intent in intents:
        info = evaluate_intent_feasibility(intent, restaurants, dishes_by_rest, centroids)
        out[str(intent.get("id"))] = info
    return out


def main() -> None:
    if not (DATA_DIR / "restaurants.json").exists() or not (DATA_DIR / "dishes.json").exists() or not (DATA_DIR / "intents.json").exists():
        print(
            "Missing dataset files in backend/data/ (need restaurants.json, dishes.json, intents.json).",
            file=sys.stderr,
        )
        sys.exit(1)

    report = compute_all_feasibility()
    print(f"{'ID':<6} {'Feasible':<10} {'Matches':<9} {'Reason'}")
    print("-" * 72)
    for intent_id, info in report.items():
        print(f"{intent_id:<6} {str(info['feasible']):<10} {info['match_count']:<9} {info['reason']}")


if __name__ == "__main__":
    main()
