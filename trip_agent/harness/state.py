"""Serializable per-run working state for resumable agent turns."""
from __future__ import annotations
from dataclasses import dataclass, field
from typing import Any
from uuid import uuid4
from trip_agent.models import Plan, TripRequest


@dataclass
class AgentState:
    """Mutable harness-owned state retained between chat interactions."""
    request: TripRequest | None = None
    messages: list[dict[str, Any]] = field(default_factory=list)
    plans: dict[str, Plan] = field(default_factory=dict)
    saved_plans: dict[str, Plan] = field(default_factory=dict)
    semantic: dict[str, Any] = field(default_factory=dict)
    resolved_places: dict[str, dict[str, Any]] = field(default_factory=dict)
    unresolved_ambiguities: dict[str, list[dict[str, Any]]] = field(default_factory=dict)
    ambiguity_seen: bool = False
    injection_flagged: bool = False
    user_messages: list[str] = field(default_factory=list)
    answers: list[str] = field(default_factory=list)
    pending: dict[str, Any] | None = None
    tool_calls: list[dict[str, Any]] = field(default_factory=list)
    failed_calls: dict[str, int] = field(default_factory=dict)
    latest_report: dict[str, Any] | None = None
    latest_plan_id: str | None = None
    latest_plan_version: int = -1
    verified_plan_id: str | None = None
    version: int = 0
    verified_version: int = -1
    reviewer_repairs: int = 0
    steps: int = 0
    tokens_in: int = 0
    tokens_out: int = 0
    run_id: str = field(default_factory=lambda: uuid4().hex)
    log_path: str = ""
    wall_time_s: float = 0.0
    finished: bool = False
