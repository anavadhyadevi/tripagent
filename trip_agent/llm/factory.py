"""Select a configured LLM implementation without SDK dependencies."""
from __future__ import annotations
from trip_agent.config import Config
from trip_agent.llm.anthropic_client import AnthropicClient
from trip_agent.llm.ollama_client import OllamaClient
from trip_agent.llm.scripted_client import ScriptedClient


def create_client(config: Config):
    """Create the model client selected by LLM_BACKEND."""
    backend=config.backend.casefold()
    if backend == "ollama":
        return OllamaClient(model=config.model,base_url=config.ollama_url,num_ctx=config.num_ctx)
    if backend == "anthropic":
        return AnthropicClient(api_key=config.anthropic_api_key,model=config.model)
    if backend == "scripted":
        return ScriptedClient([])
    raise ValueError("LLM_BACKEND must be ollama, anthropic, or scripted")
