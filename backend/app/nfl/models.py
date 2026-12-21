from datetime import date
from uuid import UUID

from sqlalchemy import JSON, ForeignKey, Index, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base


class NflAthlete(Base):
    __tablename__ = "nfl_athletes"

    gsis_id: Mapped[str] = mapped_column(String(100), primary_key=True)
    identity_id: Mapped[UUID] = mapped_column(ForeignKey("provider_identities.id"), unique=True)
    name: Mapped[str] = mapped_column(String(150))


class NflGame(Base):
    __tablename__ = "nfl_games"

    game_id: Mapped[str] = mapped_column(String(100), primary_key=True)
    season: Mapped[int] = mapped_column(index=True)
    season_type: Mapped[str] = mapped_column(String(4))
    week: Mapped[int]
    gameday: Mapped[date]
    home_team: Mapped[str] = mapped_column(String(10))
    away_team: Mapped[str] = mapped_column(String(10))
    home_score: Mapped[int | None]
    away_score: Mapped[int | None]


class NflLog(Base):
    __tablename__ = "nfl_logs"
    __table_args__ = (
        UniqueConstraint("gsis_id", "season", "season_type", "week", name="uq_nfl_week"),
        Index("ix_nfl_logs_season_type", "season", "season_type"),
    )

    gsis_id: Mapped[str] = mapped_column(ForeignKey("nfl_athletes.gsis_id"), primary_key=True)
    game_id: Mapped[str] = mapped_column(ForeignKey("nfl_games.game_id"), primary_key=True)
    season: Mapped[int]
    season_type: Mapped[str] = mapped_column(String(4))
    week: Mapped[int]
    team: Mapped[str] = mapped_column(String(10))
    opponent: Mapped[str] = mapped_column(String(10))
    position: Mapped[str] = mapped_column(String(10))
    stats: Mapped[dict] = mapped_column(JSON)


class NflTeamOpportunity(Base):
    """Team box-score counts from the same refresh as the player observations."""

    __tablename__ = "nfl_team_opportunities"

    team: Mapped[str] = mapped_column(String(10), primary_key=True)
    game_id: Mapped[str] = mapped_column(ForeignKey("nfl_games.game_id"), primary_key=True)
    season: Mapped[int] = mapped_column(index=True)
    attempts: Mapped[int | None]
    carries: Mapped[int | None]
    targets: Mapped[int | None]
    import_run_id: Mapped[UUID] = mapped_column(ForeignKey("import_runs.id"))


class DefenseUnit(Base):
    __tablename__ = "nfl_defenses"

    team: Mapped[str] = mapped_column(String(10), primary_key=True)
    asset_id: Mapped[UUID] = mapped_column(ForeignKey("fantasy_assets.id"), unique=True)
    name: Mapped[str] = mapped_column(String(150))


class DefenseLog(Base):
    __tablename__ = "nfl_defense_logs"
    __table_args__ = (Index("ix_defense_logs_season_type", "season", "season_type"),)

    team: Mapped[str] = mapped_column(ForeignKey("nfl_defenses.team"), primary_key=True)
    game_id: Mapped[str] = mapped_column(ForeignKey("nfl_games.game_id"), primary_key=True)
    season: Mapped[int]
    season_type: Mapped[str] = mapped_column(String(4))
    week: Mapped[int]
    opponent: Mapped[str] = mapped_column(String(10))
    stats: Mapped[dict] = mapped_column(JSON)
