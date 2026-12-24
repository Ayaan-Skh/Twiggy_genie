"""track node: handle order tracking and cancellation."""

from typing import Any


def make_track_node(track_fn: Any, cancel_fn: Any):
    async def track(state: dict[str, Any]) -> dict[str, Any]:
        brief = state.get("brief") or {}
        profile = state.get("profile") or {}
        kind = brief.get("kind")
        order_id = brief.get("order_id")
        template_lines = list(state.get("template_lines") or [])
        events = list(state.get("events") or [])

        if kind == "cancel":
            if not order_id:
                latest = await track_fn(profile, None)
                order_id = latest.get("order_id") if latest.get("ok") else None
            if not order_id:
                template_lines.append("You don't have an active order to cancel.")
                return {"template_lines": template_lines}
            res = await cancel_fn(profile, order_id)
            template_lines.append(str(res.get("message", "Unable to cancel order.")))
            return {"template_lines": template_lines}

        res = await track_fn(profile, order_id)
        if not res.get("ok"):
            template_lines.append(str(res.get("message", "No orders found.")))
            return {"template_lines": template_lines}

        events.append({"event": "order", "data": {"order_id": res["order_id"], "order": res}})
        template_lines.append(
            f"Order {res['order_id']} is {res['status']} "
            f"(~{res.get('eta_remaining_minutes', 0)} min remaining)."
        )
        return {"events": events, "template_lines": template_lines}

    return track
