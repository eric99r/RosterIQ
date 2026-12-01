from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict

from app.imports.models import RunStatus


class RunRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    source: str
    dataset: str
    scope: str
    status: RunStatus
    effective_status: RunStatus
    started_at: datetime
    ended_at: datetime | None
    source_as_of: datetime | None
    fetched_at: datetime | None
    snapshot_at: datetime | None
    fetch_mode: str
    snapshot_sha256: str | None
    rows_seen: int
    rows_written: int
    rows_skipped: int
    error_summary: str | None


class RunPage(BaseModel):
    items: list[RunRead]
    total: int
    limit: int
    offset: int


class FreshnessRead(BaseModel):
    source: str
    dataset: str
    scope: str
    latest_run: RunRead | None
    last_successful_run: RunRead | None
    freshness: str
    age_seconds: float | None
    stale_after_seconds: int
