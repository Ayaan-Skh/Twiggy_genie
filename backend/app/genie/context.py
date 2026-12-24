"""IST meal slot + cached fail-soft Open-Meteo weather context."""

from datetime import datetime
import time
from typing import Any

import httpx

from app.commerce.simulator import IST

_WEATHER_CACHE: dict[tuple[float, float], tuple[float, dict[str, Any]]] = {}
_CACHE_TTL_SECONDS = 1800  # 30 min


def get_meal_slot(now_ist: datetime | None = None) -> str:
    """Return meal slot based on IST hour."""
    current = now_ist.astimezone(IST) if now_ist else datetime.now(IST)
    hour = current.hour
    if 6 <= hour < 11:
        return "breakfast"
    if 11 <= hour < 16:
        return "lunch"
    if 16 <= hour < 19:
        return "snacks"
    if 19 <= hour < 23:
        return "dinner"
    return "late night"


def _fetch_weather(lat: float, lng: float) -> dict[str, Any] | None:
    key = (round(lat, 2), round(lng, 2))
    now_ts = time.monotonic()
    cached = _WEATHER_CACHE.get(key)
    if cached and (now_ts - cached[0]) < _CACHE_TTL_SECONDS:
        return cached[1]
    try:
        res = httpx.get(
            "https://api.open-meteo.com/v1/forecast",
            params={
                "latitude": lat,
                "longitude": lng,
                "current": "temperature_2m,precipitation",
                "timezone": "Asia/Kolkata",
            },
            timeout=2.5,
        )
        res.raise_for_status()
        cur = res.json().get("current") or {}
        info = {
            "temp_c": cur.get("temperature_2m"),
            "raining": float(cur.get("precipitation") or 0) > 0,
        }
        _WEATHER_CACHE[key] = (now_ts, info)
        return info
    except Exception:
        return None


def build_context_info(
    profile: dict[str, Any],
    *,
    fetch_weather: bool = False,
    now_ist: datetime | None = None,
) -> dict[str, Any]:
    """Return meal_slot, optional weather, and context-aware suggestion chips."""
    slot = get_meal_slot(now_ist)
    city = profile.get("city", "your city")
    weather = None
    if fetch_weather and profile.get("lat") is not None and profile.get("lng") is not None:
        weather = _fetch_weather(float(profile["lat"]), float(profile["lng"]))

    chips: list[str]
    if weather and weather.get("raining"):
        chips = [
            f"Hot & spicy street food in {city}",
            "Vada Pav under ₹250",
            "Something else?",
        ]
    elif weather and weather.get("temp_c") is not None and float(weather["temp_c"]) > 32:
        chips = [
            "Mild dessert under ₹150",
            "Healthy light bowl",
            "Something else?",
        ]
    elif slot == "breakfast":
        chips = ["Masala Dosa under ₹200", "Rava Upma", "Light Jain breakfast"]
    elif slot == "snacks":
        chips = ["Spicy street food under ₹250", "Quick snack under 25 min", "Dessert under ₹150"]
    elif slot == "late night":
        chips = ["Open late-night biryani", "Spicy noodles under ₹300", "Light dinner"]
    else:
        chips = [
            "Spicy veg under ₹300",
            "Popular biryani",
            "Light Jain meal",
        ]

    return {
        "meal_slot": slot,
        "weather": weather,
        "suggestion_chips": chips,
    }
