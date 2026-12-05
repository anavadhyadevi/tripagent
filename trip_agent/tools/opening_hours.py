"""Best-effort opening-hours tool that preserves unknown results."""
from __future__ import annotations


def get_opening_hours(place: str, weekday: str, provider: object) -> dict:
    """Look up hours; do not infer a window when public data is missing."""
    try:
        window = provider.opening_hours(place, weekday)  # type: ignore[attr-defined]
    except Exception as exc:
        return {"ok": False, "summary": f"Hours lookup failed for {place}", "error": str(exc), "hint": "Treat hours as unknown or ask the user."}
    if window is None:
        return {"ok": True, "summary": f"Opening hours for {place} are unknown", "data": {"place": place, "weekday": weekday, "window": "unknown"}}
    return {"ok": True, "summary": f"Opening hours found for {place}", "data": {"place": place, "weekday": weekday, "window": window}}
