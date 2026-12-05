"""Deterministic permutation optimizer and independent feasibility checker."""
from __future__ import annotations
from datetime import datetime, time, timedelta
from itertools import permutations
from uuid import uuid4
from trip_agent.models import Leg, Plan, Stop, StopTiming, TripRequest


def _clock_on_day(value: str, day: datetime) -> datetime:
    """Place a parsed local clock time on the given date."""
    from trip_agent.models import parse_clock
    parsed = parse_clock(value)
    return day.replace(hour=parsed.hour, minute=parsed.minute, second=0, microsecond=0)


def _schedule(req: TripRequest, stops: tuple[Stop, ...], provider: object, departure: datetime) -> tuple[Plan, int] | None:
    now = departure
    origin = req.start
    legs: list[Leg] = []
    timings: list[StopTiming] = []
    total_wait = 0
    for stop in stops:
        try:
            raw = float(provider.travel_minutes(origin, stop.name))  # type: ignore[attr-defined]
        except Exception:
            return None
        travel = round(raw * req.traffic_buffer) + req.buffer_min
        arrival = now + timedelta(minutes=travel)
        service_start = arrival
        wait = 0
        if stop.open_at:
            opening = _clock_on_day(stop.open_at, arrival)
            if opening > arrival:
                wait = int((opening - arrival).total_seconds() // 60)
                service_start = opening
        leave = service_start + timedelta(minutes=stop.stay_min)
        if stop.close_at:
            closing = _clock_on_day(stop.close_at, service_start)
            if closing <= service_start:
                closing += timedelta(days=1)
            if leave > closing:
                return None
        legs.append(Leg(origin=origin, destination=stop.name, raw_min=round(raw), travel_min=travel))
        timings.append(StopTiming(name=stop.name, arrive=arrival, leave=leave, stay_min=stop.stay_min, leg_min=travel, wait_min=wait))
        total_wait += wait
        now, origin = leave, stop.name
    try:
        raw = float(provider.travel_minutes(origin, req.end))  # type: ignore[attr-defined]
    except Exception:
        return None
    travel = round(raw * req.traffic_buffer) + req.buffer_min
    legs.append(Leg(origin=origin, destination=req.end, raw_min=round(raw), travel_min=travel))
    arrival_end = now + timedelta(minutes=travel)
    total = int((arrival_end - departure).total_seconds() // 60)
    plan = Plan(plan_id=uuid4().hex[:12], order=[s.name for s in stops], timings=timings, legs=legs, departure=departure, arrival_end=arrival_end, deadline=req.deadline, total_min=total, slack_min=int((req.deadline-arrival_end).total_seconds()//60), feasible=arrival_end <= req.deadline)
    return plan, total_wait


def optimize_route(req: TripRequest, provider: object, exclude_stops: list[str] | None = None, stay_overrides: dict[str, int] | None = None, depart_time_override: datetime | None = None) -> Plan:
    """Find earliest end arrival by exhaustive stop ordering."""
    excluded = {name.casefold() for name in (exclude_stops or [])}
    overrides = stay_overrides or {}
    departure = depart_time_override or req.departure
    base_stops = [stop.model_copy(update={"stay_min": overrides.get(stop.name, stop.stay_min)}) for stop in req.stops if stop.name.casefold() not in excluded]
    best: tuple[tuple[datetime, int], Plan] | None = None
    for order in permutations(base_stops):
        scheduled = _schedule(req, order, provider, departure)
        if scheduled is None:
            continue
        plan, wait = scheduled
        if best is None or (plan.arrival_end, wait) < best[0]:
            best = ((plan.arrival_end, wait), plan)
    if best:
        result = best[1]
    else:
        result = Plan(plan_id=uuid4().hex[:12], order=[], timings=[], legs=[], departure=departure, arrival_end=departure, deadline=req.deadline, total_min=0, slack_min=0, feasible=False)
    result.proposal = bool(excluded or overrides or depart_time_override)
    result.dropped_optional = sorted(stop.name for stop in req.stops if stop.name.casefold() in excluded)
    # If infeasible, find the fastest feasible proposal that drops optional stops only.
    if not result.feasible:
        optional = [stop for stop in base_stops if stop.priority == "optional"]
        suggestion: tuple[datetime, Plan] | None = None
        for mask in range(1, 1 << len(optional)):
            dropped = {optional[i].name.casefold() for i in range(len(optional)) if mask & (1 << i)}
            keep = tuple(stop for stop in base_stops if stop.name.casefold() not in dropped)
            for order in permutations(keep):
                scheduled = _schedule(req, order, provider, departure)
                if scheduled and scheduled[0].feasible and (suggestion is None or scheduled[0].arrival_end < suggestion[0]):
                    candidate = scheduled[0]
                    candidate.proposal = True
                    candidate.dropped_optional = sorted(stop.name for stop in optional if stop.name.casefold() in dropped)
                    suggestion = (candidate.arrival_end, candidate)
        if suggestion:
            result.dropped_optional = suggestion[1].dropped_optional
    return result


def check_feasibility(plan: Plan, req: TripRequest) -> dict:
    """Recompute plan times and verify required stops, windows, and deadline."""
    violations: list[str] = []
    required = {s.name.casefold() for s in req.stops if s.priority == "must"}
    if not required.issubset({s.casefold() for s in plan.order}):
        violations.append("A must-visit stop is missing")
    now = plan.departure
    expected_legs = plan.legs
    if len(expected_legs) != len(plan.order) + 1:
        violations.append("Plan does not contain one travel leg per stop and destination")
    for index, timing in enumerate(plan.timings):
        if index >= len(expected_legs):
            break
        leg = expected_legs[index]
        now += timedelta(minutes=leg.travel_min)
        if timing.arrive != now or timing.leave != now + timedelta(minutes=timing.wait_min + timing.stay_min):
            violations.append(f"Timing mismatch at {timing.name}")
        stop = next((s for s in req.stops if s.name.casefold() == timing.name.casefold()), None)
        if stop and stop.close_at:
            closing = _clock_on_day(stop.close_at, timing.leave)
            if timing.leave > closing:
                violations.append(f"{timing.name} stay exceeds closing time")
        now = timing.leave
    if expected_legs:
        now += timedelta(minutes=expected_legs[-1].travel_min)
    if now != plan.arrival_end:
        violations.append("End arrival does not match the travel legs")
    if now > req.deadline:
        violations.append("Deadline exceeded")
    return {"ok": not violations, "feasible": not violations, "violations": violations, "timeline": plan.model_dump(mode="json"), "slack_min": int((req.deadline-now).total_seconds()//60), "bottleneck": max(plan.legs, key=lambda leg: leg.travel_min).destination if plan.legs else None}
