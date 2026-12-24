"""respond node: exact code templates for numbers/safety + optional short LLM line."""

from typing import Any

from langchain_core.messages import HumanMessage, SystemMessage

from app.genie.prompts import RESPOND_SYSTEM_PROMPT


def _extract_tokens(msg: Any) -> int:
    meta = getattr(msg, "usage_metadata", None) or {}
    if isinstance(meta, dict):
        return int(meta.get("total_tokens") or 0)
    return 0


def make_respond_node(llm: Any):
    async def respond(state: dict[str, Any]) -> dict[str, Any]:
        template_lines = list(state.get("template_lines") or [])
        ask_payload = state.get("ask_payload")
        events = list(state.get("events") or [])
        tokens_used = int(state.get("tokens_used") or 0)
        lang = state.get("reply_language", "en")
        brief = state.get("brief") or {}

        if ask_payload:
            events.append({"event": "ask", "data": ask_payload})
            reply = ask_payload["question"]
            return {
                "reply": reply,
                "events": events,
                "asked_once": True,
                "messages": [
                    {"role": "user", "content": state.get("user_text", "")},
                    {"role": "assistant", "content": reply},
                ],
            }

        if brief.get("kind") == "decline" and not template_lines:
            template_lines.append(
                "No problem, I won't place the order. Tell me if you want to change anything."
                if lang == "en"
                else "Koi baat nahi, order place nahi kiya. Kuch badalna ho toh batao."
            )

        friendly_line = ""
        if hasattr(llm, "compose_reply"):
            friendly_line = await llm.compose_reply(state)
        elif brief.get("kind") == "smalltalk" or not template_lines:
            try:
                msg = await llm.ainvoke(
                    [
                        SystemMessage(content=RESPOND_SYSTEM_PROMPT),
                        HumanMessage(
                            content=(
                                f"Language: {lang}\n"
                                f"User said: {state.get('user_text', '')}\n"
                                f"Facts already shown: {template_lines}"
                            )
                        ),
                    ]
                )
                tokens_used += _extract_tokens(msg)
                friendly_line = str(getattr(msg, "content", "") or "").strip()
            except Exception:
                friendly_line = ""

        parts = [p for p in [friendly_line, *template_lines] if p]
        reply = "\n".join(parts) if parts else "How can I help with your order?"

        return {
            "reply": reply,
            "events": events,
            "tokens_used": tokens_used,
            "messages": [
                {"role": "user", "content": state.get("user_text", "")},
                {"role": "assistant", "content": reply},
            ],
        }

    return respond
