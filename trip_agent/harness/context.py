"""Small context builder that keeps constraints and recent interactions."""
from __future__ import annotations
import json
from typing import Any
from trip_agent.harness.prompts import MAIN_SYSTEM_PROMPT


def estimate_tokens(value: str) -> int:
    """Conservative-enough token estimate used to bound model context."""
    return max(1, (len(value) + 3) // 4)


class ContextBuilder:
    """Summarize old turns and retain the state block plus recent turns."""
    def __init__(self, budget_tokens: int = 6000, keep_recent: int = 8) -> None:
        self.budget_tokens = budget_tokens
        self.keep_recent = keep_recent

    def build(self, messages: list[dict[str, Any]], state_block: str, memories: list[str] | None = None, procedures: str = "") -> list[dict[str, Any]]:
        fixed = MAIN_SYSTEM_PROMPT + "\n\nTRIP STATE\n" + state_block
        extras = "\n\nPROCEDURES\n" + procedures if procedures else ""
        if memories:
            extras += "\n\nRELEVANT MEMORY\n" + "\n".join(memories)
        reserve = max(1, self.budget_tokens - estimate_tokens(fixed + extras))
        recent = messages[-self.keep_recent:]
        old = messages[:-self.keep_recent] if len(messages) > self.keep_recent else []
        summary = self._summarize(old)
        result = [{"role":"system","content":fixed + extras + ("\n\nRUNNING SUMMARY\n" + summary if summary else "")}]
        token_total = sum(estimate_tokens(x["content"]) for x in result)
        accepted: list[dict[str,Any]] = []
        for message in reversed(recent):
            compact: dict[str,Any] = {"role":str(message.get("role","user")),"content":self._content(message)}
            if message.get("tool_calls"):
                compact["tool_calls"]=message["tool_calls"]
            if message.get("tool_call_id"):
                compact["tool_call_id"]=message["tool_call_id"]
            cost = estimate_tokens(compact["content"] + json.dumps(compact.get("tool_calls",[]),ensure_ascii=False))
            if token_total + cost > self.budget_tokens:
                available = max(0, self.budget_tokens - token_total)
                if available:
                    compact["content"] = compact["content"][:available*4]
                    accepted.append(compact)
                break
            accepted.append(compact); token_total += cost
        result.extend(reversed(accepted))
        return result

    @classmethod
    def _content(cls, message: dict[str, Any]) -> str:
        if "content" in message and isinstance(message["content"], str):
            return message["content"]
        return str(message.get("content", ""))

    @classmethod
    def _summarize(cls, messages: list[dict[str, Any]]) -> str:
        parts = [f"{m.get('role','?')}: {cls._content(m)[:160]}" for m in messages]
        return " | ".join(parts)[-1200:]
