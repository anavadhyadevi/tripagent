"""Question tool request shape; the harness pauses and waits for a reply."""
from __future__ import annotations


def ask_user(question: str, options: list[str] | None = None) -> dict:
    """Describe a human clarification request without reading stdin."""
    return {"ok":True,"summary":"Waiting for user clarification","data":{"question":question,"options":options or []}}
