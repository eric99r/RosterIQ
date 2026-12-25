"""Read contract for applying a saved league rule version to historical logs."""

from datetime import date
from typing import Literal
from uuid import UUID

from pydantic import BaseModel

from app.players.models import Sport
from app.profiles.roster_schemas import Source


class RuleContribution(BaseModel):
    rule: str
    stat: str
    observed: float
    weight: float
    points: float
    minimum: int | None
    maximum: int | None


class GameScore(BaseModel):
    game_id: str
    gameday: date
    week: int | None
    opponent: str
    points: float | None
    contributions: list[RuleContribution]
    missing_stats: list[str]


class CategoryContribution(BaseModel):
    key: str
    stat: str | None
    direction: Literal["higher", "lower"] | None
    value: float | None
    unit: Literal["percent", "total"]
    numerator: float | None
    denominator: float | None
    games_observed: int


class HistoricalScoring(BaseModel):
    status: Literal["available", "incomplete", "unavailable"]
    managed_team_id: UUID
    snapshot_id: UUID
    asset_id: UUID
    player_name: str
    sport: Sport
    season: int
    season_type: Literal["REG", "POST"]
    date_from: date | None
    date_to: date | None
    settings_version_id: UUID
    settings_version: int
    scoring_source: Source
    scoring_format: Literal["points", "categories", "rotisserie"] | None
    games_observed: int
    nba_games_excluded: int
    complete_games: int | None
    points_total: float | None
    points_average: float | None
    issues: list[str]
    games: list[GameScore]
    categories: list[CategoryContribution]
