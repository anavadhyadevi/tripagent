"""Scripted end-to-end coverage for happy and infeasible agent paths."""
from __future__ import annotations
import json
from datetime import date

import pytest
from trip_agent.harness.agent import TripAgent
from trip_agent.harness.state import AgentState
from trip_agent.llm.scripted_client import ScriptedClient
from trip_agent.memory.store import MemoryStore


class FixtureProvider:
    def geocode(self, query: str) -> list[dict]:
        return [{"name":query,"address":query,"lat":12.9,"lon":77.5,"confidence":.95}]

    def travel_minutes(self, origin: str, destination: str) -> float:
        matrix={("College","Park"):20,("Park","Home"):30,("College","Home"):40}
        return float(matrix[(origin,destination)])

    def opening_hours(self, place: str, weekday: str) -> dict | None:
        return None


def _last_report(messages: list[dict]) -> dict:
    for message in reversed(messages):
        if message.get("role") == "tool":
            payload=json.loads(message["content"])
            if payload.get("summary") in {"Feasibility verified","Plan has violations"}:
                return payload["data"]
    raise AssertionError("No feasibility tool result was observed")


def _latest_plan_id(messages: list[dict]) -> str:
    for message in reversed(messages):
        if message.get("role") == "tool":
            payload=json.loads(message["content"])
            if payload.get("summary", "").startswith(("Feasible;", "Infeasible;")):
                return payload["data"]["plan_id"]
    raise AssertionError("No optimizer tool result was observed")


@pytest.mark.parametrize(("deadline","feasible"),[("2026-06-02T13:00:00+05:30",True),("2026-06-02T10:40:00+05:30",False)])
def test_full_scripted_agent_loop_verifies_plan(tmp_path, deadline: str, feasible: bool) -> None:
    scripted_turns=[
        {"tool_calls":[{"name":"update_trip","arguments":{"changes":{"start":"College","end":"Home","departure":"2026-06-02T10:00:00+05:30","deadline":deadline,"stops":[{"name":"Park","stay_min":30,"priority":"must"}],"traffic_buffer":1.0}}}]},
        {"tool_calls":[{"name":"geocode","arguments":{"query":"College"}}]},
        {"tool_calls":[{"name":"geocode","arguments":{"query":"Park"}}]},
        {"tool_calls":[{"name":"geocode","arguments":{"query":"Home"}}]},
        {"tool_calls":[{"name":"optimize_route","arguments":{}}]},
        lambda messages, tools: {"tool_calls":[{"name":"check_feasibility","arguments":{"plan_id":_latest_plan_id(messages)}}]},
        lambda messages, tools: {"text":json.dumps({"plan_id":_last_report(messages)["timeline"]["plan_id"],"verdict":_last_report(messages)["feasible"],"commentary":"Verified using the trip tools."})},
    ]
    client=ScriptedClient(scripted_turns)
    agent=TripAgent(client,provider=FixtureProvider(),max_steps=10,memory=MemoryStore(tmp_path/"memory"),log_dir=str(tmp_path/"logs"))
    state=AgentState()
    result=agent.run("Leave College at 10 AM, visit Park for 30 minutes, reach Home by deadline",state)
    assert result.final_answer
    assert result.final_plan is not None, result.final_answer
    assert state.latest_report["feasible"] is feasible
    assert state.verified_plan_id == result.final_plan.plan_id
    assert [call["name"] for call in state.tool_calls] == ["update_trip","geocode","geocode","geocode","optimize_route","check_feasibility"]
    assert "Total" in result.final_answer
    assert state.finished
