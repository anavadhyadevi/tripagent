"""Deterministic LLM client for tests and repeatable evals."""
from __future__ import annotations
from collections import deque
from typing import Any
from trip_agent.llm.base import LLMResponse


class ScriptedClient:
    """Replay scripted responses in order without model access."""
    def __init__(self, turns: list[Any]) -> None:
        self._turns = deque(turns)
        self.calls: list[dict[str, Any]] = []

    def chat(self, messages: list[dict[str, Any]], tools: list[dict[str, Any]]) -> LLMResponse:
        self.calls.append({"messages": messages, "tools": tools})
        if not self._turns:
            return LLMResponse(text="I need more information to continue.")
        turn = self._turns.popleft()
        if callable(turn):
            turn = turn(messages, tools)
        return LLMResponse(text=str(turn.get("text", "")), tool_calls=list(turn.get("tool_calls", [])), tokens_in=int(turn.get("tokens_in", 0)), tokens_out=int(turn.get("tokens_out", 0)), raw=turn)

    @property
    def remaining(self) -> int:
        return len(self._turns)
