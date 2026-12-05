"""Geocoding tool with ambiguity detection and compact result data."""
from __future__ import annotations
from math import asin, cos, radians, sin, sqrt


def _distance_m(a: dict, b: dict) -> float:
    lat1, lon1, lat2, lon2 = map(radians, [float(a["lat"]), float(a["lon"]), float(b["lat"]), float(b["lon"])])
    delta_lat, delta_lon = lat2-lat1, lon2-lon1
    value = sin(delta_lat/2)**2 + cos(lat1)*cos(lat2)*sin(delta_lon/2)**2
    return 6_371_000 * 2 * asin(sqrt(value))


def geocode(query: str, provider: object, ambiguity_margin: float = .1, city: str | None = None) -> dict:
    """Resolve query; ask the user when similarly scored places are distant."""
    try:
        search_query = f"{query}, {city}" if city and city != "SET_ME" else query
        candidates = provider.geocode(search_query)  # type: ignore[attr-defined]
        candidates = sorted(candidates, key=lambda x: float(x.get("confidence", 0)), reverse=True)[:3]
    except Exception as exc:
        return {"ok": False, "summary": "Could not resolve place", "error": str(exc), "hint": "Retry once, or ask the user for a more specific place name."}
    if not candidates:
        return {"ok": False, "summary": f"No matches for {query}", "error": "no_candidates", "hint": "Ask the user to clarify the place."}
    ambiguous = False
    if len(candidates) > 1:
        first, second = candidates[:2]
        ambiguous = abs(float(first.get("confidence", 0))-float(second.get("confidence", 0))) <= ambiguity_margin and _distance_m(first, second) > 500
    summary = "; ".join(f"{c.get('name', query)} ({c.get('confidence', 0):.2f})" for c in candidates)
    return {"ok": True, "summary": summary, "data": {"query": query, "candidates": candidates, "ambiguous": ambiguous}}
