from datetime import date, datetime
from uuid import UUID

from sqlalchemy import JSON, DateTime, ForeignKey, Index, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base


class NbaAthlete(Base):
    __tablename__ = "nba_athletes"

    espn_id: Mapped[str] = mapped_column(String(100), primary_key=True)
    identity_id: Mapped[UUID] = mapped_column(ForeignKey("provider_identities.id"), unique=True)
    name: Mapped[str] = mapped_column(String(150))


class NbaLog(Base):
    __tablename__ = "nba_logs"
    __table_args__ = (Index("ix_nba_logs_season_type", "season", "season_type"),)

    espn_id: Mapped[str] = mapped_column(ForeignKey("nba_athletes.espn_id"), primary_key=True)
    game_id: Mapped[str] = mapped_column(String(100), primary_key=True)
    season: Mapped[int]
    season_type: Mapped[str] = mapped_column(String(4))
    gameday: Mapped[date]
    team: Mapped[str] = mapped_column(String(10))
    opponent: Mapped[str] = mapped_column(String(10))
    position: Mapped[str] = mapped_column(String(10))
    did_not_play: Mapped[bool | None]
    starter: Mapped[bool | None]
    reason: Mapped[str | None] = mapped_column(String(250))
    stats: Mapped[dict] = mapped_column(JSON)


class NbaGame(Base):
    __tablename__ = "nba_games"

    game_id: Mapped[str] = mapped_column(String(100), primary_key=True)
    season: Mapped[int] = mapped_column(index=True)
    season_type: Mapped[str] = mapped_column(String(4))
    gameday: Mapped[date]
    starts_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    home_team: Mapped[str] = mapped_column(String(10))
    away_team: Mapped[str] = mapped_column(String(10))
    status: Mapped[str] = mapped_column(String(20))
    source_status: Mapped[str] = mapped_column(String(100))


class NbaPosition(Base):
    __tablename__ = "nba_positions"

    espn_id: Mapped[str] = mapped_column(ForeignKey("nba_athletes.espn_id"), primary_key=True)
    season: Mapped[int] = mapped_column(primary_key=True)
    positions: Mapped[str] = mapped_column(String(20))
    fetched_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
