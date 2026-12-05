"""Cached and rate-limited public OpenStreetMap and OSRM services."""
from __future__ import annotations
import hashlib
import json
import time
from pathlib import Path
from typing import Any
import requests


class CachedHTTP:
    """HTTP JSON cache, one-request-per-second limiter, and retry policy."""
    def __init__(self, cache_dir: str = ".cache", expiry_s: int = 86400) -> None:
        self.cache_dir = Path(cache_dir)
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self.expiry_s = expiry_s
        self._last_request: dict[str, float] = {}

    def get_json(self, service: str, url: str, params: dict[str, Any]) -> Any:
        digest = hashlib.sha256(json.dumps([service, url, params], sort_keys=True).encode()).hexdigest()
        cache_file = self.cache_dir / f"{digest}.json"
        if cache_file.exists() and time.time() - cache_file.stat().st_mtime < self.expiry_s:
            return json.loads(cache_file.read_text(encoding="utf-8"))
        delay = 1.0 - (time.monotonic() - self._last_request.get(service, 0.0))
        if delay > 0:
            time.sleep(delay)
        last_error: Exception | None = None
        for attempt in range(3):
            try:
                response = requests.get(url, params=params, headers={"User-Agent": "TripAgent/0.1 (local trip planner)"}, timeout=10)
                response.raise_for_status()
                result = response.json()
                cache_file.write_text(json.dumps(result), encoding="utf-8")
                self._last_request[service] = time.monotonic()
                return result
            except (requests.RequestException, ValueError) as error:
                last_error = error
                if attempt < 2:
                    time.sleep(0.5 * (2 ** attempt))
        raise RuntimeError(f"{service} request failed after 3 attempts: {last_error}")


class LiveGeoProvider(CachedHTTP):
    """Nominatim geocoder with derived confidence scores."""
    def geocode(self, query: str) -> list[dict]:
        rows = self.get_json("nominatim", "https://nominatim.openstreetmap.org/search", {"q": query, "format": "jsonv2", "limit": 3})
        result = []
        for row in rows:
            name = row.get("name") or query
            match = 1.0 if name.casefold() in query.casefold() or query.casefold() in name.casefold() else 0.0
            result.append({"name": name, "address": row.get("display_name", ""), "lat": float(row["lat"]), "lon": float(row["lon"]), "confidence": min(1.0, .65 * float(row.get("importance", 0)) + .35 * match)})
        return result


class LiveRoutingProvider(CachedHTTP):
    """OSRM route service using driving coordinates."""
    def travel_coordinates(self, origin: tuple[float, float], destination: tuple[float, float]) -> float:
        coords = f"{origin[1]},{origin[0]};{destination[1]},{destination[0]}"
        url = f"https://router.project-osrm.org/route/v1/driving/{coords}"
        data = self.get_json("osrm", url, {"overview": "false"})
        routes = data.get("routes", [])
        if not routes:
            raise RuntimeError("OSRM returned no route for these coordinates")
        return float(routes[0]["duration"]) / 60.0


class LiveHoursProvider(CachedHTTP):
    """Overpass opening-hours lookup; unknown data is reported as unknown."""
    def opening_hours(self, place: str, weekday: str) -> dict | None:
        query = f'[out:json];node["name"="{place.replace(chr(34), "")}"]["opening_hours"];out tags 10;'
        data = self.get_json("overpass", "https://overpass-api.de/api/interpreter", {"data": query})
        for element in data.get("elements", []):
            hours = element.get("tags", {}).get("opening_hours")
            if hours:
                return {"raw": hours, "weekday": weekday, "known": True}
        return None


class LiveProviderBundle:
    """Compose geocoding, OSRM routing, and Overpass hours behind one tool API."""
    def __init__(self, cache_dir: str = ".cache", expiry_s: int = 86400) -> None:
        self.geo=LiveGeoProvider(cache_dir,expiry_s)
        self.routing=LiveRoutingProvider(cache_dir,expiry_s)
        self.hours=LiveHoursProvider(cache_dir,expiry_s)
        self._coordinates: dict[str,tuple[float,float]]={}

    def geocode(self, query: str) -> list[dict]:
        candidates=self.geo.geocode(query)
        if candidates:
            top=candidates[0]
            self._coordinates[query.casefold()]=(float(top["lat"]),float(top["lon"]))
            self._coordinates[str(top.get("name",query)).casefold()]=(float(top["lat"]),float(top["lon"]))
        return candidates

    def _coordinates_for(self, place: str) -> tuple[float,float]:
        key=place.casefold()
        if key not in self._coordinates:
            candidates=self.geocode(place)
            if not candidates:
                raise ValueError(f"No geocoding result for {place}")
        return self._coordinates[key]

    def travel_minutes(self, origin: str, destination: str) -> float:
        return self.routing.travel_coordinates(self._coordinates_for(origin),self._coordinates_for(destination))

    def opening_hours(self, place: str, weekday: str) -> dict | None:
        return self.hours.opening_hours(place,weekday)
