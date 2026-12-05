"""Run one reproducible CLI-style scripted conversation for README examples."""
from __future__ import annotations
import json
from tempfile import TemporaryDirectory
from trip_agent.harness.agent import TripAgent
from trip_agent.harness.state import AgentState
from trip_agent.llm.scripted_client import ScriptedClient
from trip_agent.memory.store import MemoryStore
from trip_agent.providers.fixtures import FixtureProviders


def _optimized_id(messages: list[dict]) -> str:
    for message in reversed(messages):
        if message.get("role")=="tool":
            value=json.loads(message["content"])
            if value.get("summary","").startswith(("Feasible;","Infeasible;")):
                return value["data"]["plan_id"]
    raise RuntimeError("No optimize_route result was found")


def _report(messages: list[dict]) -> dict:
    for message in reversed(messages):
        if message.get("role")=="tool":
            value=json.loads(message["content"])
            if value.get("summary") in {"Feasibility verified","Plan has violations"}:
                return value["data"]
    raise RuntimeError("No check_feasibility result was found")


def main() -> None:
    turns=[
        {"tool_calls":[{"name":"update_trip","arguments":{"changes":{"start":"College","end":"Home","departure":"2026-06-02T10:00:00+05:30","deadline":"2026-06-02T13:00:00+05:30","stops":[{"name":"Museum","stay_min":30,"priority":"must"}]}}}]},
        {"tool_calls":[{"name":"geocode","arguments":{"query":"College"}}]},
        {"tool_calls":[{"name":"geocode","arguments":{"query":"Museum"}}]},
        {"tool_calls":[{"name":"geocode","arguments":{"query":"Home"}}]},
        {"tool_calls":[{"name":"optimize_route","arguments":{}}]},
        lambda messages, tools:{"tool_calls":[{"name":"check_feasibility","arguments":{"plan_id":_optimized_id(messages)}}]},
        lambda messages, tools:{"text":json.dumps({"plan_id":_report(messages)["timeline"]["plan_id"],"verdict":_report(messages)["feasible"],"commentary":"I checked the route and the required stop."})},
    ]
    with TemporaryDirectory(prefix="tripagent-demo-") as temporary:
        provider=FixtureProviders("evals/fixtures/eval.json")
        agent=TripAgent(ScriptedClient(turns),provider=provider,max_steps=10,memory=MemoryStore(f"{temporary}/memory"),log_dir=f"{temporary}/logs")
        state=AgentState()
        result=agent.run("Leave College at 10 AM, reach Home by 1 PM, and visit Museum for 30 minutes.",state)
        print("User: Leave College at 10 AM, reach Home by 1 PM, and visit Museum for 30 minutes.")
        print("TripAgent (scripted):")
        print(result.final_answer)
        if not state.finished:
            raise SystemExit("The scripted demo did not produce an accepted verified answer")


if __name__=="__main__":
    main()
