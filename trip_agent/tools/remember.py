"""Semantic memory write tool; caller enforces overwrite approval."""
from __future__ import annotations
from typing import Any
from trip_agent.memory.store import MemoryStore


def remember(key: str, value: Any, memory: MemoryStore) -> dict:
    """Store one user fact and report whether it replaced an existing fact."""
    if len(key) > 120 or not key.strip():
        return {"ok":False,"summary":"Invalid memory key","error":"Key must be 1 to 120 characters","hint":"Choose a short descriptive key."}
    if isinstance(value, str) and len(value) > 500:
        return {"ok":False,"summary":"Memory value too long","error":"Values are limited to 500 characters","hint":"Store a shorter fact."}
    try:
        replaced = memory.remember(key, value)
        return {"ok":True,"summary":f"Remembered {key}","data":{"key":key,"overwrote":replaced}}
    except (OSError, ValueError, TypeError) as exc:
        return {"ok":False,"summary":"Could not write semantic memory","error":str(exc),"hint":"Try again or choose a different fact."}
