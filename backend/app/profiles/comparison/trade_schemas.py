from datetime import date
from typing import Literal
from uuid import UUID

from pydantic import BaseModel

from app.profiles.comparison.schemas import SlotMove


class TradePartner(BaseModel):
    team_id: UUID
    name: str
    coverage: Literal["ready", "partial", "unavailable"]
    players: int
    resolved: int


class TradeCategory(BaseModel):
    key: str
    unit: Literal["per_game", "percent"]
    before: float | None
    after: float | None
    before_players: int
    after_players: int
    direction: Literal["higher", "lower"] | None


class TradeSide(BaseModel):
    sends: str
    receives: str
    sends_games: int
    receives_games: int
    slot_moves: list[SlotMove]
    categories: list[TradeCategory]
    improved: list[str]
    worsened: list[str]
    unknown: list[str]


class TradeSuggestion(BaseModel):
    manager: TradeSide
    partner: TradeSide


class TradePage(BaseModel):
    status: Literal["ready", "needs_snapshot", "no_games"]
    partners: list[TradePartner]
    from_date: date | None = None
    through_date: date | None = None
    priorities: list[str]
    partner_priorities: list[str]
    partner_priority_source: Literal["below_median", "all_categories"] | None = None
    blocked: int = 0
    incomplete: int = 0
    one_sided: int = 0
    total: int = 0
    items: list[TradeSuggestion]
