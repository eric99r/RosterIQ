from datetime import datetime
from typing import Literal

from pydantic import BaseModel


class PlayerMove(BaseModel):
    provider_player_id: str
    name: str | None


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
    kind: Literal["free_agent", "waiver", "trade", "other"]
    status: Literal["complete", "failed", "pending", "unknown"]
    created_at: datetime | None
    updated_at: datetime | None
    waiver_bid: int | None
    adds: list[PlayerMove]
    drops: list[PlayerMove]
    draft_picks: list[DraftPickMove]
    budget_transfers: list[BudgetMove]


class TransactionPage(BaseModel):
    season: int
    week: int
    observed_at: datetime
    items: list[Transaction]
    total: int
    offset: int
    next_offset: int | None
