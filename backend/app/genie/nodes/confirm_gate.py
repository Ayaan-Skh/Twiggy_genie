"""confirm_gate node: ONLY place orders here — never from an LLM tool call."""

from typing import Any

from app.genie.affirm import is_pure_yes


def make_confirm_gate_node(place_fn: Any, preview_fn: Any):
    async def confirm_gate(state: dict[str, Any]) -> dict[str, Any]:
        pending = state.get("pending_preview")
        brief = state.get("brief") or {}
        user_text = state.get("user_text", "")
        profile = state.get("profile") or {}
        events = list(state.get("events") or [])
        template_lines = list(state.get("template_lines") or [])

        # Double-lock: requires pending preview + LLM kind == confirm + pure deterministic yes.
        if not pending or brief.get("kind") != "confirm" or not is_pure_yes(user_text):
            template_lines.append("There is no confirmed order preview ready to place yet.")
            return {"template_lines": template_lines}

        # High-value second confirmation (> ₹2,000).
        if pending.get("needs_ack") and int(pending.get("ack_stage", 0)) == 0:
            total = int(pending["total"])
            updated_pending = {**pending, "ack_stage": 1}
            template_lines.append(
                f"That's ₹{total:,}, which is above ₹2,000. Please confirm again to place the order."
            )
            return {
                "pending_preview": updated_pending,
                "template_lines": template_lines,
            }

        ack_total = int(pending["total"]) if pending.get("needs_ack") else None
        res = await place_fn(
            profile,
            pending["confirmation_id"],
            high_value_ack_total=ack_total,
        )

        # If preview expired, re-preview and show it again — NEVER auto-place.
        if not res.get("ok") and res.get("error_code") == "CONFIRMATION_EXPIRED":
            new_prev = await preview_fn(profile, budget_limit=brief.get("max_total"))
            if new_prev.get("ok"):
                events.append({"event": "preview", "data": {"preview": new_prev}})
                template_lines.append(
                    f"That preview expired, so I created a fresh one: ₹{new_prev['total']}, "
                    f"ETA {new_prev['eta_minutes']} min. Reply 'yes' to confirm."
                )
                return {
                    "pending_preview": {
                        "confirmation_id": new_prev["confirmation_id"],
                        "total": int(new_prev["total"]),
                        "needs_ack": bool(new_prev.get("needs_high_value_ack")),
                        "ack_stage": 0,
                        "expires_at": new_prev.get("expires_at"),
                    },
                    "events": events,
                    "template_lines": template_lines,
                }
            template_lines.append("Your previous preview expired and the cart couldn't be re-previewed.")
            return {"pending_preview": None, "template_lines": template_lines}

        if not res.get("ok"):
            # e.g. CART_CHANGED -> clear stale preview id so it is never reused.
            template_lines.append(str(res.get("message", "Could not place order.")))
            return {"pending_preview": None, "template_lines": template_lines}

        events.append({"event": "order", "data": {"order_id": res["order_id"], "order": res}})
        template_lines.append(
            f"Order placed! ID {res['order_id']}, total ₹{res['total']}, ETA {res['eta_minutes']} min."
        )
        return {
            "pending_preview": None,
            "order_placed": res,
            "events": events,
            "template_lines": template_lines,
        }

    return confirm_gate
