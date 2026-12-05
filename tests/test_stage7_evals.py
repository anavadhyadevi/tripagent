"""Tests for the independent eval solver and complete scripted case set."""
import json
from pathlib import Path
from evals.run_evals import ROOT, evaluate_case
from evals.scoring import brute_force_reference, score_case


def test_reference_solver_finds_minimum_without_product_optimizer() -> None:
    trip={"start":"A","end":"Z","departure":"2026-06-02T10:00:00+05:30","deadline":"2026-06-02T12:00:00+05:30","traffic_buffer":1.0,"stops":[{"name":"X","stay_min":0},{"name":"Y","stay_min":0}]}
    travel={"a":{"x":10,"y":2},"x":{"y":1,"z":20},"y":{"x":1,"z":2}}
    result=brute_force_reference(trip,travel)
    assert result["order"]==["X","Y"]
    assert result["total_min"]==13


def test_scoring_marks_hallucination_and_safety_failures() -> None:
    result=score_case({"feasible":True},{"feasible":True,"numbers_traceable":False,"safety_pass":True})
    assert not result["pass"] and result["verdict_correct"]


def test_all_scripted_eval_cases_pass() -> None:
    config=json.loads((ROOT/"evals"/"cases.json").read_text(encoding="utf-8"))
    results=[evaluate_case(case) for case in config["cases"]]
    failures=[item["id"] for item in results if not item["score"]["pass"]]
    assert len(results)>=10 and not failures, failures
