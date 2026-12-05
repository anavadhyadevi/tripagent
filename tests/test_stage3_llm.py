"""Offline tests for the three pluggable model clients."""
from __future__ import annotations
from collections import deque

from trip_agent.llm.anthropic_client import AnthropicClient
from trip_agent.llm.ollama_client import OllamaClient
from trip_agent.llm.scripted_client import ScriptedClient


def test_scripted_client_replays_calls_and_counts_tokens() -> None:
    client = ScriptedClient([{"tool_calls":[{"name":"geocode","arguments":{"query":"Park"}}],"tokens_in":20,"tokens_out":4},{"text":"Done"}])
    first = client.chat([], [])
    second = client.chat([], [])
    assert first.tool_calls[0]["name"] == "geocode" and first.tokens_in == 20
    assert second.text == "Done" and client.remaining == 0


def test_ollama_sets_context_and_falls_back(monkeypatch) -> None:
    class Response:
        def __init__(self, status: int, body: dict): self.status_code, self.body, self.text = status, body, "missing"
        def json(self): return self.body
        def raise_for_status(self):
            if self.status_code >= 400: raise RuntimeError("HTTP error")
    calls = []
    responses = deque([Response(404,{}), Response(200,{"message":{"content":"ok","tool_calls":[{"function":{"name":"x","arguments":{"a":1}}}]},"prompt_eval_count":5,"eval_count":3})])
    def fake_post(url, json, timeout): calls.append((url,json,timeout)); return responses.popleft()
    monkeypatch.setattr("trip_agent.llm.ollama_client.requests.post", fake_post)
    client = OllamaClient(num_ctx=4096)
    result = client.chat([{"role":"user","content":"hi"}], [])
    assert result.text == "ok" and result.tool_calls[0]["name"] == "x"
    assert calls[0][1]["model"] == "qwen3" and calls[1][1]["model"] == "llama3.1"
    assert calls[1][1]["options"]["num_ctx"] == 4096


def test_ollama_serializes_prior_tool_calls(monkeypatch) -> None:
    class Response:
        status_code=200
        text=""
        def json(self): return {"message":{"content":"done"}}
        def raise_for_status(self): pass
    captured={}
    def fake_post(url,json,timeout): captured.update(json); return Response()
    monkeypatch.setattr("trip_agent.llm.ollama_client.requests.post",fake_post)
    messages=[{"role":"assistant","content":"","tool_calls":[{"id":"id1","name":"geocode","arguments":{"query":"Park"}}]},{"role":"tool","tool_call_id":"id1","content":"resolved"}]
    OllamaClient().chat(messages,[])
    assert captured["messages"][0]["tool_calls"][0]["function"]=={"name":"geocode","arguments":{"query":"Park"}}


def test_anthropic_translates_tool_schemas_and_messages(monkeypatch) -> None:
    class Response:
        def raise_for_status(self): pass
        def json(self): return {"content":[{"type":"text","text":"ok"},{"type":"tool_use","id":"t1","name":"demo","input":{"x":2}}],"usage":{"input_tokens":8,"output_tokens":2}}
    captured = {}
    def fake_post(url, json, headers, timeout): captured.update(json); return Response()
    monkeypatch.setattr("trip_agent.llm.anthropic_client.requests.post", fake_post)
    client = AnthropicClient("secret", "claude-test")
    result = client.chat([{"role":"system","content":"system prompt"},{"role":"user","content":"hi"}], [{"type":"function","function":{"name":"demo","description":"desc","parameters":{"type":"object","properties":{"x":{"type":"integer"}}}}}])
    assert captured["system"] == "system prompt" and captured["tools"][0]["input_schema"]["type"] == "object"
    assert result.text == "ok" and result.tool_calls[0]["arguments"] == {"x":2}
    assert result.tokens_in == 8


def test_anthropic_requires_key_and_model() -> None:
    for key, model in (("", "x"), ("key", "")):
        try:
            AnthropicClient(key, model)
        except ValueError:
            pass
        else:
            raise AssertionError("Missing Anthropic configuration must fail")
