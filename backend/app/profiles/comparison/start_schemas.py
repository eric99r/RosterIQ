from datetime import date
from typing import Literal

from pydantic import BaseModel

from app.profiles.comparison.schemas import Check

DayState = Literal["fits", "full", "off"]


class StartDay(BaseModel):
    date: date
    pickup: DayState
    drop: DayState


class StartEstimate(BaseModel):
    status: Literal["estimated", "blocked", "needs_evidence", "needs_waiver_date"]
    effective_on: date | None = None
    pickup_team: str | None = None
    drop_team: str | None = None
    pickup_starts: int | None = None
    drop_starts: int | None = None
    checks: list[Check]
    days: list[StartDay]
