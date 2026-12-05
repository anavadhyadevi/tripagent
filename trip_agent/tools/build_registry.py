"""Build a registry bound to provider and harness state."""
from __future__ import annotations
from typing import Callable
from trip_agent.models import Plan, TripRequest
from trip_agent.tools.check_feasibility import check_feasibility
from trip_agent.tools.geocode import geocode
from trip_agent.tools.opening_hours import get_opening_hours
from trip_agent.tools.optimize_route import optimize_route
from trip_agent.tools.registry import Tool, ToolRegistry
from trip_agent.tools.travel_time import get_travel_time


def build_registry(provider: object, get_state: Callable[[], TripRequest], plans: dict[str, Plan], traffic_buffer: float = 1.3) -> ToolRegistry:
    """Create geocode, route, hours, optimize, and verify tools."""
    registry = ToolRegistry()
    registry.register(Tool("geocode", "Resolve a place; do not guess when ambiguous.", {"type":"object","properties":{"query":{"type":"string"}},"required":["query"]}, lambda a: geocode(a["query"], provider)))
    registry.register(Tool("get_travel_time", "Get buffered driving time for one leg.", {"type":"object","properties":{"origin":{"type":"string"},"destination":{"type":"string"},"mode":{"type":"string"}},"required":["origin","destination"]}, lambda a: get_travel_time(a["origin"], a["destination"], provider, get_state().traffic_buffer or traffic_buffer, a.get("mode","driving"))))
    registry.register(Tool("get_opening_hours", "Look up best-effort opening hours.", {"type":"object","properties":{"place":{"type":"string"},"weekday":{"type":"string"}},"required":["place","weekday"]}, lambda a: get_opening_hours(a["place"], a["weekday"], provider)))
    registry.register(Tool("optimize_route", "Optimize the current trip constraints; supports what-if overrides.", {"type":"object","properties":{"exclude_stops":{"type":"array","items":{"type":"string"}},"stay_overrides":{"type":"object"},"depart_time_override":{"type":"string"}}}, lambda a: _optimize_tool(a, get_state(), provider, plans)))
    registry.register(Tool("check_feasibility", "Independently verify a stored plan.", {"type":"object","properties":{"plan_id":{"type":"string"}},"required":["plan_id"]}, lambda a: check_feasibility(a["plan_id"], plans, get_state())))
    return registry


def _optimize_tool(args: dict, state: TripRequest, provider: object, plans: dict[str, Plan]) -> dict:
    """Parse optional departure override and store full plan by ID."""
    from datetime import datetime
    parsed = dict(args)
    if parsed.get("depart_time_override"):
        parsed["depart_time_override"] = datetime.fromisoformat(parsed["depart_time_override"])
    response = optimize_route(state, provider, parsed)
    if response.get("ok") and response.get("data"):
        plan = Plan.model_validate(response["data"])
        plans[plan.plan_id] = plan
    return response
