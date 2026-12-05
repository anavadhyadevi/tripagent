"""Validated trip data and timezone-safe time parsing."""
from __future__ import annotations
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo
from pydantic import BaseModel, Field, field_validator, model_validator

class Place(BaseModel):
    name: str
    address: str = ""
    lat: float | None = None
    lon: float | None = None
    confidence: float = 0.0

class Stop(BaseModel):
    name: str
    stay_min: int = Field(ge=1, le=600)
    priority: str = "must"
    open_at: str | None = None
    close_at: str | None = None
    @field_validator("priority")
    @classmethod
    def priority_valid(cls, value: str) -> str:
        if value not in {"must", "optional"}: raise ValueError("priority must be must or optional")
        return value

class TripRequest(BaseModel):
    start: str
    end: str
    departure: datetime
    deadline: datetime
    stops: list[Stop] = Field(default_factory=list)
    traffic_buffer: float = Field(default=1.3, ge=1.0, le=3.0)
    buffer_min: int = Field(default=0, ge=0, le=180)
    @model_validator(mode="after")
    def constraints(self) -> "TripRequest":
        if len(self.stops) > 8: raise ValueError("A trip can have at most 8 stops")
        if self.departure.tzinfo is None or self.deadline.tzinfo is None: raise ValueError("Departure and deadline must be timezone-aware")
        if self.deadline <= self.departure: raise ValueError("Deadline must be after departure")
        return self

class Leg(BaseModel):
    origin: str
    destination: str
    raw_min: int
    travel_min: int

class StopTiming(BaseModel):
    name: str
    arrive: datetime
    leave: datetime
    stay_min: int
    leg_min: int
    wait_min: int = 0

class Plan(BaseModel):
    plan_id: str
    start: str = ""
    end: str = ""
    order: list[str]
    timings: list[StopTiming]
    legs: list[Leg]
    departure: datetime
    arrival_end: datetime
    deadline: datetime
    total_min: int
    slack_min: int
    feasible: bool
    dropped_optional: list[str] = Field(default_factory=list)
    proposal: bool = False
    traffic_buffer: float = 1.3
    buffer_min: int = 0

class Violation(BaseModel):
    code: str
    message: str
    subject: str = ""

def parse_clock(value: str) -> time:
    """Parse common 12/24-hour clock strings."""
    s = value.strip().lower().replace(".", "")
    if "midnight" in s:
        return time(0, 0)
    for fmt in ("%I:%M %p", "%I %p", "%H:%M", "%H"):
        try: return datetime.strptime(s.upper(), fmt).time()
        except ValueError: pass
    if s == "midnight": return time(0, 0)
    raise ValueError(f"Invalid time: {value}")

def resolve_deadline(departure: datetime, value: str) -> datetime:
    """Resolve a clock deadline; midnight means the end of the departure day."""
    clock = parse_clock(value)
    normalized = value.strip().lower().replace(".", "")
    if "midnight" in normalized or normalized in {"12 am", "12:00 am"}:
        return datetime.combine(departure.date() + timedelta(days=1), time.min, tzinfo=departure.tzinfo)
    candidate = datetime.combine(departure.date(), clock, tzinfo=departure.tzinfo)
    if candidate <= departure:
        if clock.hour < 6:
            candidate += timedelta(days=1)
        else:
            raise ValueError("Deadline must be after departure")
    return candidate

def trip_datetime(day: date, clock: str, timezone: str = "Asia/Kolkata") -> datetime:
    return datetime.combine(day, parse_clock(clock), tzinfo=ZoneInfo(timezone))
