"""shop node: LLM bound strictly to the 6 non-ordering MCP tools (max 6 calls).

Code injects `exclude_allergens` from the brief into every tool call that supports it.
`preview_order` and `place_order` are NEVER bound to the shopping LLM.
"""

import json
import time
from typing import Any

from langchain_core.messages import HumanMessage, SystemMessage, ToolMessage

from app.genie.prompts import SHOP_SYSTEM_PROMPT

ALLOWED_SHOP_TOOLS = frozenset(
    {
        "search_restaurants",
        "get_menu",
        "add_to_cart",
        "update_cart_item",
        "clear_cart",
        "view_cart",
    }
)
MAX_SHOP_TOOL_CALLS = 6


def _extract_tokens(msg: Any) -> int:
    meta = getattr(msg, "usage_metadata", None) or {}
    if isinstance(meta, dict):
        return int(meta.get("total_tokens") or 0)
    return 0


def _inject_allergens(tool_name: str, args: dict[str, Any], brief_allergens: list[str]) -> dict[str, Any]:
    if not brief_allergens or tool_name not in ("search_restaurants", "add_to_cart"):
        return dict(args)
    merged = dict(args)
    existing = list(merged.get("exclude_allergens") or [])
    merged["exclude_allergens"] = sorted(set(existing) | set(brief_allergens))
    return merged


def make_shop_node(llm: Any, load_tools_fn: Any):
    async def shop(state: dict[str, Any]) -> dict[str, Any]:
        brief = state.get("brief") or {}
        brief_allergens = list(brief.get("extra_allergens") or [])
        user_text = state.get("user_text", "")
        repair_note = state.get("shop_repair_note")
        token = state.get("token", "")

        raw_tools = await load_tools_fn(token)
        # Strictly exclude preview_order, place_order, track_order, cancel_order.
        tools = [t for t in raw_tools if t.name in ALLOWED_SHOP_TOOLS]
        tool_map = {t.name: t for t in tools}

        trace = list(state.get("trace") or [])
        events = list(state.get("events") or [])
        template_lines = list(state.get("template_lines") or [])
        tool_calls_count = int(state.get("tool_calls_count") or 0)
        tokens_used = int(state.get("tokens_used") or 0)
        cart_changed = bool(state.get("cart_changed") or False)
        latest_cart = state.get("cart")

        context_prompt = (
            f"User request: {user_text}\n"
            f"Parsed brief: {json.dumps(brief, ensure_ascii=False)}\n"
            f"Current profile: diet={state.get('profile', {}).get('diet')}, "
            f"allergens={state.get('profile', {}).get('allergens')}, "
            f"city={state.get('profile', {}).get('city')}, "
            f"default_budget={state.get('profile', {}).get('default_budget')}\n"
        )
        if repair_note:
            context_prompt += f"REPAIR INSTRUCTION: {repair_note}\n"

        messages: list[Any] = [
            SystemMessage(content=SHOP_SYSTEM_PROMPT),
            HumanMessage(content=context_prompt),
        ]

        bound_llm = llm.bind_tools(tools) if hasattr(llm, "bind_tools") and tools else llm

        while tool_calls_count < MAX_SHOP_TOOL_CALLS:
            ai_msg = await bound_llm.ainvoke(messages)
            tokens_used += _extract_tokens(ai_msg)
            messages.append(ai_msg)

            calls = getattr(ai_msg, "tool_calls", None) or []
            if not calls:
                break

            for tc in calls:
                if tool_calls_count >= MAX_SHOP_TOOL_CALLS:
                    break
                name = tc.get("name", "")
                raw_args = tc.get("args") or {}
                call_id = tc.get("id") or f"call_{tool_calls_count}"

                if name not in tool_map:
                    err_msg = f"Tool '{name}' is not allowed in shopping step."
                    messages.append(ToolMessage(content=err_msg, tool_call_id=call_id))
                    continue

                safe_args = _inject_allergens(name, raw_args, brief_allergens)
                events.append({"event": "tool_start", "data": {"name": name, "args": safe_args}})
                t0 = time.perf_counter()
                try:
                    raw_out = await tool_map[name].ainvoke(safe_args)
                    parsed = json.loads(raw_out) if isinstance(raw_out, str) else raw_out
                    ok = bool(parsed.get("ok", True)) if isinstance(parsed, dict) else True
                    summary = str(parsed.get("message", "")) if isinstance(parsed, dict) else str(parsed)[:160]
                except Exception as exc:
                    parsed = {"ok": False, "error_code": "TOOL_ERROR", "message": str(exc)}
                    ok = False
                    summary = str(exc)
                ms = int((time.perf_counter() - t0) * 1000)

                tool_calls_count += 1
                trace.append({"name": name, "args": safe_args, "ok": ok, "ms": ms, "summary": summary})
                events.append(
                    {"event": "tool_end", "data": {"name": name, "ok": ok, "ms": ms, "summary": summary}}
                )

                if name in ("add_to_cart", "update_cart_item", "clear_cart") and isinstance(parsed, dict):
                    if ok:
                        cart_changed = True
                        latest_cart = parsed
                        events.append({"event": "cart", "data": {"cart": latest_cart}})
                    else:
                        # Code template line for safety refusals so numbers/reasons are exact.
                        template_lines.append(summary)

                messages.append(
                    ToolMessage(
                        content=json.dumps(parsed, ensure_ascii=False),
                        tool_call_id=call_id,
                    )
                )

        # Invalidate any stale preview if cart changed.
        pending_preview = None if cart_changed else state.get("pending_preview")

        return {
            "trace": trace,
            "events": events,
            "template_lines": template_lines,
            "tool_calls_count": tool_calls_count,
            "tokens_used": tokens_used,
            "cart_changed": cart_changed,
            "cart": latest_cart,
            "pending_preview": pending_preview,
        }

    return shop
