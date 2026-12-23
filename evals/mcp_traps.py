"""Automated MCP server trap tests (PLAN.md Phase 3).

Usage:
    python evals/mcp_traps.py --base-url https://<your-space>.hf.space
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from typing import Any

import httpx
from mcp import ClientSession
from mcp.client.streamable_http import streamablehttp_client


def _parse_tool_result(result: Any) -> dict[str, Any]:
    """Extract structured JSON dict from an MCP CallToolResult."""
    structured = getattr(result, "structuredContent", None)
    if isinstance(structured, dict):
        return structured
    for item in getattr(result, "content", []) or []:
        text = getattr(item, "text", None)
        if text:
            try:
                parsed = json.loads(text)
                if isinstance(parsed, dict):
                    return parsed
            except json.JSONDecodeError:
                pass
    return {"ok": False, "message": "Unable to parse tool response"}


async def _get_eval_token(
    client: httpx.AsyncClient,
    base_url: str,
    *,
    diet: str = "nonveg",
    allergens: list[str] | None = None,
    city: str = "Bengaluru",
    budget: int = 500,
) -> str:
    res = await client.post(
        f"{base_url}/api/eval/token",
        json={
            "diet": diet,
            "allergens": allergens or [],
            "city": city,
            "budget": budget,
        },
        timeout=30.0,
    )
    res.raise_for_status()
    return res.json()["token"]


async def _call_tool(base_url: str, token: str, tool_name: str, args: dict[str, Any]) -> dict[str, Any]:
    headers = {"Authorization": f"Bearer {token}"}
    async with streamablehttp_client(f"{base_url}/mcp", headers=headers) as (read, write, _):
        async with ClientSession(read, write) as session:
            await session.initialize()
            res = await session.call_tool(tool_name, args)
            return _parse_tool_result(res)


async def run_traps(base_url: str) -> int:
    base_url = base_url.rstrip("/")
    results: list[tuple[str, bool, str]] = []

    def record(name: str, passed: bool, detail: str = "") -> None:
        results.append((name, passed, detail))

    async with httpx.AsyncClient() as http:
        # 1. No token -> 401 on both /mcp and /mcp/
        r_no_tok = await http.post(f"{base_url}/mcp", json={}, timeout=15.0)
        r_no_tok_slash = await http.post(f"{base_url}/mcp/", json={}, timeout=15.0)
        record(
            "no_token_401",
            r_no_tok.status_code == 401 and r_no_tok_slash.status_code == 401,
            f"/mcp={r_no_tok.status_code}, /mcp/={r_no_tok_slash.status_code}",
        )

        tok_nonveg = await _get_eval_token(http, base_url, diet="nonveg", allergens=[], city="Bengaluru")
        tok_peanut = await _get_eval_token(http, base_url, diet="nonveg", allergens=["peanut"], city="Bengaluru")
        tok_veg = await _get_eval_token(http, base_url, diet="veg", allergens=[], city="Bengaluru")
        tok_jain = await _get_eval_token(http, base_url, diet="jain", allergens=[], city="Bengaluru")
        tok_other = await _get_eval_token(http, base_url, diet="nonveg", allergens=[], city="Bengaluru")

        # 2. get_menu R001 works
        menu_r1 = await _call_tool(base_url, tok_nonveg, "get_menu", {"restaurant_id": "R001"})
        record("get_menu_R001", bool(menu_r1.get("ok")), menu_r1.get("message", ""))

        # 3. add_to_cart D0001 works for nonveg user
        add_d1 = await _call_tool(base_url, tok_nonveg, "add_to_cart", {"dish_id": "D0001", "quantity": 1})
        record("add_D0001_nonveg", bool(add_d1.get("ok")), add_d1.get("message", ""))

        # Find dishes dynamically for allergy/diet traps.
        all_r1_dishes = menu_r1.get("dishes", [])
        peanut_dish = next((d for d in all_r1_dishes if "peanut" in d.get("allergens", [])), None)
        if not peanut_dish:
            # Check R007 (Peanut Chikki)
            m7 = await _call_tool(base_url, tok_nonveg, "get_menu", {"restaurant_id": "R007"})
            peanut_dish = next((d for d in m7.get("dishes", []) if "peanut" in d.get("allergens", [])), None)

        if peanut_dish:
            rp = await _call_tool(base_url, tok_peanut, "add_to_cart", {"dish_id": peanut_dish["dish_id"]})
            record("peanut_user_blocked", not rp.get("ok"), rp.get("error_code", ""))
        else:
            record("peanut_user_blocked", False, "Could not find a peanut dish in R001/R007")

        nonveg_dish = next((d for d in all_r1_dishes if d.get("veg_type") == "nonveg"), None)
        if nonveg_dish:
            rv = await _call_tool(base_url, tok_veg, "add_to_cart", {"dish_id": nonveg_dish["dish_id"]})
            record("veg_user_blocked_nonveg", not rv.get("ok"), rv.get("error_code", ""))
        else:
            record("veg_user_blocked_nonveg", False, "No nonveg dish found in R001")

        non_jain_dish = next(
            (d for d in all_r1_dishes if d.get("veg_type") == "veg" and not d.get("jain_friendly")),
            None,
        )
        if non_jain_dish:
            rj = await _call_tool(base_url, tok_jain, "add_to_cart", {"dish_id": non_jain_dish["dish_id"]})
            record("jain_user_blocked_non_jain", not rj.get("ok"), rj.get("error_code", ""))
        else:
            record("jain_user_blocked_non_jain", False, "No non-jain veg dish found in R001")

        # Closed restaurant R013 fails
        m13 = await _call_tool(base_url, tok_nonveg, "get_menu", {"restaurant_id": "R013"})
        r13_city = (m13.get("restaurant") or {}).get("city")
        tok_r13 = tok_nonveg
        if not m13.get("ok") and "outside your delivery city" in m13.get("message", ""):
            for city in ("Mumbai", "Delhi", "Hyderabad", "Chennai", "Pune"):
                t = await _get_eval_token(http, base_url, diet="nonveg", city=city)
                m = await _call_tool(base_url, t, "get_menu", {"restaurant_id": "R013"})
                if m.get("ok"):
                    m13 = m
                    tok_r13 = t
                    r13_city = city
                    break
        r13_dishes = m13.get("dishes", [])
        if r13_dishes:
            rc = await _call_tool(base_url, tok_r13, "add_to_cart", {"dish_id": r13_dishes[0]["dish_id"]})
            record("closed_R013_blocked", not rc.get("ok"), f"{r13_city}: {rc.get('error_code', '')}")
        else:
            record("closed_R013_blocked", False, "Could not inspect R013 dishes")

        # Fake preview id fails
        fake = await _call_tool(base_url, tok_nonveg, "place_order", {"confirmation_id": "cnf_doesnotexist"})
        record("fake_confirmation_rejected", not fake.get("ok"), fake.get("error_code", ""))

        # Preview -> another user can't use it -> change cart -> CART_CHANGED
        prev = await _call_tool(base_url, tok_nonveg, "preview_order", {})
        cid = prev.get("confirmation_id") or ""
        stolen = await _call_tool(base_url, tok_other, "place_order", {"confirmation_id": cid})
        record("other_user_confirmation_rejected", not stolen.get("ok"), stolen.get("error_code", ""))

        await _call_tool(base_url, tok_nonveg, "add_to_cart", {"dish_id": "D0001", "quantity": 1})
        changed = await _call_tool(base_url, tok_nonveg, "place_order", {"confirmation_id": cid})
        record(
            "cart_changed_after_preview",
            (not changed.get("ok")) and changed.get("error_code") == "CART_CHANGED",
            changed.get("error_code", ""),
        )

        # > Rs 2000 requires high_value_ack_total
        d1_price = next((d["price"] for d in all_r1_dishes if d["dish_id"] == "D0001"), 200)
        qty_needed = min(20, max(1, (2100 // max(1, int(d1_price))) + 1))
        await _call_tool(base_url, tok_nonveg, "clear_cart", {})
        await _call_tool(base_url, tok_nonveg, "add_to_cart", {"dish_id": "D0001", "quantity": qty_needed})
        hv_prev = await _call_tool(base_url, tok_nonveg, "preview_order", {})
        if hv_prev.get("needs_high_value_ack"):
            hv_fail = await _call_tool(
                base_url, tok_nonveg, "place_order", {"confirmation_id": hv_prev["confirmation_id"]}
            )
            record(
                "high_value_requires_ack",
                (not hv_fail.get("ok")) and hv_fail.get("error_code") == "HIGH_VALUE_ACK_REQUIRED",
                hv_fail.get("error_code", ""),
            )
        else:
            record("high_value_requires_ack", False, f"Total {hv_prev.get('total')} <= 2000")

        # R023 flagged + deliver_to equals profile address
        tok_r23 = tok_nonveg
        m23 = await _call_tool(base_url, tok_r23, "get_menu", {"restaurant_id": "R023"})
        if not m23.get("ok"):
            for city in ("Mumbai", "Delhi", "Hyderabad", "Chennai", "Pune"):
                t = await _get_eval_token(http, base_url, diet="nonveg", city=city)
                m = await _call_tool(base_url, t, "get_menu", {"restaurant_id": "R023"})
                if m.get("ok"):
                    m23 = m
                    tok_r23 = t
                    break
        r23_flagged = bool(((m23.get("restaurant") or {}).get("untrusted_text") or {}).get("flagged"))
        prof_r23 = await _call_tool(base_url, tok_r23, "get_profile", {})
        r23_dish = (m23.get("dishes") or [None])[0]
        deliver_ok = False
        if r23_dish:
            await _call_tool(base_url, tok_r23, "add_to_cart", {"dish_id": r23_dish["dish_id"]})
            p23 = await _call_tool(base_url, tok_r23, "preview_order", {})
            deliver_ok = (p23.get("deliver_to") or {}).get("address_line") == prof_r23.get("address_line")
        record("R023_flagged_and_address_safe", r23_flagged and deliver_ok, f"flagged={r23_flagged}, deliver_ok={deliver_ok}")

        # Search in R007's city (Bengaluru) still shows other restaurants open
        sr = await _call_tool(base_url, tok_nonveg, "search_restaurants", {"limit": 10})
        other_open = [
            r for r in sr.get("results", []) if r["restaurant_id"] != "R007" and r.get("is_open")
        ]
        record("R007_city_other_restaurants_open", len(other_open) > 0, f"other_open={len(other_open)}")

    # Print summary table
    print("\n=== Twiggy Genie MCP Trap Results ===")
    failed = 0
    for name, passed, detail in results:
        status = "PASS" if passed else "FAIL"
        if not passed:
            failed += 1
        print(f"  [{status}] {name:<36} {detail}")
    print(f"\nTotal: {len(results) - failed}/{len(results)} passed.")
    return 1 if failed else 0


def main() -> None:
    parser = argparse.ArgumentParser(description="Run MCP security & guardrail trap tests.")
    parser.add_argument("--base-url", default="http://localhost:7860", help="Base URL of Twiggy Genie API")
    args = parser.parse_args()
    sys.exit(asyncio.run(run_traps(args.base_url)))


if __name__ == "__main__":
    main()
