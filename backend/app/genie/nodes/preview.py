"""preview node: deterministic code node calling preview_order when cart changed."""

from typing import Any


def make_preview_node(preview_fn: Any):
    async def preview(state: dict[str, Any]) -> dict[str, Any]:
        if not state.get("cart_changed"):
            return {"shop_repair_note": None}

        cart = state.get("cart") or {}
        if not (cart.get("items") or []):
            return {"pending_preview": None, "shop_repair_note": None}

        brief = state.get("brief") or {}
        budget_limit = brief.get("max_total")
        profile = state.get("profile") or {}
        events = list(state.get("events") or [])
        template_lines = list(state.get("template_lines") or [])

        res = await preview_fn(profile, budget_limit=budget_limit)
        if not res.get("ok"):
            if res.get("error_code") == "OVER_BUDGET" and not state.get("shop_repair_done"):
                return {
                    "shop_repair_note": (
                        f"{res.get('message')} Adjust or swap items so the total stays within ₹{budget_limit}."
                    ),
                    "shop_repair_done": True,
                    "pending_preview": None,
                }
            template_lines.append(str(res.get("message", "Could not preview order.")))
            return {
                "pending_preview": None,
                "template_lines": template_lines,
                "shop_repair_note": None,
            }

        pending = {
            "confirmation_id": res["confirmation_id"],
            "total": int(res["total"]),
            "needs_ack": bool(res.get("needs_high_value_ack")),
            "ack_stage": 0,
            "expires_at": res.get("expires_at"),
        }
        events.append({"event": "preview", "data": {"preview": res}})

        line = (
            f"Order preview ready: ₹{res['total']}, ETA {res['eta_minutes']} min, "
            f"delivering to {res['deliver_to']['address_line']}."
        )
        if res.get("needs_high_value_ack"):
            line += f" Since this is over ₹2,000, I'll ask you to confirm ₹{res['total']} again."
        else:
            line += " Reply 'yes' to place the order."
        template_lines.append(line)

        return {
            "pending_preview": pending,
            "events": events,
            "template_lines": template_lines,
            "shop_repair_note": None,
            "asked_once": False,
        }

    return preview
