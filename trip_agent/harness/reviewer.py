"""Independent read-only Reviewer agent for final plan checks."""
from __future__ import annotations
import json
from typing import Any
from trip_agent.harness.prompts import REVIEWER_SYSTEM_PROMPT
from trip_agent.harness.state import AgentState
from trip_agent.llm.base import LLMClient
from trip_agent.models import Plan, TripRequest
from trip_agent.tools.optimizer import check_feasibility


class ReviewerAgent:
    """Review only user turns, current constraints, and the proposed plan."""
    def __init__(self, client: LLMClient, provider: object | None = None) -> None:
        self.client, self.provider = client, provider

    def review(self, state: AgentState, plan: Plan) -> dict[str, Any]:
        """Return approved/issues; never receive the main agent's reasoning."""
        if state.request is None:
            return {"approved":False,"issues":["No current TripRequest was recorded."]}
        deterministic = check_feasibility(plan, state.request)
        content = {
            "user_messages":state.user_messages,
            "user_answers":state.answers,
            "trip_request":state.request.model_dump(mode="json"),
            "final_plan":plan.model_dump(mode="json"),
            "independent_check":deterministic,
        }
        tools = [
            {"type":"function","function":{"name":"check_feasibility","description":"Independently check the supplied plan against the request.","parameters":{"type":"object","properties":{"plan_id":{"type":"string"}},"required":["plan_id"]}}},
        ]
        if self.provider is not None:
            tools.append({"type":"function","function":{"name":"get_opening_hours","description":"Read-only opening-hours lookup.","parameters":{"type":"object","properties":{"place":{"type":"string"},"weekday":{"type":"string"}},"required":["place","weekday"]}}})
        messages = [{"role":"system","content":REVIEWER_SYSTEM_PROMPT},{"role":"user","content":json.dumps(content,ensure_ascii=False,default=str)}]
        for _ in range(3):
            response = self.client.chat(messages, tools)
            if response.tool_calls:
                call=response.tool_calls[0]
                if call.get("name") == "check_feasibility":
                    result=deterministic
                elif call.get("name") == "get_opening_hours" and self.provider is not None:
                    try: result={"window":self.provider.opening_hours(call["arguments"]["place"],call["arguments"]["weekday"])}
                    except Exception as exc: result={"error":str(exc)}
                else:
                    return {"approved":False,"issues":["Reviewer attempted an unavailable write action."]}
                messages.append({"role":"assistant","content":response.text,"tool_calls":response.tool_calls})
                messages.append({"role":"tool","tool_call_id":str(call.get("id","review")),"content":json.dumps(result,default=str)})
                continue
            try:
                result=json.loads(response.text)
                approved=bool(result.get("approved")) and not deterministic.get("violations")
                issues=list(result.get("issues",[]))
                if deterministic.get("violations"):
                    issues.extend(deterministic["violations"])
                return {"approved":approved,"issues":issues}
            except (json.JSONDecodeError,AttributeError,TypeError):
                return {"approved":False,"issues":["Reviewer response was not valid JSON."]}
        return {"approved":False,"issues":["Reviewer reached its step limit."]}
