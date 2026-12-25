"""Context & localities endpoints for the web UI."""

from typing import Any

from fastapi import APIRouter, Depends

from app.auth import get_current_user
from app.genie.context import build_context_info
from app.schemas import load_localities

router = APIRouter(prefix="/api", tags=["context"])


@router.get("/localities")
def api_localities() -> dict[str, list[dict[str, float | str]]]:
    """Public city -> localities map used by signup and profile forms."""
    return load_localities()


@router.get("/context")
def api_context(user: dict[str, Any] = Depends(get_current_user)) -> dict[str, Any]:
    """Return IST meal slot, fail-soft Open-Meteo weather, greeting, and suggestion chips."""
    info = build_context_info(user, fetch_weather=True)
    slot = info["meal_slot"]
    city = user.get("city", "your city")
    weather = info.get("weather")

    if weather and weather.get("raining"):
        greeting = f"It's raining in {city} — perfect {slot} weather for something hot and spicy!"
    elif weather and weather.get("temp_c") is not None and float(weather["temp_c"]) > 32:
        greeting = f"Warm {weather['temp_c']}°C in {city}! Want something light or a cool dessert for {slot}?"
    else:
        greeting = f"Hi {user.get('name') or 'there'}! Ready for {slot} in {city}?"

    return {**info, "greeting": greeting}
