"""Single-leg driving-time tool with traffic buffer reporting."""
from __future__ import annotations


def get_travel_time(origin: str, destination: str, provider: object, buffer: float = 1.3, mode: str = "driving") -> dict:
    """Return raw and buffered minutes for one driving leg."""
    if mode != "driving":
        return {"ok": False, "summary": "Unsupported travel mode", "error": "Only driving is supported", "hint": "Use driving mode."}
    try:
        raw = float(provider.travel_minutes(origin, destination))  # type: ignore[attr-defined]
        if raw < 0:
            raise ValueError("Travel duration cannot be negative")
        buffered = round(raw * buffer)
    except Exception as exc:
        return {"ok": False, "summary": "Travel time unavailable", "error": str(exc), "hint": "Check resolved places and retry."}
    return {"ok": True, "summary": f"{origin} to {destination}: {buffered} min buffered", "data": {"origin": origin, "destination": destination, "raw_min": round(raw), "buffered_min": buffered, "traffic_buffer": buffer}}
