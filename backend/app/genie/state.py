"""State and structured Brief schema for Genie (LangGraph)."""

from typing import Annotated, Any, Literal, TypedDict

from pydantic import BaseModel, Field

IntentKind = Literal[
    "order_request",
    "modify_cart",
    "confirm",
    "decline",
    "track",
    "cancel",
    "usual",
    "smalltalk",
]


class Brief(BaseModel):
    """Structured parse of the user's latest message produced by `understand`."""

    kind: IntentKind = "order_request"
    dishes: list[str] = Field(default_factory=list)
    cuisine: str | None = None
    max_total: int | None = None
    max_eta: int | None = None
    min_spice: int | None = None
    max_spice: int | None = None
    qty: int | None = None
    extra_allergens: list[str] = Field(default_factory=list)
    restaurant_name: str | None = None
    references: list[str] = Field(default_factory=list)
    language: Literal["en", "hinglish"] = "en"
    order_id: str | None = None


def _append_messages(
    existing: list[dict[str, str]] | None,
    new: list[dict[str, str]] | None,
) -> list[dict[str, str]]:
    return [*(existing or []), *(new or [])][-20:]


class GenieState(TypedDict, total=False):
    messages: Annotated[list[dict[str, str]], _append_messages]
    user_text: str
    user_id: str
    token: str
    profile: dict[str, Any]
    cart: dict[str, Any]
    context_info: dict[str, Any]
    brief: dict[str, Any]
    pending_preview: dict[str, Any] | None
    asked_once: bool
    action: str
    ask_payload: dict[str, Any] | None
    trace: list[dict[str, Any]]
    events: list[dict[str, Any]]
    reply_language: str
    template_lines: list[str]
    reply: str
    tokens_used: int
    cart_changed: bool
    shop_repair_note: str | None
    shop_repair_done: bool
    tool_calls_count: int
    order_placed: dict[str, Any] | None
