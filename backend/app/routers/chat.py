"""POST /api/chat/stream — SSE streaming endpoint for Genie (PLAN.md Part 3.8)."""

from collections.abc import AsyncIterator
import json
import time
from typing import Any

from fastapi import APIRouter, Depends, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from app.auth import get_current_user
from app.config import settings
from app.genie.graph import build_graph, make_gemini_llm, make_mcp_tools_loader

router = APIRouter(prefix="/api/chat", tags=["chat"])


class ChatStreamRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=2000)
    conversation_id: str = Field(default="default", min_length=1, max_length=120)


def _format_sse(event: str, data: dict[str, Any]) -> str:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


def _extract_bearer(request: Request) -> str:
    auth_header = request.headers.get("authorization") or ""
    if auth_header.lower().startswith("bearer "):
        return auth_header.split(" ", 1)[1].strip()
    return ""


async def _stream_genie(
    *,
    message: str,
    conversation_id: str,
    token: str,
    user: dict[str, Any],
    base_url: str,
) -> AsyncIterator[str]:
    t0 = time.perf_counter()
    mcp_url = f"{base_url.rstrip('/')}/mcp"
    thread_id = f"{user['id']}:{conversation_id}"

    llm = make_gemini_llm()
    load_tools_fn = make_mcp_tools_loader(mcp_url)

    async def _run_with_checkpointer(checkpointer: Any = None) -> dict[str, Any]:
        graph = build_graph(
            llm=llm,
            load_tools_fn=load_tools_fn,
            checkpointer=checkpointer,
        )
        return await graph.ainvoke(
            {
                "user_text": message,
                "user_id": user["id"],
                "token": token,
                "profile": user,
                "tokens_used": 0,
            },
            config={"configurable": {"thread_id": thread_id}},
        )

    # Use Postgres checkpointer on Neon when DATABASE_URL is configured.
    if settings.DATABASE_URL:
        from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver

        async with AsyncPostgresSaver.from_conn_string(settings.DATABASE_URL) as saver:
            await saver.setup()
            result = await _run_with_checkpointer(saver)
    else:
        result = await _run_with_checkpointer(None)

    for ev in result.get("events") or []:
        yield _format_sse(ev["event"], ev["data"])

    reply = str(result.get("reply") or "")
    if reply:
        yield _format_sse("token", {"text": reply})

    latency_ms = int((time.perf_counter() - t0) * 1000)
    yield _format_sse(
        "done",
        {
            "latency_ms": latency_ms,
            "tool_calls": int(result.get("tool_calls_count") or 0),
            "tokens": int(result.get("tokens_used") or 0),
        },
    )


@router.post("/stream")
async def chat_stream(
    payload: ChatStreamRequest,
    request: Request,
    user: dict[str, Any] = Depends(get_current_user),
) -> StreamingResponse:
    token = _extract_bearer(request)
    base_url = str(request.base_url)

    return StreamingResponse(
        _stream_genie(
            message=payload.message,
            conversation_id=payload.conversation_id,
            token=token,
            user=user,
            base_url=base_url,
        ),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
