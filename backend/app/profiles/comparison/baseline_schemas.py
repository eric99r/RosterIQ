from datetime import date
from typing import Literal
from uuid import UUID

from pydantic import BaseModel

from app.profiles.comparison.schemas import Check


class MatchupOpponent(BaseModel):
    id: UUID
    name: str
    roster_available: bool


class BaselineTeam(BaseModel):
    name: str
    starts: int
    totals: dict[str, float]
    missing_categories: list[str]


class MatchupBaseline(BaseModel):
    status: Literal["choose_opponent", "needs_evidence", "estimated"]
    opponents: list[MatchupOpponent]
    checks: list[Check]
    from_date: date | None = None
    through_date: date | None = None
    sample_from: date | None = None
    sample_through: date | None = None
    own: BaselineTeam | None = None
    opponent: BaselineTeam | None = None
