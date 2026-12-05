"""Reviewer isolation, read-only schema, and deterministic rejection tests."""
from datetime import date, timedelta
import json
from trip_agent.harness.reviewer import ReviewerAgent
from trip_agent.harness.state import AgentState
from trip_agent.llm.scripted_client import ScriptedClient
from trip_agent.models import Leg, Plan, Stop, TripRequest, trip_datetime


def _request() -> TripRequest:
    depart=trip_datetime(date(2026,7,1),"10 AM")
    return TripRequest(start="A",end="B",departure=depart,deadline=depart+timedelta(hours=2),stops=[Stop(name="Park",stay_min=20)])


def _plan(request: TripRequest, include_stop: bool) -> Plan:
    if include_stop:
        raise AssertionError("This helper is only for the intentionally incomplete plan")
    depart=request.departure
    return Plan(plan_id="review-plan",order=[],timings=[],legs=[Leg(origin="A",destination="B",raw_min=10,travel_min=10)],departure=depart,arrival_end=depart+timedelta(minutes=10),deadline=request.deadline,total_min=10,slack_min=110,feasible=True)


def test_reviewer_receives_only_user_request_plan_and_report() -> None:
    request=_request(); plan=_plan(request,False)
    state=AgentState(request=request,user_messages=["Visit Park"],answers=["The city park"])
    client=ScriptedClient([{"text":json.dumps({"approved":True,"issues":[]})}])
    result=ReviewerAgent(client).review(state,plan)
    assert result["approved"] is False  # deterministic required-stop check overrides model approval
    prompt=client.calls[0]["messages"][1]["content"]
    payload=json.loads(prompt)
    assert payload["user_messages"]==["Visit Park"] and "final_plan" in payload
    assert "reasoning" not in payload and "main agent" not in prompt


def test_reviewer_has_only_read_only_tools() -> None:
    request=_request(); plan=_plan(request,False)
    state=AgentState(request=request,user_messages=["Visit Park"])
    client=ScriptedClient([{"tool_calls":[{"name":"check_feasibility","arguments":{"plan_id":"review-plan"}}]},{"text":json.dumps({"approved":False,"issues":["Missing stop"]})}])
    result=ReviewerAgent(client).review(state,plan)
    available={tool["function"]["name"] for tool in client.calls[0]["tools"]}
    assert available=={"check_feasibility"}
    assert result["approved"] is False
