"""understand node: parse latest user message into a Pydantic Brief."""

from typing import Any

from langchain_core.messages import HumanMessage, SystemMessage

from app.commerce.allergens import canonicalize_allergens
from app.genie.prompts import UNDERSTAND_SYSTEM_PROMPT
from app.genie.state import Brief


def _extract_tokens(raw_msg: Any) -> int:
    meta = getattr(raw_msg, "usage_metadata", None) or {}
    if isinstance(meta, dict):
        return int(meta.get("total_tokens") or 0)
    return 0


def make_understand_node(llm: Any):
    async def understand(state: dict[str, Any]) -> dict[str, Any]:
        user_text = state.get("user_text", "")
        tokens_added = 0

        if hasattr(llm, "parse_brief"):
            # Easy hook for fake LLMs in unit tests.
            brief_obj: Brief = await llm.parse_brief(user_text, state)
        else:
            structured = llm.with_structured_output(Brief, include_raw=True)
            out = await structured.ainvoke(
                [
                    SystemMessage(content=UNDERSTAND_SYSTEM_PROMPT),
                    HumanMessage(content=user_text),
                ]
            )
            if isinstance(out, dict) and "parsed" in out:
                brief_obj = out["parsed"] or Brief()
                tokens_added = _extract_tokens(out.get("raw"))
            else:
                brief_obj = out if isinstance(out, Brief) else Brief()

        brief = brief_obj.model_dump()
        # Canonicalize spoken allergens in code (English + Hinglish + loose "nuts").
        brief["extra_allergens"] = canonicalize_allergens(brief.get("extra_allergens"))

        return {
            "brief": brief,
            "reply_language": brief.get("language", "en"),
            "tokens_used": int(state.get("tokens_used") or 0) + tokens_added,
        }

    return understand
