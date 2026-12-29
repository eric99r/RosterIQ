from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel


class DatedLineupEntry(BaseModel):
    provider_player_id: str
    name: str
    slot: str | None
    slot_kind: Literal["starter", "bench", "injured", "other"]


class DatedLineup(BaseModel):
    lineup_date: date
    observed_at: datetime
    team_name: str
    entries: list[DatedLineupEntry]
