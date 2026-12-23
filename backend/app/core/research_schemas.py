"""Typed research responses. Extra evidence fields survive additive API evolution."""

from datetime import date, datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict

from app.imports.schemas import FreshnessRead
from app.players.models import Sport


class EvidenceModel(BaseModel):
    model_config = ConfigDict(extra="allow")


class Coverage(BaseModel):
    observed: int
    expected: int
    missing: int
    complete: bool


class Rate(EvidenceModel):
    value: float | None
    numerator: float | None
    denominator: float | None
    definition: str


class Metric(EvidenceModel):
    label: str
    unit: str
    definition: str
    value: float | None
    numerator: float | None
    denominator: float | None
    sample_count: int
    expected_count: int
    minimum_count: int
    reason: str | None


class Summary(EvidenceModel):
    logs: int
    stats: dict[str, float | None]
    averages: dict[str, float | None]
    coverage: dict[str, Coverage]
    rates: dict[str, Rate]
    period_start: date | None
    period_end: date | None
    short_sample: bool
    requested_logs: int | None
    advanced_metrics: dict[str, Metric]
    advanced_rule_version: str
    advanced_unavailable: dict[str, str]


class SourceStatus(FreshnessRead):
    model_config = ConfigDict(extra="allow")


class Leader(Summary):
    name: str
    team: str
    position: str | None = None
    gsis_id: str | None = None
    espn_id: str | None = None
    asset_id: UUID | None = None


class Selection(EvidenceModel):
    window: str
    date_from: date | None
    date_to: date | None
    requested_logs: int | None
    denominator: str


class LeaderPage(EvidenceModel):
    items: list[Leader]
    total: int
    season: int
    season_type: Literal["REG", "POST"]
    selection: Selection
    basis: Literal["averages", "totals"]
    source_status: SourceStatus


class GameLine(EvidenceModel):
    game_id: str
    gameday: date
    team: str
    opponent: str
    game_status: str
    participation: str
    stats: dict[str, float | None]


class GameHistory(EvidenceModel):
    name: str
    season: int
    season_type: Literal["REG", "POST"]
    selection: Selection
    source_status: SourceStatus
    summary: Summary
    items: list[GameLine]
    total: int
    limit: int
    offset: int
    corrections: str


class DiscoverySource(EvidenceModel):
    provider: str
    provider_player_id: str
    identity_id: UUID
    catalog_id: UUID | None
    provenance: str
    review_reason: str | None
    research: dict | None


class SeasonSummary(Summary):
    season: int


class DiscoveredPlayer(EvidenceModel):
    id: str
    canonical_id: UUID | None
    name: str
    sport: Sport
    asset_type: Literal["ATHLETE", "TEAM_DEFENSE"]
    resolution: Literal["resolved", "unresolved"]
    aliases: list[str]
    sources: list[DiscoverySource]
    team: str | None
    position: str | None
    last_observed: date | None
    season_stats: SeasonSummary | None = None
    rank: int | None = None
    roster_status: str
    roster_freshness: str


class DiscoveryPage(EvidenceModel):
    items: list[DiscoveredPlayer]
    total: int
    limit: int
    offset: int
    source_status: list[SourceStatus]
    coverage: str


class ComparisonItem(EvidenceModel):
    selection: str
    resolved_selection: str
    name: str
    identity_status: Literal["resolved", "unresolved"]
    source_player_id: str | None
    reason: str | None
    summary: Summary
    source_status: SourceStatus | None


class ComparisonPage(EvidenceModel):
    sport: Sport
    asset_type: Literal["ATHLETE", "TEAM_DEFENSE"]
    season: int
    season_type: Literal["REG", "POST"]
    date_from: date | None
    date_to: date | None
    metrics: list[str]
    items: list[ComparisonItem]
    calculated_at: datetime
    denominator: str


class TrendDimension(EvidenceModel):
    label: str
    fields: list[str]
    recent: dict | None
    baseline: dict | None
    absolute_delta: float | None
    relative_delta_pct: float | None
    reasons: list[str]


class Trend(EvidenceModel):
    provider: str
    provider_player_id: str
    name: str
    team: str | None
    position: str | None
    role: TrendDimension
    production: TrendDimension
    evidence_complete: bool


class TrendPage(EvidenceModel):
    items: list[Trend]
    total: int
    limit: int
    offset: int
    sport: Sport
    season: int
    season_type: Literal["REG", "POST"]
    as_of: date
    calculated_at: datetime
    rule_version: str
    source_status: SourceStatus
