"""load_context node: load user profile, cart, IST meal slot, and optional weather."""

from typing import Any

from app.genie.context import build_context_info


def make_load_context_node(load_profile_fn: Any, load_cart_fn: Any):
    async def load_context(state: dict[str, Any]) -> dict[str, Any]:
        profile = state.get("profile")
        if not profile:
            profile = await load_profile_fn(state["user_id"])
        cart = await load_cart_fn(profile)
        context_info = build_context_info(profile, fetch_weather=False)
        return {
            "profile": profile,
            "cart": cart,
            "context_info": context_info,
            "trace": [],
            "events": [],
            "template_lines": [],
            "cart_changed": False,
            "shop_repair_done": False,
            "shop_repair_note": None,
            "tool_calls_count": 0,
            "order_placed": None,
            "ask_payload": None,
        }

    return load_context
