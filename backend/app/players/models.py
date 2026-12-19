import enum
import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import JSON, DateTime, Enum, Index, String, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base


class Sport(enum.StrEnum):
    NFL = "NFL"
    NBA = "NBA"


class Player(Base):
    __tablename__ = "players"
    __table_args__ = (
        UniqueConstraint(
            "provider", "sport", "provider_player_id", name="uq_players_provider_identity"
        ),
        Index("ix_players_sport_id", "sport", "id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    provider: Mapped[str] = mapped_column(String(50))
    provider_player_id: Mapped[str] = mapped_column(String(100))
    name: Mapped[str] = mapped_column(String(150))
    sport: Mapped[Sport] = mapped_column(
        Enum(Sport, native_enum=False, create_constraint=True, name="sport")
    )
    team: Mapped[str | None] = mapped_column(String(50))
    position: Mapped[str | None] = mapped_column(String(30))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    roster_team: Mapped[str | None] = mapped_column(String(50))
    provider_status: Mapped[str | None] = mapped_column(String(100))
    provider_active: Mapped[bool | None]
    roster_observed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    roster_fetched_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    roster_present: Mapped[bool | None]
    nflverse_roster: Mapped[dict | None] = mapped_column(JSON)

    @property
    def roster_status(self) -> str:
        supplemental = self.nflverse_roster or {}
        code = supplemental.get("status")
        if supplemental.get("conflict") or (
            self.roster_present and self.roster_team and code in ("RET", "UFA")
        ):
            return "conflicting"
        if code in ("RET", "UFA") and supplemental.get("fetched_at"):
            return {"RET": "retired", "UFA": "free_agent"}[code]
        if self.roster_present is None:
            return "unknown"
        if not self.roster_present:
            return "missing_from_source"
        raw = (self.provider_status or "").strip().casefold()
        if raw in ("retired", "free agent") and self.roster_team:
            return "conflicting"
        if raw == "active" and self.provider_active is False:
            return "conflicting"
        if raw == "inactive" and self.provider_active is True:
            return "conflicting"
        if raw in ("retired", "free agent") and self.roster_fetched_at:
            return raw.replace(" ", "_")
        if not self.roster_team:
            return "team_not_provided"
        return "team_reported"

    @property
    def roster_freshness(self) -> str:
        if self.roster_status in ("retired", "free_agent") and self.nflverse_roster:
            fetched_at = self.nflverse_roster.get("fetched_at")
            if fetched_at:
                age = datetime.now(UTC) - datetime.fromisoformat(fetched_at)
                return (
                    "unknown"
                    if age < timedelta(0)
                    else ("stale" if age > timedelta(days=1) else "fresh")
                )
        if not self.roster_fetched_at:
            return "unknown"
        fetched = self.roster_fetched_at
        if fetched.tzinfo is None:
            fetched = fetched.replace(tzinfo=UTC)
        age = datetime.now(UTC) - fetched
        if age < timedelta(0):
            return "unknown"
        return "stale" if age > timedelta(days=1) else "fresh"
