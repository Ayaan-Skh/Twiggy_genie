"""Build Genie's LangGraph state machine (PLAN.md Part 3.7).

Supports dependency injection so tests can plug in a fake LLM and fake tools,
while production wires Gemini + own /mcp via langchain-mcp-adapters + Neon checkpointer.
"""

import time
from typing import Any

import anyio
from langgraph.graph import END, START, StateGraph

from app.commerce.cart import view_cart as core_view_cart
from app.commerce.orders import (
    cancel_order as core_cancel_order,
    place_order as core_place_order,
    preview_order as core_preview_order,
    track_order as core_track_order,
)
from app.config import settings
from app.db import db_conn
from app.genie.nodes.confirm_gate import make_confirm_gate_node
from app.genie.nodes.load_context import make_load_context_node
from app.genie.nodes.preview import make_preview_node
from app.genie.nodes.respond import make_respond_node
from app.genie.nodes.shop import ALLOWED_SHOP_TOOLS, make_shop_node
from app.genie.nodes.track import make_track_node
from app.genie.nodes.understand import make_understand_node
from app.genie.policy import decide_next_action
from app.genie.state import GenieState

# 5-minute tool list cache keyed by Bearer token.
_TOOLS_CACHE: dict[str, tuple[float, list[Any]]] = {}
_TOOLS_CACHE_TTL_S = 300


def _default_load_profile_sync(user_id: str) -> dict[str, Any]:
    with db_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT id::text, email, name, city, address_line, lat, lng,
                       diet::text AS diet, allergens, default_budget, is_eval
                FROM users
                WHERE id = %s
                """,
                (user_id,),
            )
            row = cur.fetchone()
    return dict(row) if row else {}


async def _default_load_profile(user_id: str) -> dict[str, Any]:
    return await anyio.to_thread.run_sync(_default_load_profile_sync, user_id)


async def _default_load_cart(profile: dict[str, Any]) -> dict[str, Any]:
    def _run() -> dict[str, Any]:
        with db_conn() as conn:
            return core_view_cart(conn, profile)

    return await anyio.to_thread.run_sync(_run)


async def _default_preview(profile: dict[str, Any], budget_limit: int | None = None) -> dict[str, Any]:
    def _run() -> dict[str, Any]:
        with db_conn() as conn:
            return core_preview_order(
                conn,
                profile,
                budget_limit=budget_limit,
                enforce_open_hours=settings.ENFORCE_OPEN_HOURS,
            )

    return await anyio.to_thread.run_sync(_run)


async def _default_place(
    profile: dict[str, Any],
    confirmation_id: str,
    high_value_ack_total: int | None = None,
) -> dict[str, Any]:
    def _run() -> dict[str, Any]:
        with db_conn() as conn:
            return core_place_order(
                conn,
                profile,
                confirmation_id,
                high_value_ack_total=high_value_ack_total,
                sim_speed=settings.SIM_SPEED,
                enforce_open_hours=settings.ENFORCE_OPEN_HOURS,
            )

    return await anyio.to_thread.run_sync(_run)


async def _default_track(profile: dict[str, Any], order_id: str | None = None) -> dict[str, Any]:
    def _run() -> dict[str, Any]:
        with db_conn() as conn:
            return core_track_order(conn, profile, order_id)

    return await anyio.to_thread.run_sync(_run)


async def _default_cancel(profile: dict[str, Any], order_id: str) -> dict[str, Any]:
    def _run() -> dict[str, Any]:
        with db_conn() as conn:
            return core_cancel_order(conn, profile, order_id)

    return await anyio.to_thread.run_sync(_run)


def make_mcp_tools_loader(mcp_url: str = "http://127.0.0.1:7860/mcp"):
    """Load the 6 non-ordering tools from our own /mcp via langchain-mcp-adapters."""

    async def load_tools(token: str) -> list[Any]:
        now = time.monotonic()
        cached = _TOOLS_CACHE.get(token)
        if cached and (now - cached[0]) < _TOOLS_CACHE_TTL_S:
            return cached[1]

        from langchain_mcp_adapters.client import MultiServerMCPClient

        client = MultiServerMCPClient(
            {
                "twiggy": {
                    "transport": "streamable_http",
                    "url": mcp_url,
                    "headers": {"Authorization": f"Bearer {token}"},
                }
            }
        )
        all_tools = await client.get_tools()
        shop_tools = [t for t in all_tools if t.name in ALLOWED_SHOP_TOOLS]
        _TOOLS_CACHE[token] = (now, shop_tools)
        return shop_tools

    return load_tools


def make_gemini_llm():
    """Construct the Gemini chat model from environment settings."""
    from langchain_google_genai import ChatGoogleGenerativeAI

    return ChatGoogleGenerativeAI(
        model=settings.GEMINI_MODEL,
        google_api_key=settings.GEMINI_API_KEY,
        temperature=0.1,
    )


def _policy_node(state: dict[str, Any]) -> dict[str, Any]:
    action, ask_payload = decide_next_action(
        user_text=state.get("user_text", ""),
        brief=state.get("brief") or {},
        cart=state.get("cart") or {},
        pending_preview=state.get("pending_preview"),
        asked_once=bool(state.get("asked_once", False)),
        context_info=state.get("context_info"),
    )
    return {"action": action, "ask_payload": ask_payload}


def _route_after_policy(state: dict[str, Any]) -> str:
    action = state.get("action", "respond")
    if action == "shop":
        return "shop"
    if action == "confirm_gate":
        return "confirm_gate"
    if action == "track":
        return "track"
    return "respond"


def _route_after_preview(state: dict[str, Any]) -> str:
    if state.get("shop_repair_note"):
        return "shop"
    return "respond"


def build_graph(
    *,
    llm: Any,
    load_tools_fn: Any,
    checkpointer: Any = None,
    load_profile_fn: Any = _default_load_profile,
    load_cart_fn: Any = _default_load_cart,
    preview_fn: Any = _default_preview,
    place_fn: Any = _default_place,
    track_fn: Any = _default_track,
    cancel_fn: Any = _default_cancel,
):
    """Compile and return the Genie LangGraph app."""
    builder = StateGraph(GenieState)

    builder.add_node("load_context", make_load_context_node(load_profile_fn, load_cart_fn))
    builder.add_node("understand", make_understand_node(llm))
    builder.add_node("policy", _policy_node)
    builder.add_node("shop", make_shop_node(llm, load_tools_fn))
    builder.add_node("preview", make_preview_node(preview_fn))
    builder.add_node("confirm_gate", make_confirm_gate_node(place_fn, preview_fn))
    builder.add_node("track", make_track_node(track_fn, cancel_fn))
    builder.add_node("respond", make_respond_node(llm))

    builder.add_edge(START, "load_context")
    builder.add_edge("load_context", "understand")
    builder.add_edge("understand", "policy")
    builder.add_conditional_edges(
        "policy",
        _route_after_policy,
        {
            "shop": "shop",
            "confirm_gate": "confirm_gate",
            "track": "track",
            "respond": "respond",
        },
    )
    builder.add_edge("shop", "preview")
    builder.add_conditional_edges(
        "preview",
        _route_after_preview,
        {
            "shop": "shop",
            "respond": "respond",
        },
    )
    builder.add_edge("confirm_gate", "respond")
    builder.add_edge("track", "respond")
    builder.add_edge("respond", END)

    return builder.compile(checkpointer=checkpointer)
