"""Configuration loaded from environment and optional .env file."""
from __future__ import annotations
import os
from dataclasses import dataclass
from dotenv import load_dotenv

@dataclass
class Config:
    backend: str = "ollama"
    model: str = "qwen3"
    timezone: str = "Asia/Kolkata"
    max_steps: int = 12
    num_ctx: int = 8192
    traffic_buffer: float = 1.3
    enable_reviewer: bool = False
    ollama_url: str = "http://localhost:11434"
    anthropic_api_key: str = ""

    @classmethod
    def from_env(cls) -> "Config":
        load_dotenv()
        return cls(backend=os.getenv("LLM_BACKEND", "ollama"), model=os.getenv("LLM_MODEL", "qwen3"), timezone=os.getenv("TIMEZONE", "Asia/Kolkata"), max_steps=int(os.getenv("MAX_STEPS", "12")), num_ctx=int(os.getenv("NUM_CTX", "8192")), traffic_buffer=float(os.getenv("TRAFFIC_BUFFER", "1.3")), enable_reviewer=os.getenv("ENABLE_REVIEWER", "false").lower() == "true", ollama_url=os.getenv("OLLAMA_URL", "http://localhost:11434"), anthropic_api_key=os.getenv("ANTHROPIC_API_KEY", ""))
