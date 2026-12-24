"""Validated settings documents and profile API contracts."""

import json
from datetime import datetime
from typing import Annotated, Literal, Self
from uuid import UUID

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    JsonValue,
    StrictFloat,
    StringConstraints,
    model_validator,
)

from app.players.models import Sport
from app.profiles.models import Platform

ExternalID = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=150)]
Label = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=150)]
RuleKey = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
Count = Annotated[int, Field(strict=True, ge=1, le=100)]
LimitCount = Annotated[int, Field(strict=True, ge=0, le=10000)]
Season = Annotated[int, Field(strict=True, ge=1900, le=2100)]


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


class ScoringModifier(Input):
    rule: RuleKey
    parameters: dict[RuleKey, JsonValue]


class Category(Input):
    key: RuleKey
    direction: Literal["higher", "lower"] | None = None


class RosterSlot(Input):
    slot: RuleKey
    kind: Literal["starter", "bench", "injured", "taxi", "other"]
    count: Count
    eligible_positions: list[RuleKey] | None = None

    @model_validator(mode="after")
    def validate_eligibility(self) -> Self:
        if self.eligible_positions is not None:
            if len(set(self.eligible_positions)) != len(self.eligible_positions):
                raise ValueError("Eligible positions must be unique")
            if self.kind == "starter" and not self.eligible_positions:
                raise ValueError("A known starter eligibility list must contain positions")
        return self


class LineupLocks(Input):
    mode: Literal["game_start", "daily", "weekly", "none", "other"] | None = None
    details: dict[RuleKey, JsonValue] | None = None


class WaiverRules(Input):
    mode: Literal["none", "priority", "rolling", "faab", "other"] | None = None
    details: dict[RuleKey, JsonValue] | None = None


class TransactionLimit(Input):
    # A present limit with maximum=None means unlimited; an absent limit is unknown.
    maximum: LimitCount | None


class TransactionRules(Input):
    weekly_add_limit: TransactionLimit | None = None
    season_add_limit: TransactionLimit | None = None
    details: dict[RuleKey, JsonValue] | None = None


class LeagueSettings(Input):
    league_size: Annotated[int, Field(strict=True, ge=2, le=100)] | None = None
    scoring_format: Literal["points", "categories", "rotisserie"] | None = None
    scoring_weights: dict[RuleKey, StrictFloat | None] | None = None
    scoring_modifiers: list[ScoringModifier] | None = None
    categories: list[Category] | None = None
    roster_slots: list[RosterSlot] | None = None
    lineup_locks: LineupLocks | None = None
    waivers: WaiverRules | None = None
    transactions: TransactionRules | None = None

    @model_validator(mode="after")
    def validate_settings(self) -> Self:
        if self.scoring_format == "points" and self.categories:
            raise ValueError("Points leagues cannot have category scoring")
        if self.scoring_format in ("categories", "rotisserie") and self.scoring_weights:
            raise ValueError("Category leagues cannot have points weights")
        if self.categories is not None:
            keys = [category.key for category in self.categories]
            if len(keys) != len(set(keys)):
                raise ValueError("Scoring categories must be unique")
        if self.roster_slots is not None:
            keys = [(slot.kind, slot.slot) for slot in self.roster_slots]
            if len(keys) != len(set(keys)):
                raise ValueError("Roster slots must be unique by kind and label")
        # PostgreSQL JSON and provider payloads require finite JSON numbers,
        # including inside platform-specific rule details.
        json.dumps(self.model_dump(mode="python"), allow_nan=False)
        return self

    def validate_sport(self, sport: Sport) -> None:
        if sport == Sport.NFL and (
            self.scoring_format in ("categories", "rotisserie") or self.categories
        ):
            raise ValueError("NFL league scoring must use points")

    def missing_settings(self) -> list[str]:
        missing = []
        if self.league_size is None:
            missing.append("league_size")
        if self.scoring_format is None:
            missing.append("scoring_format")
        elif self.scoring_format == "points":
            if not self.scoring_weights:
                missing.append("scoring_weights")
            else:
                missing.extend(
                    f"scoring_weights.{key}"
                    for key, value in sorted(self.scoring_weights.items())
                    if value is None
                )
        elif not self.categories:
            missing.append("categories")
        elif any(category.direction is None for category in self.categories):
            missing.append("categories.direction")
        if self.scoring_modifiers is None:
            missing.append("scoring_modifiers")
        elif any(
            modifier.rule == "espn:points_overrides"
            and modifier.parameters.get("points_overrides") is None
            for modifier in self.scoring_modifiers
        ):
            missing.append("scoring_modifiers.points_overrides")
        if not self.roster_slots or not any(slot.kind == "starter" for slot in self.roster_slots):
            missing.append("roster_slots")
        elif any(slot.eligible_positions is None for slot in self.roster_slots):
            missing.append("roster_slots.eligible_positions")
        for field in ("lineup_locks", "waivers"):
            rules = getattr(self, field)
            if rules is None or rules.mode is None:
                missing.append(field + ".mode")
            if rules is None or rules.details is None:
                missing.append(field + ".details")
        for field in ("weekly_add_limit", "season_add_limit", "details"):
            if self.transactions is None or getattr(self.transactions, field) is None:
                missing.append("transactions." + field)
        return missing


class AccountCreate(Input):
    platform: Platform
    external_account_id: ExternalID
    display_name: Label | None = None


class AccountRead(AccountCreate):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    created_at: datetime


class LeagueCreate(Input):
    platform: Platform
    sport: Sport
    external_league_id: ExternalID
    season: Season
    name: Label | None = None
    settings: LeagueSettings = Field(default_factory=LeagueSettings)

    @model_validator(mode="after")
    def validate_sport_settings(self) -> Self:
        self.settings.validate_sport(self.sport)
        return self


class SettingsVersionRead(BaseModel):
    id: UUID
    league_season_id: UUID
    version: int
    settings: LeagueSettings
    created_at: datetime
    configuration_complete: bool
    missing_settings: list[str]


class LeagueRead(BaseModel):
    id: UUID
    platform: Platform
    sport: Sport
    external_league_id: str
    season: int
    name: str | None
    created_at: datetime
    current_settings: SettingsVersionRead


class ManagedTeamCreate(Input):
    account_id: UUID
    league_season_id: UUID
    external_team_id: ExternalID
    name: Label | None = None


class TeamRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    league_season_id: UUID
    external_team_id: str
    name: str | None
    created_at: datetime


class ManagedTeamRead(BaseModel):
    id: UUID
    created_at: datetime
    account: AccountRead
    team: TeamRead
    league: LeagueRead


class Page[Item](BaseModel):
    items: list[Item]
    total: int
    limit: int
    offset: int
