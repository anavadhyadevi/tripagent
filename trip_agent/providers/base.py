"""Provider interfaces used by deterministic tools."""
from __future__ import annotations
from typing import Protocol


class GeoProvider(Protocol):
    """Resolve a place name to a small list of candidates."""
    def geocode(self, query: str) -> list[dict]: ...


class RoutingProvider(Protocol):
    """Return an unbuffered driving duration in minutes."""
    def travel_minutes(self, origin: str, destination: str) -> float: ...


class HoursProvider(Protocol):
    """Return opening window fields or None when data is unknown."""
    def opening_hours(self, place: str, weekday: str) -> dict | None: ...
