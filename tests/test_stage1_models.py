"""Stage 1 tests for trip data and clock parsing."""
from datetime import date, timedelta

import pytest

from trip_agent.models import Stop, TripRequest, resolve_deadline, trip_datetime


def test_midnight_deadline_is_end_of_departure_day() -> None:
    departure = trip_datetime(date(2026, 5, 10), "10 AM")
    deadline = resolve_deadline(departure, "12 AM")
    assert deadline - departure == timedelta(hours=14)


def test_midnight_phrase_with_redundant_label_is_accepted() -> None:
    departure=trip_datetime(date(2026,5,10),"10 AM")
    assert resolve_deadline(departure,"12 AM midnight")-departure==timedelta(hours=14)


def test_early_morning_deadline_rolls_to_next_day() -> None:
    departure = trip_datetime(date(2026, 5, 10), "10 PM")
    deadline = resolve_deadline(departure, "1 AM")
    assert deadline.date() == date(2026, 5, 11)
    assert deadline.hour == 1


def test_later_daytime_deadline_is_rejected() -> None:
    departure = trip_datetime(date(2026, 5, 10), "5 PM")
    with pytest.raises(ValueError, match="after departure"):
        resolve_deadline(departure, "3 PM")


def test_trip_request_requires_aware_times_and_valid_order() -> None:
    departure = trip_datetime(date(2026, 5, 10), "10 AM")
    with pytest.raises(ValueError, match="after departure"):
        TripRequest(start="A", end="B", departure=departure, deadline=departure)


def test_stop_stay_range_is_validated() -> None:
    with pytest.raises(ValueError):
        Stop(name="Museum", stay_min=0)
