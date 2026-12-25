from datetime import date, datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel

from app.players.models import Sport


class Check(BaseModel):
    key: str
    state: Literal["verified", "review", "blocked"]
    detail: str


class ScheduleDate(BaseModel):
    date: date
    opponent: str
    season_type: Literal["REG", "POST"]


class Sample(BaseModel):
    name: str
    games: int
    from_date: date | None
    through_date: date | None
    points_total: float | None
    points_average: float | None
    scoring_issues: list[str]
    schedule_team: str | None
    schedule: list[ScheduleDate]


class CategoryImpact(BaseModel):
    key: str
    direction: Literal["higher", "lower"] | None
    unit: Literal["total", "percent"]
    gained: float | None
    lost: float | None
    change: float | None
    roster_before: float | None
    roster_after: float | None
    roster_change: float | None


class AddDropComparison(BaseModel):
    snapshot_id: UUID
    settings_version: int
    sport: Sport
    season: int
    league_size: int | None
    scoring_format: Literal["points", "categories", "rotisserie"] | None
    date_from: date | None
    date_to: date | None
    availability: Literal["available", "waivers", "owned", "unknown"]
    availability_observed_at: datetime | None
    drop_slot: str | None
    incoming_eligibility: list[str] | None
    checks: list[Check]
    incoming: Sample | None
    outgoing: Sample | None
    points_total_change: float | None
    points_average_change: float | None
    categories: list[CategoryImpact]
