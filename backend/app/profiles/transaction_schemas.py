from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


class PlayerMove(BaseModel):
    provider_player_id: str
    name: str | None


class LineupMove(PlayerMove):
    from_slot: str | None
    to_slot: str | None


class DraftPickMove(BaseModel):
    direction: Literal["received", "sent"]
    season: int
    round: int
    original_roster: int


class BudgetMove(BaseModel):
    direction: Literal["received", "sent"]
    amount: int


class Transaction(BaseModel):
    transaction_id: str
    kind: Literal["free_agent", "waiver", "trade", "lineup", "other"]
    status: Literal["complete", "failed", "pending", "canceled", "unknown"]
    event_label: str | None = None
    created_at: datetime | None
    updated_at: datetime | None
    waiver_bid: int | None
    adds: list[PlayerMove]
    drops: list[PlayerMove]
    lineup_moves: list[LineupMove] = Field(default_factory=list)
    draft_picks: list[DraftPickMove]
    budget_transfers: list[BudgetMove]


class TransactionHistory(BaseModel):
    season: int
    observed_at: datetime
    items: list[Transaction]
    total: int
    offset: int
    next_offset: int | None


class TransactionPage(TransactionHistory):
    week: int


class RecentTransactions(TransactionHistory):
    week: None
