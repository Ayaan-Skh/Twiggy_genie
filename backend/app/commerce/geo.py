"""Distance, travel time, and ETA formulas (PLAN.md Part 3.4)."""

from collections.abc import Iterable
import math

EARTH_RADIUS_KM = 6371.0
ROAD_FACTOR = 1.3
AVG_SPEED_KMPH = 25.0
PICKUP_BUFFER_MIN = 5


def haversine_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    """Great-circle distance between two lat/lng points in kilometres."""
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lng2 - lng1)

    a = (
        math.sin(dphi / 2.0) ** 2
        + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2.0) ** 2
    )
    c = 2.0 * math.atan2(math.sqrt(a), math.sqrt(1.0 - a))
    return EARTH_RADIUS_KM * c


def travel_minutes(distance_km: float) -> int:
    """Travel time: ceil(km * 1.3 / 25 * 60) + 5 minutes pickup buffer."""
    return math.ceil(distance_km * ROAD_FACTOR / AVG_SPEED_KMPH * 60.0) + PICKUP_BUFFER_MIN


def eta_minutes(prep_minutes: int | Iterable[int], distance_km: float) -> int:
    """Order ETA = max(prep_minutes in cart) + travel_minutes."""
    if isinstance(prep_minutes, int):
        max_prep = prep_minutes
    else:
        preps = list(prep_minutes)
        max_prep = max(preps) if preps else 0
    return max_prep + travel_minutes(distance_km)
