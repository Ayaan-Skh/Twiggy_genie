"""Pure-code ask-vs-act policy (PLAN.md Part 3.7).

Rule: ask ONLY when a wrong guess costs safety, money, or cannot be undone.
At most one clarifying question per request.
"""

from typing import Any

from app.genie.affirm import is_decline, is_pure_yes


def decide_next_action(
    *,
    user_text: str,
    brief: dict[str, Any],
    cart: dict[str, Any],
    pending_preview: dict[str, Any] | None,
    asked_once: bool,
    context_info: dict[str, Any] | None = None,
) -> tuple[str, dict[str, Any] | None]:
    """Return (action, ask_payload).

    action is one of: 'confirm_gate', 'track', 'ask', 'shop', 'respond'.
    """
    kind = str(brief.get("kind") or "order_request")
    cart_items = (cart or {}).get("items") or []

    # 1. Explicit confirmation path — ONLY enters confirm_gate when both LLM kind
    #    is 'confirm' AND deterministic is_pure_yes agrees AND a preview exists.
    if kind == "confirm":
        if pending_preview and is_pure_yes(user_text):
            return "confirm_gate", None
        if not pending_preview:
            return "respond", None
        # e.g. "haan but make it two" -> treat as cart modification, NEVER place!
        if not is_pure_yes(user_text):
            return "shop", None

    if kind == "decline" or is_decline(user_text):
        return "respond", None

    if kind in ("track", "cancel"):
        return "track", None

    if kind == "smalltalk":
        return "respond", None

    # 2. Dangling reference with empty cart ("make it two" when cart is empty).
    has_ref = bool(brief.get("references"))
    has_dish = bool(brief.get("dishes")) or bool(brief.get("cuisine")) or bool(brief.get("restaurant_name"))
    if kind == "modify_cart" and not cart_items and (has_ref or not has_dish):
        if not asked_once:
            return "ask", {
                "question": "Your cart is empty right now — what would you like me to add?",
                "chips": _default_chips(context_info),
            }
        return "shop", None

    # 3. Completely vague request with no food anchor ("something nice").
    if kind == "order_request" and not has_dish and not brief.get("max_total") and not brief.get("min_spice") and not brief.get("max_spice") and not brief.get("max_eta"):
        if not asked_once:
            slot_label = (context_info or {}).get("meal_slot", "meal")
            return "ask", {
                "question": f"Sure! What are you in the mood for this {slot_label}?",
                "chips": _default_chips(context_info),
            }
        # Only one question per request: act on best guess now.
        return "shop", None

    # 4. Otherwise act directly (duplicate variants, missing budget, missing qty all default).
    return "shop", None


def _default_chips(context_info: dict[str, Any] | None) -> list[str]:
    chips = (context_info or {}).get("suggestion_chips") or []
    if chips:
        return list(chips)[:3]
    return ["Spicy veg under ₹300", "Light Jain meal", "Popular biryani"]
