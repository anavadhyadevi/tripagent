"""Ollama chat API client with explicit context size and model fallback."""
from __future__ import annotations
from typing import Any
import requests
from trip_agent.llm.base import LLMResponse


class OllamaClient:
    """Call local Ollama over HTTP; qwen3 falls back to llama3.1 if absent."""
    def __init__(self, model: str = "qwen3", base_url: str = "http://localhost:11434", num_ctx: int = 8192, timeout: int = 600) -> None:
        self.model = model
        self.fallback_model = "llama3.1" if model == "qwen3" else None
        self.base_url = base_url.rstrip("/")
        self.num_ctx = num_ctx
        self.timeout = timeout

    def chat(self, messages: list[dict[str, Any]], tools: list[dict[str, Any]]) -> LLMResponse:
        model = self.model
        converted=self._convert_messages(messages)
        response = self._request(model, converted, tools)
        if response.status_code == 404 and self.fallback_model:
            model = self.fallback_model
            response = self._request(model, converted, tools)
        try:
            response.raise_for_status()
        except requests.HTTPError as exc:
            raise RuntimeError(f"Ollama request failed for model {model}: {response.text[:300]}") from exc
        data = response.json()
        message = data.get("message", {})
        calls = []
        for call in message.get("tool_calls", []):
            function = call.get("function", {})
            calls.append({"name": function.get("name", ""), "arguments": function.get("arguments", {})})
        return LLMResponse(text=message.get("content", ""), tool_calls=calls, tokens_in=int(data.get("prompt_eval_count", 0)), tokens_out=int(data.get("eval_count", 0)), raw=data)

    def _request(self, model: str, messages: list[dict[str, Any]], tools: list[dict[str, Any]]) -> requests.Response:
        payload: dict[str, Any] = {"model": model, "messages": messages, "stream": False, "think": False, "options": {"num_ctx": self.num_ctx}}
        if tools:
            payload["tools"] = tools
        try:
            return requests.post(f"{self.base_url}/api/chat", json=payload, timeout=self.timeout)
        except requests.RequestException as exc:
            raise RuntimeError(f"Could not reach Ollama at {self.base_url}: {exc}") from exc

    @staticmethod
    def _convert_messages(messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """Convert normalized harness tool calls to Ollama's chat schema."""
        converted=[]
        for message in messages:
            row={"role":message.get("role","user"),"content":message.get("content","")}
            if message.get("tool_calls"):
                row["tool_calls"]=[{"type":"function","function":{"name":call.get("name",""),"arguments":call.get("arguments",{})}} for call in message["tool_calls"]]
            converted.append(row)
        return converted
