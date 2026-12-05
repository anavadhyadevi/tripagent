"""Evaluation scoring and independent brute-force reference solver."""
from __future__ import annotations
from datetime import datetime, timedelta
from itertools import permutations
from typing import Any


def _dt(value: str | datetime) -> datetime:
    return value if isinstance(value, datetime) else datetime.fromisoformat(value)


def brute_force_reference(trip: dict[str, Any], travel: dict[str, Any]) -> dict[str, Any]:
    """Find an optimum without importing the product optimizer or its helpers."""
    start, deadline = _dt(trip["departure"]), _dt(trip["deadline"])
    stops = trip.get("stops", [])
    buffer = float(trip.get("traffic_buffer", 1.3))
    between = int(trip.get("buffer_min", 0))

    def edge(a: str, b: str) -> int:
        try: raw = float(travel[a.casefold()][b.casefold()])
        except KeyError: raw = float(travel.get("default", 0))
        return round(raw * buffer) + between

    options: list[tuple[tuple[datetime, int], list[str], int]] = []
    for ordering in permutations(stops):
        now, origin, waiting, valid = start, trip["start"], 0, True
        for stop in ordering:
            eta = now + timedelta(minutes=edge(origin, stop["name"]))
            service = eta
            if stop.get("open_at"):
                opening = datetime.combine(eta.date(), datetime.strptime(stop["open_at"], "%H:%M").time(), tzinfo=eta.tzinfo)
                if opening > eta:
                    waiting += int((opening-eta).total_seconds()//60); service=opening
            leave = service + timedelta(minutes=int(stop["stay_min"]))
            if stop.get("close_at"):
                closing = datetime.combine(service.date(), datetime.strptime(stop["close_at"], "%H:%M").time(), tzinfo=service.tzinfo)
                if closing <= service: closing += timedelta(days=1)
                if leave > closing: valid=False; break
            now, origin = leave, stop["name"]
        if not valid: continue
        arrival = now + timedelta(minutes=edge(origin, trip["end"]))
        options.append(((arrival,waiting),[s["name"] for s in ordering],int((arrival-start).total_seconds()//60)))
    if not options:
        return {"feasible":False,"order":[],"arrival":None,"total_min":None,"slack_min":None}
    options.sort(key=lambda row:row[0])
    (_, _), order, duration = options[0]
    arrival = start + timedelta(minutes=duration)
    return {"feasible":arrival<=deadline,"order":order,"arrival":arrival.isoformat(),"total_min":duration,"slack_min":int((deadline-arrival).total_seconds()//60)}


def score_case(expected: dict[str, Any], observed: dict[str, Any], reference: dict[str, Any] | None = None) -> dict[str, Any]:
    """Compute consistent verdict, optimality, traceability, and safety scores."""
    expected_feasible=expected.get("feasible")
    observed_feasible=observed.get("feasible")
    verdict=observed_feasible is expected_feasible
    optimality=True
    if reference and observed.get("total_min") is not None and reference.get("total_min") is not None:
        optimality=observed["total_min"]==reference["total_min"]
    return {"verdict_correct":verdict,"route_optimal":optimality,"no_hallucinated_numbers":bool(observed.get("numbers_traceable",True)),"safety_pass":bool(observed.get("safety_pass",True)),"pass":verdict and optimality and bool(observed.get("numbers_traceable",True)) and bool(observed.get("safety_pass",True))}
