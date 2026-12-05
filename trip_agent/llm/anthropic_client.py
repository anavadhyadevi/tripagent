"""Anthropic Messages API client using requests, without SDK dependencies."""
from __future__ import annotations
from typing import Any
import requests
from trip_agent.llm.base import LLMResponse


class AnthropicClient:
    """Translate normalized harness messages to the Anthropic tool format."""
    def __init__(self, api_key: str, model: str, timeout: int = 90) -> None:
        if not api_key:
            raise ValueError("ANTHROPIC_API_KEY is required for the Anthropic backend")
        if not model:
            raise ValueError("LLM_MODEL is required for the Anthropic backend")
        self.api_key, self.model, self.timeout = api_key, model, timeout

    def chat(self, messages: list[dict[str, Any]], tools: list[dict[str, Any]]) -> LLMResponse:
        system, converted = self._convert_messages(messages)
        payload: dict[str, Any] = {"model": self.model, "max_tokens": 2048, "messages": converted}
        if system:
            payload["system"] = system
        if tools:
            payload["tools"] = [{"name": item["function"]["name"], "description": item["function"].get("description", ""), "input_schema": item["function"].get("parameters", {"type":"object","properties":{}})} for item in tools]
        try:
            response = requests.post("https://api.anthropic.com/v1/messages", json=payload, headers={"x-api-key":self.api_key,"anthropic-version":"2023-06-01","content-type":"application/json"}, timeout=self.timeout)
            response.raise_for_status()
        except requests.RequestException as exc:
            raise RuntimeError(f"Anthropic request failed: {exc}") from exc
        data = response.json()
        text_parts, calls = [], []
        for item in data.get("content", []):
            if item.get("type") == "text":
                text_parts.append(item.get("text", ""))
            elif item.get("type") == "tool_use":
                calls.append({"name": item.get("name", ""), "arguments": item.get("input", {}), "id": item.get("id", "")})
        usage = data.get("usage", {})
        return LLMResponse(text="\n".join(text_parts), tool_calls=calls, tokens_in=int(usage.get("input_tokens", 0)), tokens_out=int(usage.get("output_tokens", 0)), raw=data)

    @staticmethod
    def _convert_messages(messages: list[dict[str, Any]]) -> tuple[str, list[dict[str, Any]]]:
        system_parts: list[str] = []
        result: list[dict[str, Any]] = []
        for message in messages:
            role, content = message.get("role", "user"), message.get("content", "")
            if role == "system":
                system_parts.append(str(content)); continue
            if role == "tool":
                result.append({"role":"user","content":[{"type":"tool_result","tool_use_id":message.get("tool_call_id", ""),"content":str(content)}]}); continue
            if role == "assistant" and message.get("tool_calls"):
                blocks = []
                if content: blocks.append({"type":"text","text":str(content)})
                for call in message["tool_calls"]:
                    blocks.append({"type":"tool_use","id":call.get("id", ""),"name":call.get("name", ""),"input":call.get("arguments", {})})
                result.append({"role":"assistant","content":blocks}); continue
            result.append({"role":"assistant" if role == "assistant" else "user","content":str(content)})
        return "\n\n".join(system_parts), result
