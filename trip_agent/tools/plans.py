"""Persistent named plans for later loading and revision."""
from __future__ import annotations
import json
from pathlib import Path
from trip_agent.models import Plan


class PlanStore:
    """Persist serialized plans under user-provided names."""
    def __init__(self, path: str | Path = "trip_agent/memory/data/plans.json") -> None:
        self.path = Path(path); self.path.parent.mkdir(parents=True, exist_ok=True)
        self.plans: dict[str, Plan] = {}
        if self.path.exists():
            raw = json.loads(self.path.read_text(encoding="utf-8"))
            self.plans = {name:Plan.model_validate(value) for name,value in raw.items()}

    def save(self, plan_id: str, name: str, plans: dict[str, Plan]) -> dict:
        if plan_id not in plans: return {"ok":False,"summary":"Plan not found","error":f"Unknown plan id {plan_id}","hint":"Optimize a route first."}
        if not name.strip(): return {"ok":False,"summary":"Name is required","error":"empty_name","hint":"Choose a plan name."}
        overwritten = name in self.plans
        self.plans[name] = plans[plan_id]
        self.path.write_text(json.dumps({key:p.model_dump(mode="json") for key,p in self.plans.items()},indent=2),encoding="utf-8")
        return {"ok":True,"summary":f"Saved plan as {name}","data":{"name":name,"overwritten":overwritten}}

    def load(self, name: str, plans: dict[str, Plan]) -> dict:
        plan = self.plans.get(name)
        if plan is None: return {"ok":False,"summary":"Saved plan not found","error":name,"hint":"Check the saved plan name."}
        plans[plan.plan_id] = plan
        return {"ok":True,"summary":f"Loaded plan {name}","data":plan.model_dump(mode="json")}
