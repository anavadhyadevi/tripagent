"""Public feasibility verification tool wrapper."""
from trip_agent.models import Plan, TripRequest
from trip_agent.tools.optimizer import check_feasibility as _check


def check_feasibility(plan_id: str, plans: dict[str, Plan], state: TripRequest) -> dict:
    """Independently verify a stored plan against current trip constraints."""
    plan = plans.get(plan_id)
    if plan is None:
        return {"ok": False, "summary": "Plan not found", "error": f"Unknown plan id: {plan_id}", "hint": "Optimize the route first."}
    try:
        report = _check(plan, state)
        return {"ok": True, "summary": "Feasibility verified" if report["feasible"] else "Plan has violations", "data": report}
    except Exception as exc:
        return {"ok": False, "summary": "Could not verify plan", "error": str(exc), "hint": "Regenerate the plan and verify again."}
