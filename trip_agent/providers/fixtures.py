"""Fixture provider implementation for tests and scripted evaluations."""
from __future__ import annotations
import json
from pathlib import Path


class FixtureProviders:
    """Read deterministic geocoding, travel and hours fixtures from JSON."""
    def __init__(self, path: str | Path = "evals/fixtures/default.json") -> None:
        source = Path(path)
        self.data: dict = json.loads(source.read_text(encoding="utf-8")) if source.exists() else {}

    def geocode(self, query: str) -> list[dict]:
        return list(self.data.get("places", {}).get(query.casefold(), []))[:3]

    def travel_minutes(self, origin: str, destination: str) -> float:
        matrix = self.data.get("travel", {})
        try:
            return float(matrix[origin.casefold()][destination.casefold()])
        except KeyError:
            if "default" in matrix:
                return float(matrix["default"])
            raise KeyError(f"No travel fixture for {origin} -> {destination}")

    def opening_hours(self, place: str, weekday: str) -> dict | None:
        return self.data.get("hours", {}).get(place.casefold())
