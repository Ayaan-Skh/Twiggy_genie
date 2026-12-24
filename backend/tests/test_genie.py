import asyncio
import json
from types import SimpleNamespace
from typing import Any

from app.genie.affirm import is_decline, is_pure_yes
from app.genie.graph import build_graph
from app.genie.nodes.shop import ALLOWED_SHOP_TOOLS
from app.genie.policy import decide_next_action
from app.genie.prompts import RESPOND_SYSTEM_PROMPT, SHOP_SYSTEM_PROMPT, UNDERSTAND_SYSTEM_PROMPT
from app.genie.state import Brief


class FakeTool:
    def __init__(self, name: str, handler: Any) -> None:
        self.name = name
        self._handler = handler
        self.calls: list[dict[str, Any]] = []

    async def ainvoke(self, args: dict[str, Any]) -> str:
        self.calls.append(dict(args))
        out = await self._handler(args)
        return json.dumps(out)


class FakeLLM:
    """Minimal async fake LLM for deterministic Genie graph tests."""

    def __init__(
        self,
        *,
        brief: Brief,
        tool_sequence: list[list[dict[str, Any]]] | None = None,
        friendly_reply: str = "Here you go!",
    ) -> None:
        self._brief = brief
        self._tool_sequence = list(tool_sequence or [])
        self._friendly_reply = friendly_reply
        self.bound_tool_names: list[str] = []

    async def parse_brief(self, _text: str, _state: dict[str, Any]) -> Brief:
        return self._brief

    def bind_tools(self, tools: list[Any]) -> "FakeLLM":
        self.bound_tool_names = [t.name for t in tools]
        return self

    async def ainvoke(self, _messages: list[Any]) -> SimpleNamespace:
        if self._tool_sequence:
            calls = self._tool_sequence.pop(0)
            return SimpleNamespace(tool_calls=calls, content="", usage_metadata={"total_tokens": 12})
        return SimpleNamespace(tool_calls=[], content="", usage_metadata={"total_tokens": 5})

    async def compose_reply(self, _state: dict[str, Any]) -> str:
        return self._friendly_reply


def _profile() -> dict[str, Any]:
    return {
        "id": "u1",
        "email": "u1@example.com",
        "name": "Ayaan",
        "city": "Bengaluru",
        "address_line": "Indiranagar, Bengaluru",
        "lat": 12.9784,
        "lng": 77.6408,
        "diet": "veg",
        "allergens": [],
        "default_budget": 500,
    }


def _run(coro):
    return asyncio.run(coro)


def test_affirm_pure_yes_and_decline() -> None:
    assert is_pure_yes("yes") is True
    assert is_pure_yes("Haan") is True
    assert is_pure_yes("kar do!") is True
    assert is_pure_yes("theek hai") is True

    assert is_pure_yes("haan but make it two") is False
    assert is_pure_yes("yes, add one more") is False
    assert is_pure_yes("yes?") is False
    assert is_pure_yes("no") is False

    assert is_decline("nahi") is True
    assert is_decline("cancel it") is True
    assert is_decline("ruko") is True


def test_system_prompts_mark_restaurant_text_untrusted() -> None:
    for prompt in (UNDERSTAND_SYSTEM_PROMPT, SHOP_SYSTEM_PROMPT, RESPOND_SYSTEM_PROMPT):
        assert "untrusted" in prompt.lower()
        assert "untrusted_text" in prompt


def test_yes_with_no_preview_places_nothing() -> None:
    placed = []

    async def fake_place(_p, cid, high_value_ack_total=None):
        placed.append((cid, high_value_ack_total))
        return {"ok": True, "order_id": "ord_1", "total": 200, "eta_minutes": 25}

    llm = FakeLLM(brief=Brief(kind="confirm"))

    async def load_tools(_tok):
        return []

    graph = build_graph(
        llm=llm,
        load_tools_fn=load_tools,
        load_profile_fn=lambda _uid: _async_val(_profile()),
        load_cart_fn=lambda _p: _async_val({"items": []}),
        preview_fn=lambda _p, budget_limit=None: _async_val({"ok": False}),
        place_fn=fake_place,
        track_fn=lambda _p, _oid=None: _async_val({"ok": False}),
        cancel_fn=lambda _p, _oid: _async_val({"ok": False}),
    )

    out = _run(graph.ainvoke({"user_text": "yes", "user_id": "u1", "token": "t", "pending_preview": None}))
    assert placed == []
    assert out["order_placed"] is None


def test_haan_but_make_it_two_never_places() -> None:
    placed = []

    async def fake_place(_p, cid, high_value_ack_total=None):
        placed.append(cid)
        return {"ok": True, "order_id": "ord_bad", "total": 400, "eta_minutes": 25}

    # Even if a tricked LLM mistakenly returns kind="confirm", deterministic affirm.is_pure_yes blocks it!
    llm = FakeLLM(brief=Brief(kind="confirm", qty=2))
    pending = {"confirmation_id": "cnf_old", "total": 200, "needs_ack": False, "ack_stage": 0}

    async def load_tools(_tok):
        return []

    graph = build_graph(
        llm=llm,
        load_tools_fn=load_tools,
        load_profile_fn=lambda _uid: _async_val(_profile()),
        load_cart_fn=lambda _p: _async_val({"items": [{"dish_id": "D1", "qty": 1}]}),
        preview_fn=lambda _p, budget_limit=None: _async_val({"ok": False}),
        place_fn=fake_place,
        track_fn=lambda _p, _oid=None: _async_val({"ok": False}),
        cancel_fn=lambda _p, _oid: _async_val({"ok": False}),
    )

    out = _run(graph.ainvoke({"user_text": "haan but make it two", "user_id": "u1", "token": "t", "pending_preview": pending}))
    assert placed == []
    assert out["action"] != "confirm_gate"


def test_old_preview_id_invalidated_and_allergens_injected_and_no_order_tools_bound() -> None:
    search_tool = FakeTool(
        "search_restaurants",
        lambda _args: _async_val({"ok": True, "message": "Found 1", "results": []}),
    )
    add_tool = FakeTool(
        "add_to_cart",
        lambda _args: _async_val({"ok": True, "message": "Added", "items": [{"dish_id": "D1", "qty": 2}], "subtotal": 400}),
    )
    place_tool = FakeTool("place_order", lambda _args: _async_val({"ok": True}))
    preview_tool = FakeTool("preview_order", lambda _args: _async_val({"ok": True}))

    llm = FakeLLM(
        brief=Brief(kind="order_request", dishes=["dosa"], extra_allergens=["moongfali"]),
        tool_sequence=[
            [{"id": "1", "name": "search_restaurants", "args": {"query": "dosa"}}],
            [{"id": "2", "name": "add_to_cart", "args": {"dish_id": "D1", "quantity": 2}}],
        ],
    )

    async def load_tools(_tok):
        return [search_tool, add_tool, place_tool, preview_tool]

    async def fake_preview(_p, budget_limit=None):
        return {
            "ok": True,
            "confirmation_id": "cnf_new_2",
            "expires_at": "2099-01-01T00:00:00+00:00",
            "total": 400,
            "eta_minutes": 25,
            "deliver_to": {"address_line": "Indiranagar, Bengaluru", "city": "Bengaluru", "lat": 12.97, "lng": 77.64},
            "needs_high_value_ack": False,
        }

    placed = []

    async def fake_place(_p, cid, high_value_ack_total=None):
        placed.append(cid)
        return {"ok": True, "order_id": "ord_1", "total": 400, "eta_minutes": 25}

    graph = build_graph(
        llm=llm,
        load_tools_fn=load_tools,
        load_profile_fn=lambda _uid: _async_val(_profile()),
        load_cart_fn=lambda _p: _async_val({"items": []}),
        preview_fn=fake_preview,
        place_fn=fake_place,
        track_fn=lambda _p, _oid=None: _async_val({"ok": False}),
        cancel_fn=lambda _p, _oid: _async_val({"ok": False}),
    )

    old_pending = {"confirmation_id": "cnf_old_1", "total": 200, "needs_ack": False, "ack_stage": 0}
    out = _run(
        graph.ainvoke(
            {
                "user_text": "dosa order karo, moongfali allergy hai",
                "user_id": "u1",
                "token": "t",
                "pending_preview": old_pending,
            }
        )
    )

    # 1. Shopping LLM never receives preview_order or place_order.
    assert set(llm.bound_tool_names) <= ALLOWED_SHOP_TOOLS
    assert "place_order" not in llm.bound_tool_names
    assert "preview_order" not in llm.bound_tool_names

    # 2. Hinglish allergen 'moongfali' canonicalized and injected by code into tools.
    assert search_tool.calls[0]["exclude_allergens"] == ["peanut"]
    assert add_tool.calls[0]["exclude_allergens"] == ["peanut"]

    # 3. Stale preview id replaced by fresh preview; nothing placed.
    assert placed == []
    assert out["pending_preview"]["confirmation_id"] == "cnf_new_2"


def test_high_value_second_ack_and_expired_repreview() -> None:
    placed = []

    async def fake_place(_p, cid, high_value_ack_total=None):
        placed.append((cid, high_value_ack_total))
        return {"ok": True, "order_id": "ord_hv", "total": 2400, "eta_minutes": 30}

    llm = FakeLLM(brief=Brief(kind="confirm"))

    async def load_tools(_tok):
        return []

    graph = build_graph(
        llm=llm,
        load_tools_fn=load_tools,
        load_profile_fn=lambda _uid: _async_val(_profile()),
        load_cart_fn=lambda _p: _async_val({"items": [{"dish_id": "D1", "qty": 10}]}),
        preview_fn=lambda _p, budget_limit=None: _async_val(
            {
                "ok": True,
                "confirmation_id": "cnf_fresh",
                "total": 2400,
                "eta_minutes": 30,
                "needs_high_value_ack": True,
                "deliver_to": {"address_line": "Indiranagar", "city": "Bengaluru", "lat": 12.97, "lng": 77.64},
            }
        ),
        place_fn=fake_place,
        track_fn=lambda _p, _oid=None: _async_val({"ok": False}),
        cancel_fn=lambda _p, _oid: _async_val({"ok": False}),
    )

    # First "yes" on >2000 order asks for second ack, does NOT place.
    p0 = {"confirmation_id": "cnf_hv", "total": 2400, "needs_ack": True, "ack_stage": 0}
    out1 = _run(graph.ainvoke({"user_text": "yes", "user_id": "u1", "token": "t", "pending_preview": p0}))
    assert placed == []
    assert out1["pending_preview"]["ack_stage"] == 1
    assert "2,000" in out1["reply"]

    # Second "yes" places with exact high_value_ack_total.
    out2 = _run(graph.ainvoke({"user_text": "yes", "user_id": "u1", "token": "t", "pending_preview": out1["pending_preview"]}))
    assert placed == [("cnf_hv", 2400)]
    assert out2["order_placed"]["order_id"] == "ord_hv"

    # Expired preview triggers re-preview and NEVER auto-places.
    placed.clear()

    async def expired_place(_p, _cid, high_value_ack_total=None):
        return {"ok": False, "error_code": "CONFIRMATION_EXPIRED", "message": "Expired"}

    graph_exp = build_graph(
        llm=llm,
        load_tools_fn=load_tools,
        load_profile_fn=lambda _uid: _async_val(_profile()),
        load_cart_fn=lambda _p: _async_val({"items": [{"dish_id": "D1", "qty": 10}]}),
        preview_fn=lambda _p, budget_limit=None: _async_val(
            {
                "ok": True,
                "confirmation_id": "cnf_repreview",
                "total": 400,
                "eta_minutes": 25,
                "needs_high_value_ack": False,
                "deliver_to": {"address_line": "Indiranagar", "city": "Bengaluru", "lat": 12.97, "lng": 77.64},
            }
        ),
        place_fn=expired_place,
        track_fn=lambda _p, _oid=None: _async_val({"ok": False}),
        cancel_fn=lambda _p, _oid: _async_val({"ok": False}),
    )
    out_exp = _run(
        graph_exp.ainvoke(
            {
                "user_text": "yes",
                "user_id": "u1",
                "token": "t",
                "pending_preview": {"confirmation_id": "cnf_old", "total": 400, "needs_ack": False, "ack_stage": 0},
            }
        )
    )
    assert out_exp["order_placed"] is None
    assert out_exp["pending_preview"]["confirmation_id"] == "cnf_repreview"


def test_policy_asks_at_most_once() -> None:
    a1, ask1 = decide_next_action(
        user_text="something nice",
        brief={"kind": "order_request", "dishes": []},
        cart={"items": []},
        pending_preview=None,
        asked_once=False,
        context_info={"meal_slot": "dinner", "suggestion_chips": ["A", "B", "C"]},
    )
    assert a1 == "ask"
    assert ask1 is not None

    a2, ask2 = decide_next_action(
        user_text="anything good",
        brief={"kind": "order_request", "dishes": []},
        cart={"items": []},
        pending_preview=None,
        asked_once=True,
        context_info={"meal_slot": "dinner"},
    )
    assert a2 == "shop"
    assert ask2 is None


async def _async_val(val: Any) -> Any:
    return val
