"""The only mutation path for the harness-owned trip request."""
from __future__ import annotations
from datetime import datetime
from zoneinfo import ZoneInfo
from trip_agent.harness.guardrails import validate_trip_request
from trip_agent.harness.state import AgentState
from trip_agent.models import Stop, TripRequest


def _parse_datetime(value: str | datetime, timezone: str) -> datetime:
    result = value if isinstance(value, datetime) else datetime.fromisoformat(value)
    if result.tzinfo is None:
        result = result.replace(tzinfo=ZoneInfo(timezone))
    return result


def update_trip(state: AgentState, changes: dict, timezone: str = "Asia/Kolkata") -> dict:
    """Create or revise trip constraints after pydantic and guardrail checks."""
    try:
        if state.request is None:
            request = TripRequest(start=changes["start"], end=changes["end"], departure=_parse_datetime(changes["departure"], timezone), deadline=_parse_datetime(changes["deadline"], timezone), stops=[Stop.model_validate(s) for s in changes.get("stops", [])], traffic_buffer=float(changes.get("traffic_buffer", state.semantic.get("traffic_buffer", 1.3))), buffer_min=int(changes.get("buffer_min", 0)))
        else:
            current = state.request.model_dump(mode="python")
            if "departure" in changes: current["departure"] = _parse_datetime(changes["departure"], timezone)
            if "deadline" in changes: current["deadline"] = _parse_datetime(changes["deadline"], timezone)
            for key in ("start", "end", "traffic_buffer", "buffer_min"):
                if key in changes: current[key] = changes[key]
            stops = list(state.request.stops)
            remove = {str(x).casefold() for x in changes.get("remove_stops", [])}
            stops = [s for s in stops if s.name.casefold() not in remove]
            for edit in changes.get("edit_stops", []):
                for i, stop in enumerate(stops):
                    if stop.name.casefold() == str(edit.get("name", "")).casefold():
                        stops[i] = stop.model_copy(update={k:v for k,v in edit.items() if k != "name"})
            stops.extend(Stop.model_validate(s) for s in changes.get("add_stops", []))
            current["stops"] = stops
            request = TripRequest.model_validate(current)
        validation = validate_trip_request(request)
        if not validation["ok"]:
            return {"ok":False,"summary":"Trip update rejected","error":validation["error"],"hint":"Correct the invalid trip fields and retry."}
        state.request = request
        state.version += 1
        state.latest_report = None
        state.verified_plan_id = None
        state.verified_version = -1
        return {"ok":True,"summary":f"Trip constraints updated; {len(request.stops)} stops", "data":{"request":request.model_dump(mode="json"),"version":state.version,"warnings":validation.get("warnings",[])}}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok":False,"summary":"Trip update rejected","error":str(exc),"hint":"Provide a complete valid request or valid stop/time changes."}
