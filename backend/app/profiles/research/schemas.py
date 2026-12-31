from datetime import date, datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel

from app.identities.models import AssetType
from app.players.models import Sport
from app.profiles.models import Platform


class LeagueEvidence(BaseModel):
    asset_id: UUID
    name: str
    asset_type: AssetType
    statistical_key: str | None
    status: Literal["owned", "available", "waivers"]
    on_my_team: bool = False
    eligible_positions: list[str] | None


class ResearchContext(BaseModel):
    platform: Platform
    sport: Sport
    season: int
    snapshot_id: UUID | None
    observed_at: datetime | None
    freshness: Literal["fresh", "stale", "unknown"]
    coverage: Literal["team_only", "complete_league", "unknown"]
    settings_version: int | None
    scoring_format: str | None
    missing_settings: list[str]
    provider_status: Literal["unchecked", "checked", "unavailable", "unsupported", "needs_snapshot"]
    provider_observed_at: datetime | None
    next_offset: int | None
    entries: list[LeagueEvidence]


class CategoryGuide(BaseModel):
    key: str
    unit: Literal["total", "percent"] | None
    team_value: float | None
    league_median: float | None
    contributors: int
    comparable_teams: int
    guidance: Literal["strength", "competitive", "needs_support", "insufficient"]


class PositionStat(BaseModel):
    key: str
    unit: Literal["total", "percent"]
    value: float | None
    attempts: float | None


class PositionPlayer(BaseModel):
    entry_id: UUID
    games: int
    categories: list[PositionStat]


class CategoryStrategy(BaseModel):
    status: Literal["needs_rosters", "needs_games", "analyzed"]
    from_date: date | None
    through_date: date | None
    roster_players: int
    categories: list[CategoryGuide]
    players: list[PositionPlayer]
