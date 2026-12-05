"""Build a registry bound to provider and harness state."""
from __future__ import annotations
from typing import Callable
from trip_agent.models import Plan, TripRequest
from trip_agent.memory.store import MemoryStore
from trip_agent.tools.ask_user import ask_user
from trip_agent.tools.check_feasibility import check_feasibility
from trip_agent.tools.geocode import geocode
from trip_agent.tools.opening_hours import get_opening_hours
from trip_agent.tools.optimize_route import optimize_route
from trip_agent.tools.registry import Tool, ToolRegistry
from trip_agent.tools.travel_time import get_travel_time
from trip_agent.tools.plans import PlanStore
from trip_agent.tools.remember import remember
from trip_agent.tools.update_trip import update_trip


def build_registry(provider: object, get_state: Callable[[], TripRequest], plans: dict[str, Plan], traffic_buffer: float = 1.3, *, state: object | None = None, memory: MemoryStore | None = None, plan_store: PlanStore | None = None, timezone: str = "Asia/Kolkata") -> ToolRegistry:
    """Create geocode, route, hours, optimize, and verify tools."""
    registry = ToolRegistry()
    def geocode_with_memory(args: dict) -> dict:
        facts=getattr(state,"semantic",{}) if state is not None else {}
        city=facts.get("home_city")
        return geocode(args["query"],provider,city=city)
    registry.register(Tool("geocode", "Resolve a place; do not guess when ambiguous.", {"type":"object","properties":{"query":{"type":"string"}},"required":["query"]}, geocode_with_memory))
    registry.register(Tool("get_travel_time", "Get buffered driving time for one leg.", {"type":"object","properties":{"origin":{"type":"string"},"destination":{"type":"string"},"mode":{"type":"string"}},"required":["origin","destination"]}, lambda a: get_travel_time(a["origin"], a["destination"], provider, get_state().traffic_buffer or traffic_buffer, a.get("mode","driving"))))
    registry.register(Tool("get_opening_hours", "Look up best-effort opening hours.", {"type":"object","properties":{"place":{"type":"string"},"weekday":{"type":"string"}},"required":["place","weekday"]}, lambda a: get_opening_hours(a["place"], a["weekday"], provider)))
    registry.register(Tool("optimize_route", "Optimize the current trip constraints; supports what-if overrides.", {"type":"object","properties":{"exclude_stops":{"type":"array","items":{"type":"string"}},"stay_overrides":{"type":"object"},"depart_time_override":{"type":"string"}}}, lambda a: _optimize_tool(a, get_state(), provider, plans)))
    registry.register(Tool("check_feasibility", "Independently verify a stored plan.", {"type":"object","properties":{"plan_id":{"type":"string"}},"required":["plan_id"]}, lambda a: check_feasibility(a["plan_id"], plans, get_state())))
    registry.register(Tool("ask_user", "Ask the human a clarification question and pause.", {"type":"object","properties":{"question":{"type":"string"},"options":{"type":"array","items":{"type":"string"}}},"required":["question"]}, lambda a: ask_user(a["question"], a.get("options"))))
    if state is not None:
        registry.register(Tool("update_trip", "Create or revise current trip constraints.", {"type":"object","properties":{"changes":{"type":"object"}},"required":["changes"]}, lambda a: update_trip(state, a["changes"], timezone)))
        pstore = plan_store or PlanStore()
        if hasattr(state, "saved_plans"):
            state.saved_plans.update(pstore.plans)
        def save_named(args: dict) -> dict:
            result = pstore.save(args["plan_id"], args["name"], plans)
            if result.get("ok") and hasattr(state, "saved_plans"):
                state.saved_plans[args["name"]] = plans[args["plan_id"]]
            return result
        registry.register(Tool("save_plan", "Save a verified plan under a name.", {"type":"object","properties":{"plan_id":{"type":"string"},"name":{"type":"string"}},"required":["plan_id","name"]}, save_named, risk="safe"))
        registry.register(Tool("load_plan", "Load a previously saved plan by name.", {"type":"object","properties":{"name":{"type":"string"}},"required":["name"]}, lambda a: pstore.load(a["name"], plans)))
        store = memory or MemoryStore()
        registry.register(Tool("remember", "Remember a user preference or place fact.", {"type":"object","properties":{"key":{"type":"string"},"value":{}},"required":["key","value"]}, lambda a: remember(a["key"], a["value"], store)))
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
