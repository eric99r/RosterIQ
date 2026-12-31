from datetime import date, datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel


class ScoreboardTeam(BaseModel):
    name: str
    totals: dict[str, int]
    reported_rates: dict[str, float]


class Scoreboard(BaseModel):
    season: int
    week: int
    observed_at: datetime
    mode: Literal["categories", "one_win"]
    status: Literal["scheduled", "in_progress", "final", "unknown", "no_matchup"]
    before_start: bool = False
    starts_on: date | None = None
    ends_on: date | None = None
    own: ScoreboardTeam | None = None
    opponent: ScoreboardTeam | None = None
    opponent_team_id: UUID | None = None
    category_results: dict[str, Literal["win", "loss", "tie"]]
    final_result: Literal["win", "loss", "tie"] | None = None
