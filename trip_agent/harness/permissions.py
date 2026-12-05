"""Human approval gate for risky plan and memory changes."""
from __future__ import annotations
from typing import Any, Protocol


class ApprovalHandler(Protocol):
    """Return True/False, or None when the UI must request a decision."""
    def decide(self, tool_name: str, args: dict[str, Any]) -> bool | None: ...


class AutoApprove:
    """Automatically approve risky actions for explicit test scenarios."""
    def decide(self, tool_name: str, args: dict[str, Any]) -> bool: return True


class AutoDeny:
    """Automatically deny risky actions for permission tests."""
    def decide(self, tool_name: str, args: dict[str, Any]) -> bool: return False


class CLIApprovalHandler:
    """Nonblocking CLI marker; cli.py collects the user response."""
    def decide(self, tool_name: str, args: dict[str, Any]) -> None: return None


class StreamlitApprovalHandler:
    """Nonblocking Streamlit marker; app.py renders approval controls."""
    def decide(self, tool_name: str, args: dict[str, Any]) -> None: return None


def risk_for(tool_name: str, args: dict[str, Any], state: Any) -> str:
    """Compute risk from action arguments and current harness state."""
    if tool_name == "save_plan" and args.get("name") in getattr(state, "saved_plans", {}): return "risky"
    if tool_name == "remember" and args.get("key") in getattr(state, "semantic", {}): return "risky"
    if tool_name == "update_trip":
        changes = args.get("changes", {})
        remove = {str(x).casefold() for x in changes.get("remove_stops", [])}
        demote = {str(x.get("name", "")).casefold() for x in changes.get("edit_stops", []) if x.get("priority") == "optional"}
        must = {s.name.casefold() for s in getattr(getattr(state, "request", None), "stops", []) if s.priority == "must"}
        if remove & must or demote & must: return "risky"
    return "safe"


class ApprovalGate:
    """Decide whether a tool can run and return pending state if needed."""
    def __init__(self, handler: ApprovalHandler, logger: Any = None) -> None:
        self.handler, self.logger = handler, logger

    def check(self, tool_name: str, args: dict[str, Any], state: Any, base_risk: str = "safe") -> tuple[bool | None, dict[str, Any] | None]:
        risk = risk_for(tool_name, args, state)
        if base_risk == "risky": risk = "risky"
        if risk == "safe": return True, {"risk":"safe","decision":"auto_run"}
        decision = self.handler.decide(tool_name, args)
        event = {"risk":"risky","decision":"pending" if decision is None else ("approved" if decision else "denied"),"tool":tool_name}
        if self.logger:
            self.logger.log(0, "permission", tool_name=tool_name, tool_args=args, result=event, permission=event)
        return decision, event
