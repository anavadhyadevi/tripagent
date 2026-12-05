"""Offline provider, optimizer, opening-window, and tool registry tests."""
from datetime import date
from itertools import permutations

from trip_agent.models import Stop, TripRequest, trip_datetime
from trip_agent.providers.fixtures import FixtureProviders
from trip_agent.tools.geocode import geocode
from trip_agent.tools.opening_hours import get_opening_hours
from trip_agent.tools.optimizer import check_feasibility, optimize_route
from trip_agent.tools.registry import Tool, ToolRegistry


class Matrix:
    def __init__(self, values: dict[tuple[str, str], int]):
        self.values = values

    def travel_minutes(self, origin: str, destination: str) -> float:
        return self.values[(origin, destination)]


def make_request(stops: list[Stop], depart: str = "10 AM", deadline: str = "6 PM") -> TripRequest:
    start = trip_datetime(date(2026, 6, 2), depart)
    end = trip_datetime(date(2026, 6, 2), deadline)
    return TripRequest(start="Start", end="End", departure=start, deadline=end, stops=stops, traffic_buffer=1.0)


def test_fixture_provider_reads_place_travel_and_hours() -> None:
    provider = FixtureProviders("evals/fixtures/default.json")
    assert provider.geocode("orion mall")[0]["name"] == "Orion Mall"
    assert provider.travel_minutes("college", "museum") == 20
    assert provider.opening_hours("museum", "Tuesday")["open_at"] == "09:00"


def test_fixture_missing_route_is_explicit() -> None:
    provider = FixtureProviders("evals/fixtures/default.json")
    try:
        provider.travel_minutes("unknown", "nowhere")
    except KeyError as exc:
        assert "No travel fixture" in str(exc)
    else:
        raise AssertionError("Missing route should not invent a duration")


def test_optimizer_matches_reference_permutation_solver() -> None:
    stops = [Stop(name="A", stay_min=10), Stop(name="B", stay_min=10), Stop(name="C", stay_min=10)]
    matrix_values = {("Start","A"):12,("Start","B"):9,("Start","C"):20,("A","B"):10,("A","C"):4,("B","A"):5,("B","C"):8,("C","A"):3,("C","B"):6,("A","End"):8,("B","End"):15,("C","End"):10}
    provider = Matrix(matrix_values)
    request = make_request(stops)
    plan = optimize_route(request, provider)
    arrival_costs = [(matrix_values[("Start", o[0].name)] + 10 + matrix_values[(o[0].name, o[1].name)] + 10 + matrix_values[(o[1].name, o[2].name)] + 10 + matrix_values[(o[2].name, "End")], tuple(x.name for x in o)) for o in permutations(stops)]
    expected = min(arrival_costs)
    assert plan.order == list(expected[1])
    assert plan.total_min == expected[0]
    assert check_feasibility(plan, request)["feasible"]


def test_optimizer_waits_for_opening_and_verifier_counts_wait() -> None:
    request = make_request([Stop(name="Museum", stay_min=30, open_at="11:00", close_at="12:00")])
    plan = optimize_route(request, Matrix({("Start","Museum"):20,("Museum","End"):20}))
    assert plan.timings[0].arrive.hour == 10
    assert plan.timings[0].wait_min == 40
    assert plan.timings[0].leave.hour == 11 and plan.timings[0].leave.minute == 30
    assert check_feasibility(plan, request)["feasible"]


def test_stop_that_cannot_fit_window_produces_infeasible_plan() -> None:
    request = make_request([Stop(name="Museum", stay_min=60, open_at="09:00", close_at="10:30")])
    plan = optimize_route(request, Matrix({("Start","Museum"):20,("Museum","End"):20}))
    assert not plan.feasible


def test_what_if_exclusion_never_makes_a_must_stop_feasible() -> None:
    request=make_request([Stop(name="Temple",stay_min=20)])
    plan=optimize_route(request,Matrix({("Start","End"):10}),exclude_stops=["Temple"])
    assert not plan.feasible
    assert not check_feasibility(plan,request)["feasible"]


def test_ambiguous_geocode_returns_candidates_without_guessing() -> None:
    class Geo:
        def geocode(self, query: str) -> list[dict]:
            return [{"name":"Orion A","lat":12.9,"lon":77.5,"confidence":.8},{"name":"Orion B","lat":13.1,"lon":77.6,"confidence":.75}]
    result = geocode("Orion", Geo())
    assert result["ok"] and result["data"]["ambiguous"]


def test_opening_hours_unknown_is_not_invented() -> None:
    result = get_opening_hours("Unknown", "Tuesday", FixtureProviders("evals/fixtures/default.json"))
    assert result["data"]["window"] == "unknown"


def test_registry_rejects_invalid_arguments_before_execution() -> None:
    calls: list[dict] = []
    registry = ToolRegistry()
    registry.register(Tool("demo", "demo", {"type":"object","properties":{"name":{"type":"string"}},"required":["name"]}, lambda args: calls.append(args) or {"ok":True}))
    result = registry.dispatch("demo", {"unexpected": "value"})
    assert not result["ok"] and not calls
