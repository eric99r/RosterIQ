import enum
import uuid
from datetime import datetime

from sqlalchemy import (
    JSON,
    CheckConstraint,
    DateTime,
    Enum,
    ForeignKey,
    String,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base
from app.players.models import Sport


class Platform(enum.StrEnum):
    YAHOO = "yahoo"
    ESPN = "espn"
    SLEEPER = "sleeper"


def platform_type():
    return Enum(Platform, native_enum=False, create_constraint=True, name="platform")


class PlatformAccount(Base):
    __tablename__ = "platform_accounts"
    __table_args__ = (
        UniqueConstraint("platform", "external_account_id", name="uq_platform_account"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    platform: Mapped[Platform] = mapped_column(platform_type())
    external_account_id: Mapped[str] = mapped_column(String(150))
    display_name: Mapped[str | None] = mapped_column(String(150))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class LeagueSeason(Base):
    __tablename__ = "league_seasons"
    __table_args__ = (
        UniqueConstraint(
            "platform", "sport", "external_league_id", "season", name="uq_league_season"
        ),
        CheckConstraint("season >= 1900 AND season <= 2100", name="season_range"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    platform: Mapped[Platform] = mapped_column(platform_type())
    sport: Mapped[Sport] = mapped_column(
        Enum(Sport, native_enum=False, create_constraint=True, name="sport")
    )
    external_league_id: Mapped[str] = mapped_column(String(150))
    season: Mapped[int]
    name: Mapped[str | None] = mapped_column(String(150))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class LeagueSettingsVersion(Base):
    __tablename__ = "league_settings_versions"
    __table_args__ = (
        UniqueConstraint("league_season_id", "version", name="uq_league_settings_version"),
        CheckConstraint("version > 0", name="positive_version"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    league_season_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("league_seasons.id"))
    version: Mapped[int]
    settings: Mapped[dict] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class FantasyTeam(Base):
    __tablename__ = "fantasy_teams"
    __table_args__ = (
        UniqueConstraint("league_season_id", "external_team_id", name="uq_fantasy_team"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    league_season_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("league_seasons.id"))
    external_team_id: Mapped[str] = mapped_column(String(150))
    name: Mapped[str | None] = mapped_column(String(150))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class ManagedTeam(Base):
    __tablename__ = "managed_teams"
    __table_args__ = (UniqueConstraint("account_id", "team_id", name="uq_managed_team"),)

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    account_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("platform_accounts.id"))
    team_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("fantasy_teams.id"), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
