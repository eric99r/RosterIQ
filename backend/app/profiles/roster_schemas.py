"""Version 1 manual roster exchange format and private read contracts."""

from datetime import UTC, date, datetime
from typing import Annotated, Literal, Self
from uuid import UUID

from pydantic import (
    AwareDatetime,
    BaseModel,
    Field,
    StringConstraints,
    ValidationInfo,
    model_validator,
)

from app.identities.models import AssetType
from app.players.models import Sport
from app.profiles.schemas import (
    AccountCreate,
    ExternalID,
    Input,
    Label,
    LeagueCreate,
    RuleKey,
    SettingsVersionRead,
)

SlotKind = Literal["starter", "bench", "injured", "taxi", "other"]
Scope = Literal["team", "league"]
Source = Literal["manual", "sleeper", "yahoo", "espn"]
PlayerID = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]


class RosterSlotEntry(Input):
    provider_player_id: PlayerID
    name: Label
    asset_type: AssetType = AssetType.ATHLETE
    slot: RuleKey
    slot_kind: SlotKind
    slot_index: Annotated[int, Field(strict=True, ge=1, le=100)]
    eligible_positions: list[RuleKey] | None = None
    status: RuleKey | None = None

    @model_validator(mode="after")
    def check_positions(self) -> Self:
        if self.eligible_positions is not None and len(set(self.eligible_positions)) != len(
            self.eligible_positions
        ):
            raise ValueError("Eligible positions must be unique")
        return self


class WaiverState(Input):
    waiver_position: int | None = Field(default=None, ge=0)
    waiver_budget_used: int | None = None
    total_moves: int | None = Field(default=None, ge=0)
    acquisitions: int | None = Field(default=None, ge=0)


class ImportedTeam(Input):
    external_team_id: ExternalID
    name: Label | None = None
    waiver_state: WaiverState | None = None
    entries: Annotated[list[RosterSlotEntry], Field(max_length=300)]


class RosterImport(Input):
    schema_version: Literal[1]
    account: AccountCreate
    league: LeagueCreate
    managed_external_team_id: ExternalID
    source_as_of: AwareDatetime
    roster_date: date | None = None
    roster_period: Annotated[int, Field(strict=True, ge=1, le=53)] | None = None
    scope: Scope
    complete: Annotated[bool, Field(strict=True)]
    teams: Annotated[list[ImportedTeam], Field(min_length=1, max_length=100)]

    @model_validator(mode="after")
    def validate_snapshot(self, info: ValidationInfo) -> Self:
        if not self.complete:
            raise ValueError("Partial snapshots cannot be published")
        if self.account.platform != self.league.platform:
            raise ValueError("Account and league platform must match")
        if self.source_as_of > datetime.now(UTC):
            raise ValueError("source_as_of must not be in the future")
        self.source_as_of = self.source_as_of.astimezone(UTC)
        team_ids = [team.external_team_id for team in self.teams]
        if len(team_ids) != len(set(team_ids)):
            raise ValueError("Team IDs must be unique in a snapshot")
        if self.managed_external_team_id not in team_ids:
            raise ValueError("Managed team must be included")
        if self.scope == "team" and len(team_ids) != 1:
            raise ValueError("Team scope must contain exactly the managed team")
        if self.scope == "league" and self.league.settings.league_size != len(team_ids):
            raise ValueError("League scope requires the known league size and all team rosters")
        capacities = {
            (slot.kind, slot.slot): slot.count for slot in (self.league.settings.roster_slots or [])
        }
        player_ids = set()
        for ti, team in enumerate(self.teams):
            slots = set()
            for ei, entry in enumerate(team.entries):
                location = f"teams[{ti}].entries[{ei}]"
                if entry.asset_type == AssetType.TEAM_DEFENSE and self.league.sport != Sport.NFL:
                    raise ValueError(f"{location}: team defense is NFL only")
                slot = (entry.slot_kind, entry.slot, entry.slot_index)
                if slot in slots:
                    raise ValueError(f"{location}: duplicate roster slot")
                slots.add(slot)
                if entry.provider_player_id in player_ids:
                    raise ValueError(f"{location}: duplicate player in snapshot")
                player_ids.add(entry.provider_player_id)
                if (
                    capacities
                    and not (info.context or {}).get("provider_observed")
                    and (slot[:2] not in capacities or entry.slot_index > capacities[slot[:2]])
                ):
                    raise ValueError(f"{location}: slot exceeds configured roster capacity")
        return self


class PreviewEntry(BaseModel):
    external_team_id: str
    row: int
    provider_player_id: str
    name: str
    slot: str
    slot_kind: SlotKind
    slot_index: int
    asset_type: AssetType
    resolution: Literal["resolved", "unresolved"]
    identity_id: UUID | None
    asset_id: UUID | None


class ImportPreview(BaseModel):
    scope: Scope
    source_as_of: datetime
    roster_date: date | None = None
    roster_period: int | None = None
    teams: int
    entries: int
    unresolved: int
    missing_settings: list[str]
    rows: list[PreviewEntry]
    fingerprint: str
    replayed: bool


class ImportResult(BaseModel):
    managed_team_id: UUID
    snapshot_id: UUID
    replayed: bool
    entries: int
    unresolved: int


class SnapshotRead(BaseModel):
    source: Source = "manual"
    roster_date: date | None = None
    roster_period: int | None = None
    id: UUID
    scope: Scope
    source_as_of: datetime
    applied_at: datetime
    settings_version_id: UUID
    roster_count: int
    entry_count: int
    unresolved_at_import: int


class AttemptRead(BaseModel):
    source: Source = "manual"
    status: Literal["succeeded", "failed"]
    ended_at: datetime
    error_summary: str | None
    replayed: bool


class EntryRead(BaseModel):
    id: UUID
    provider_player_id: str
    name: str
    asset_type: AssetType
    identity_id: UUID | None
    asset_id_at_import: UUID | None
    canonical_id: UUID | None
    slot: str
    slot_kind: SlotKind
    slot_index: int
    eligible_positions: list[str] | None
    status: str | None


class RosterRead(BaseModel):
    waiver_state: WaiverState | None = None
    managed_team_id: UUID
    snapshot: SnapshotRead | None
    settings_version: SettingsVersionRead | None
    latest_attempt: AttemptRead | None
    freshness: Literal["fresh", "stale", "unknown"]
    ownership_coverage: Literal["team_only", "complete_league", "unknown"]
    entries: list[EntryRead]
