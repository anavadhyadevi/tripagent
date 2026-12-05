"""Public optimize_route tool wrapper."""
from trip_agent.models import TripRequest
from trip_agent.tools.optimizer import optimize_route as _optimize


def optimize_route(state: TripRequest, provider: object, args: dict | None = None) -> dict:
    """Plan from harness-owned constraints and optional what-if arguments."""
    args = args or {}
    try:
        plan = _optimize(state, provider, exclude_stops=args.get("exclude_stops"), stay_overrides=args.get("stay_overrides"), depart_time_override=args.get("depart_time_override"))
        summary = f"{'Feasible' if plan.feasible else 'Infeasible'}; end arrival {plan.arrival_end.isoformat()}, slack {plan.slack_min} min"
        data = plan.model_dump(mode="json")
        if plan.dropped_optional:
            data["suggested_optional_drops"] = plan.dropped_optional
        return {"ok": True, "summary": summary, "data": data}
    except Exception as exc:
        return {"ok": False, "summary": "Could not optimize route", "error": str(exc), "hint": "Check trip state, stops, and provider data."}
