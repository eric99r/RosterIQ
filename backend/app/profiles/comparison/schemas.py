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


class ProductionRate(BaseModel):
    value: float | None
    attempts: float | None


class CategoryImpact(BaseModel):
    key: str
    stat: str | None = None
    direction: Literal["higher", "lower"] | None
    unit: Literal["total", "percent"]
    gained: float | None
    lost: float | None
    change: float | None
    roster_before: float | None
    roster_after: float | None
    roster_change: float | None
    added_rate: ProductionRate | None = None
    dropped_rate: ProductionRate | None = None


class SlotMove(BaseModel):
    player: str
    from_slot: str | None
    to_slot: str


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
    slot_moves: list[SlotMove] = []
    incoming: Sample | None
    outgoing: Sample | None
    points_total_change: float | None
    points_average_change: float | None
    categories: list[CategoryImpact]


class Replacement(BaseModel):
    asset_id: UUID
    name: str
    availability: Literal["available", "waivers"]
    checks: list[Check]
    slot_moves: list[SlotMove]
    games: int
    from_date: date | None
    through_date: date | None
    categories: list[CategoryImpact]
    improved: list[str]
    worsened: list[str]
    unknown: list[str]
    rank: int | None = None


class ReplacementPage(BaseModel):
    provider_status: str
    observed_at: datetime | None
    next_offset: int | None
    priorities: list[str]
    outgoing_games: int
    items: list[Replacement]


class WaiverProduction(BaseModel):
    stat: str | None
    added_rate: ProductionRate
    dropped_rate: ProductionRate


class WaiverSwap(BaseModel):
    add_id: UUID
    add_name: str
    drop_id: UUID
    drop_name: str
    availability: Literal["available", "waivers"]
    positions: list[str]
    add_games: int
    drop_games: int
    improved: list[str]
    worsened: list[str]
    unknown: list[str]
    slot_moves: list[SlotMove]
    checks: list[Check]
    categories: list[WaiverProduction]


class WaiverPage(BaseModel):
    status: Literal["checked", "unsupported", "needs_snapshot", "unavailable", "no_games"]
    observed_at: datetime | None
    next_offset: int | None
    from_date: date | None = None
    through_date: date | None = None
    needs: list[str] = []
    priorities: list[str] = []
    priority_source: Literal["saved", "below_median", "all_categories"] | None = None
    candidates: int = 0
    items: list[WaiverSwap] = []
