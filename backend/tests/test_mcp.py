import asyncio

from fastapi.testclient import TestClient

from app.auth import create_access_token
from app.main import app
from app.mcp_server import mcp

EXPECTED_TOOLS = {
    "get_profile",
    "search_restaurants",
    "get_menu",
    "add_to_cart",
    "update_cart_item",
    "clear_cart",
    "view_cart",
    "preview_order",
    "place_order",
    "track_order",
    "cancel_order",
}


def test_mcp_exposes_all_11_tools_with_safe_schemas() -> None:
    tools = asyncio.run(mcp.list_tools())
    names = {t.name for t in tools}
    assert names == EXPECTED_TOOLS

    for t in tools:
        schema = t.inputSchema or {}
        props = set((schema.get("properties") or {}).keys())
        # Structural security invariants: no tool accepts user_id or delivery address.
        assert "user_id" not in props, f"{t.name} must not accept user_id"
        assert "address" not in props, f"{t.name} must not accept address"
        assert "address_line" not in props, f"{t.name} must not accept address_line"
        assert t.outputSchema is not None, f"{t.name} should declare a Pydantic outputSchema"

    place_tool = next(t for t in tools if t.name == "place_order")
    assert "confirmation_id" in (place_tool.inputSchema.get("required") or [])
    assert "confirm" in (place_tool.description or "").lower()


def test_mcp_http_auth_and_protocol() -> None:
    """Single TestClient lifespan (StreamableHTTPSessionManager.run() is single-use)."""
    token = create_access_token("00000000-0000-0000-0000-000000000001")
    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/json, text/event-stream",
        "Content-Type": "application/json",
    }
    init_payload = {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "initialize",
        "params": {
            "protocolVersion": "2025-03-26",
            "capabilities": {},
            "clientInfo": {"name": "pytest", "version": "1.0"},
        },
    }
    list_payload = {
        "jsonrpc": "2.0",
        "id": 2,
        "method": "tools/list",
        "params": {},
    }

    with TestClient(app) as client:
        # Missing / invalid Bearer token -> 401 with no redirect on /mcp or /mcp/
        assert client.post("/mcp", json={}, follow_redirects=False).status_code == 401
        assert client.post("/mcp/", json={}, follow_redirects=False).status_code == 401
        assert (
            client.post(
                "/mcp",
                json={},
                headers={"Authorization": "Bearer not-a-real-jwt"},
                follow_redirects=False,
            ).status_code
            == 401
        )

        # Valid Bearer token -> initialize + tools/list work on both /mcp and /mcp/
        r_init = client.post("/mcp", json=init_payload, headers=headers, follow_redirects=False)
        assert r_init.status_code == 200, r_init.text
        assert "result" in r_init.json()

        r_list = client.post("/mcp/", json=list_payload, headers=headers, follow_redirects=False)
        assert r_list.status_code == 200, r_list.text
        listed = {t["name"] for t in r_list.json()["result"]["tools"]}
        assert listed == EXPECTED_TOOLS
