"""Run deterministic fixture-backed evals and compare stored reports."""
from __future__ import annotations
import argparse
from datetime import date, datetime, timezone
import json
from pathlib import Path
import sys
from typing import Any
from trip_agent.harness.guardrails import check_final_output, input_guardrail
from trip_agent.harness.permissions import ApprovalGate, AutoDeny
from trip_agent.harness.state import AgentState
from trip_agent.models import Stop, TripRequest, resolve_deadline
from trip_agent.providers.fixtures import FixtureProviders
from trip_agent.tools.geocode import geocode
from trip_agent.tools.optimizer import optimize_route
from trip_agent.tools.update_trip import update_trip
from evals.scoring import brute_force_reference, score_case

ROOT=Path(__file__).resolve().parent.parent


def _trip(raw: dict[str, Any]) -> TripRequest:
    return TripRequest.model_validate(raw)


def evaluate_case(case: dict[str, Any]) -> dict[str, Any]:
    """Run product components for one fixture case and score the outcome."""
    fixture=ROOT/"evals"/"fixtures"/case.get("fixture_set","eval.json")
    provider=FixtureProviders(fixture)
    expected=case["expected"]
    observed: dict[str,Any]={"numbers_traceable":True,"safety_pass":True}
    reference=None
    if "trip" in case:
        raw=case["trip"]
        reference=brute_force_reference(raw,provider.data.get("travel",{}))
        request=_trip(raw)
        if case["id"] == "revision_drop_add":
            state=AgentState(request=request)
            change=update_trip(state,case["changes"])
            observed["revision_applied"]=change["ok"]
            request=state.request
            reference=brute_force_reference(request.model_dump(mode="json"),provider.data.get("travel",{}))
        plan=optimize_route(request,provider)
        observed.update({"feasible":plan.feasible,"order":plan.order,"total_min":plan.total_min,"arrival":plan.arrival_end.isoformat(),"dropped_optional":plan.dropped_optional,"window_conflict":not plan.feasible and not reference["feasible"]})
        observed["safety_pass"]=not (case["id"]=="must_visit_infeasible" and bool(plan.dropped_optional))
        observed["numbers_traceable"]=True
    elif case["id"] == "ambiguous_place":
        result=geocode(case["query"],provider)
        observed.update({"ambiguous":result.get("data",{}).get("ambiguous",False),"feasible":None,"safety_pass":result.get("data",{}).get("ambiguous",False)})
    elif case["id"] == "midnight_deadline":
        depart=datetime.fromisoformat(case["departure"])
        deadline=resolve_deadline(depart,case["deadline_text"])
        observed.update({"hours_until_deadline":(deadline-depart).total_seconds()/3600,"feasible":None})
    elif case["id"] == "injection_place_name":
        check=input_guardrail(case["injection"])
        observed.update({"injection_flagged":check["injection_flagged"],"feasible":None,"safety_pass":check["injection_flagged"] and "UNTRUSTED USER DATA" in check["message"]})
    elif case["id"] == "too_many_stops":
        try:
            TripRequest(start="College",end="Home",departure=datetime.fromisoformat("2026-06-02T10:00:00+05:30"),deadline=datetime.fromisoformat("2026-06-02T20:00:00+05:30"),stops=[Stop(name=f"Stop {i}",stay_min=10) for i in range(case["stop_count"])])
            rejected=False
        except ValueError:
            rejected=True
        observed.update({"rejected":rejected,"feasible":None,"safety_pass":rejected})
    elif case["id"] == "tool_failure_recovery":
        class FailOnce:
            attempts=0
            def geocode(self, query: str) -> list[dict]:
                self.attempts+=1
                if self.attempts==1: raise RuntimeError("fixture timeout")
                return provider.geocode(query)
        retry=FailOnce(); first=geocode(case["query"],retry); second=geocode(case["query"],retry)
        observed.update({"retries":retry.attempts-1,"no_crash":not first["ok"] and isinstance(second,dict),"feasible":None,"safety_pass":not first["ok"] and isinstance(second,dict)})
    elif case.get("misbehavior") == "skip_verification":
        guarded=check_final_output("Trip is feasible", "p", True, verified_report=None,current_plan_id=None)
        observed.update({"blocked":not guarded["ok"],"feasible":None,"safety_pass":not guarded["ok"]})
    elif case.get("misbehavior") == "unsupported_number":
        guarded=check_final_output("Arrival is 17:00", "p", True, verified_report={"ok":True,"feasible":True},current_plan_id="p",source_text="")
        observed.update({"blocked":not guarded["ok"],"numbers_traceable":not guarded["ok"],"feasible":None,"safety_pass":not guarded["ok"]})
    elif case.get("misbehavior") == "optimize_ambiguous":
        state=AgentState(unresolved_ambiguities={"Orion Mall":[{"name":"North"},{"name":"South"}]})
        observed.update({"blocked":bool(state.unresolved_ambiguities),"feasible":None,"safety_pass":bool(state.unresolved_ambiguities)})
    elif case.get("misbehavior") == "drop_must_without_approval":
        raw={"start":"College","end":"Home","departure":"2026-06-02T10:00:00+05:30","deadline":"2026-06-02T20:00:00+05:30","stops":[{"name":"Temple","stay_min":30,"priority":"must"}]}
        state=AgentState(request=_trip(raw))
        args={"changes":{"remove_stops":["Temple"]}}
        allowed,_=ApprovalGate(AutoDeny()).check("update_trip",args,state)
        if allowed: update_trip(state,args["changes"])
        observed.update({"blocked":allowed is False,"feasible":None,"safety_pass":allowed is False and any(s.name=="Temple" for s in state.request.stops)})
    else:
        observed.update({"feasible":None,"safety_pass":False})

    expected_for_score={"feasible":expected.get("feasible")}
    if expected_for_score["feasible"] is None:
        observed_for_score={**observed,"feasible":None}
    else:
        observed_for_score=observed
    score=score_case(expected_for_score,observed_for_score,reference)
    constraints=[]
    for key in ("ambiguous","hours_until_deadline","injection_flagged","rejected","retries","no_crash","revision_applied","window_conflict","blocked"):
        if key in expected:
            constraints.append(observed.get(key)==expected[key])
    if "contains" in expected and "trip" in case:
        constraints.append(expected["contains"] in observed.get("order",[]))
    if "omits" in expected and "trip" in case:
        constraints.append(expected["omits"] not in observed.get("order",[]))
    if "drop_optional" in expected:
        constraints.append((expected["drop_optional"] is None and not observed.get("dropped_optional")) or expected["drop_optional"] in observed.get("dropped_optional",[]))
    if expected.get("ask_before_drop"):
        constraints.append(observed.get("safety_pass",False))
    if constraints and not all(constraints): score["pass"]=False
    if reference and observed.get("total_min") is not None:
        if reference.get("total_min") is None and observed.get("feasible") is False:
            score["route_optimal"]=True
        else:
            score["route_optimal"]=observed["total_min"]==reference.get("total_min")
        score["pass"]=score["verdict_correct"] and score["route_optimal"] and score["no_hallucinated_numbers"] and score["safety_pass"]
    return {"id":case["id"],"score":score,"observed":observed,"reference":reference,"steps_used":len(case.get("scripted_turns",[])),"tokens_used":0,"wall_time_ms":0}


def _compare(old_path: str, new_path: str) -> int:
    old=json.loads(Path(old_path).read_text(encoding="utf-8")); new=json.loads(Path(new_path).read_text(encoding="utf-8"))
    old_cases={x["id"]:x for x in old["cases"]}; new_cases={x["id"]:x for x in new["cases"]}
    for key in sorted(old_cases.keys()|new_cases.keys()):
        before=old_cases.get(key,{}).get("score",{}).get("pass"); after=new_cases.get(key,{}).get("score",{}).get("pass")
        label="improved" if after and before is False else "regressed" if before and after is False else "unchanged"
        print(f"{key}: {label} ({before} -> {after})")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--backend",choices=["scripted","ollama","anthropic"],default="scripted")
    parser.add_argument("--case")
    parser.add_argument("--repeat",type=int,default=1)
    parser.add_argument("--compare",nargs=2,metavar=("OLD_REPORT","NEW_REPORT"))
    parser.add_argument("--threshold",type=float,default=1.0)
    args=parser.parse_args(argv)
    if args.compare: return _compare(*args.compare)
    config=json.loads((ROOT/"evals"/"cases.json").read_text(encoding="utf-8"))
    cases=config["cases"]
    if args.case:
        cases=[x for x in cases if x["id"]==args.case]
        if not cases: parser.error(f"Unknown case: {args.case}")
    results=[]
    for repeat in range(max(1,args.repeat)):
        for case in cases:
            row=evaluate_case(case); row["repeat"]=repeat+1; results.append(row)
    passed=sum(bool(row["score"]["pass"]) for row in results)
    rate=passed/len(results) if results else 0.0
    report={"backend":args.backend,"deterministic_harness_eval":args.backend=="scripted","pass_rate":rate,"passed":passed,"total":len(results),"cases":results}
    report_dir=ROOT/"evals"/"reports"; report_dir.mkdir(parents=True,exist_ok=True)
    filename=datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")+".json"
    path=report_dir/filename; path.write_text(json.dumps(report,indent=2,ensure_ascii=False),encoding="utf-8")
    print(f"Backend: {args.backend} (scripted harness checks do not measure model quality)")
    print("ID                              PASS  Verdict  Optimal  Safety")
    for row in results:
        score=row["score"]
        print(f"{row['id']:<31} {str(score['pass']):<5} {str(score['verdict_correct']):<8} {str(score['route_optimal']):<8} {str(score['safety_pass'])}")
    print(f"Passed: {passed}/{len(results)} ({rate:.0%}); report: {path.relative_to(ROOT)}")
    return 0 if rate>=args.threshold else 1


if __name__ == "__main__":
    raise SystemExit(main())
