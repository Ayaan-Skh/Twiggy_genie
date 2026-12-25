from contextlib import asynccontextmanager
from collections.abc import AsyncIterator

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.requests import Request
from starlette.types import ASGIApp, Receive, Scope, Send

from app.auth import decode_access_token
from app.config import settings
from app.mcp_server import mcp
from app.routers import auth, chat, commerce, context, eval as eval_router, health, orders, profile


class McpAuthAndPathMiddleware:
    """Protect /mcp with Bearer JWT (401) and avoid trailing-slash redirects on /mcp."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "http":
            path = scope.get("path", "")
            if path == "/mcp" or path.startswith("/mcp/"):
                # Normalize /mcp -> /mcp/ so clients don't hit a 307 redirect.
                if path == "/mcp":
                    scope = dict(scope)
                    scope["path"] = "/mcp/"

                req = Request(scope)
                auth_header = (
                    req.headers.get("authorization")
                    or req.headers.get("Authorization")
                    or ""
                )
                if not auth_header.lower().startswith("bearer "):
                    res = JSONResponse(
                        status_code=401,
                        content={"ok": False, "error_code": "UNAUTHORIZED", "message": "Missing Bearer token."},
                    )
                    await res(scope, receive, send)
                    return

                token = auth_header.split(" ", 1)[1].strip()
                try:
                    decode_access_token(token)
                except HTTPException as exc:
                    res = JSONResponse(
                        status_code=401,
                        content={"ok": False, "error_code": "UNAUTHORIZED", "message": str(exc.detail)},
                    )
                    await res(scope, receive, send)
                    return

        await self.app(scope, receive, send)


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    """Run FastMCP's session manager inside FastAPI's lifespan."""
    async with mcp.session_manager.run():
        yield


app = FastAPI(title="Twiggy Genie API", version="0.1.0", lifespan=lifespan)

app.add_middleware(McpAuthAndPathMiddleware)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.allowed_origins_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(health.router)
app.include_router(auth.router)
app.include_router(profile.router)
app.include_router(eval_router.router)
app.include_router(commerce.router)
app.include_router(orders.router)
app.include_router(chat.router)
app.include_router(context.router)

app.mount("/mcp", mcp.streamable_http_app())
