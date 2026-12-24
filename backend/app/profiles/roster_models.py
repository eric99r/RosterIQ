"""Immutable private roster snapshots and import attempts."""

import uuid
from datetime import date, datetime

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    String,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base


class RosterSnapshot(Base):
    __tablename__ = "roster_snapshots"
    __table_args__ = (
        UniqueConstraint("managed_team_id", "fingerprint", name="uq_roster_snapshot_replay"),
        UniqueConstraint(
            "managed_team_id", "source_as_of", "scope", name="uq_roster_snapshot_time"
        ),
        CheckConstraint("scope IN ('team', 'league')", name="roster_scope"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    managed_team_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("managed_teams.id"), index=True)
    settings_version_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("league_settings_versions.id")
    )
    source: Mapped[str] = mapped_column(String(20), server_default="manual")
    scope: Mapped[str] = mapped_column(String(10))
    source_as_of: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    roster_date: Mapped[date | None]
    roster_period: Mapped[int | None]
    fingerprint: Mapped[str] = mapped_column(String(64))
    applied_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class SnapshotTeam(Base):
    __tablename__ = "roster_snapshot_teams"
    __table_args__ = (UniqueConstraint("snapshot_id", "team_id", name="uq_snapshot_team"),)

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    snapshot_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("roster_snapshots.id"))
    team_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("fantasy_teams.id"))
    waiver_state: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    imported_name: Mapped[str | None] = mapped_column(String(150))


class RosterEntry(Base):
    __tablename__ = "roster_entries"
    __table_args__ = (
        UniqueConstraint("snapshot_team_id", "provider_player_id", name="uq_roster_entry_identity"),
        UniqueConstraint(
            "snapshot_team_id", "slot_kind", "slot", "slot_index", name="uq_roster_entry_slot"
        ),
        CheckConstraint("slot_index > 0", name="positive_slot_index"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    snapshot_team_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("roster_snapshot_teams.id"))
    identity_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("provider_identities.id"))
    asset_id_at_import: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("fantasy_assets.id"))
    provider: Mapped[str] = mapped_column(String(50))
    asset_type: Mapped[str] = mapped_column(String(20))
    provider_player_id: Mapped[str] = mapped_column(String(100))
    imported_name: Mapped[str] = mapped_column(String(150))
    slot: Mapped[str] = mapped_column(String(100))
    slot_kind: Mapped[str] = mapped_column(String(10))
    slot_index: Mapped[int]
    eligible_positions: Mapped[list | None] = mapped_column(JSON, nullable=True)
    status: Mapped[str | None] = mapped_column(String(100))


class RosterImportAttempt(Base):
    __tablename__ = "roster_import_attempts"
    __table_args__ = (
        CheckConstraint("status IN ('succeeded', 'failed')", name="roster_import_status"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    managed_team_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("managed_teams.id"), index=True)
    snapshot_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("roster_snapshots.id"))
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    ended_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    source: Mapped[str] = mapped_column(String(20), server_default="manual")
    status: Mapped[str] = mapped_column(String(12))
    replayed: Mapped[bool] = mapped_column(Boolean, default=False)
    error_summary: Mapped[str | None] = mapped_column(String(150))
