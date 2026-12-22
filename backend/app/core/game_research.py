"""Shared read filters and explicit schedule/participation semantics."""

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Annotated, Literal

from fastapi import Depends, Query
from sqlalchemy import or_, select

from app.nba.models import NbaGame, NbaLog
from app.nfl.models import NflGame, NflLog

GameStatus = Literal[
    "final", "scheduled", "in_progress", "postponed", "cancelled", "unknown", "result_available"
]
Participation = Literal["played", "dnp", "unknown", "recorded"]


@dataclass(frozen=True)
class LogFilters:
    opponent: str = ""
    game_status: str | None = None
    participation: str | None = None
    limit: int = 20
    offset: int = 0
    game_ids: tuple[str, ...] = ()


def log_filters(
    opponent: Annotated[str, Query(max_length=10)] = "",
    game_status: GameStatus | None = None,
    participation: Participation | None = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
    game_id: Annotated[
        list[Annotated[str, Query(max_length=100)]] | None, Query(max_length=60)
    ] = None,
):
    return LogFilters(
        opponent.strip().upper(), game_status, participation, limit, offset, tuple(game_id or ())
    )


Filters = Annotated[LogFilters, Depends(log_filters)]


def nfl_status(game):
    # Scores do not prove whether an upstream game is final, live or corrected.
    return (
        "result_available"
        if game.home_score is not None and game.away_score is not None
        else "unknown"
    )


def bye_week(weeks):
    # Supported NFL seasons schedule 17 distinct regular-season games over 18 weeks.
    calendar = set(range(1, 19))
    if len(weeks) == len(set(weeks)) == 17 and set(weeks) <= calendar:
        return (calendar - set(weeks)).pop()
    return None


def nba_participation(log):
    return (
        "dnp" if log.did_not_play is True else "played" if log.did_not_play is False else "unknown"
    )


def matches(log, status, participation, filters):
    return (
        (not filters.opponent or log.opponent == filters.opponent)
        and (filters.game_status is None or status == filters.game_status)
        and (filters.participation is None or participation == filters.participation)
        and (not filters.game_ids or log.game_id in filters.game_ids)
    )


def fixture_context(games, sport, as_of):
    future = sorted(
        (game for game in games if game.gameday >= as_of),
        key=lambda game: (game.gameday, game.game_id),
    )
    result = {"as_of": as_of, "coverage": "recorded_schedule" if games else "unavailable"}
    if sport == "NBA":
        for days in (7, 14):
            window = [game for game in future if game.gameday < as_of + timedelta(days=days)]
            result[f"scheduled_next_{days}_days"] = (
                sum(game.status == "scheduled" for game in window)
                if games and not any(game.status == "unknown" for game in window)
                else None
            )
    else:
        next_game = future[0] if future else None
        result["next_recorded_fixture"] = (
            {
                "game_id": next_game.game_id,
                "gameday": next_game.gameday,
                "home_team": next_game.home_team,
                "away_team": next_game.away_team,
                "status": nfl_status(next_game),
            }
            if next_game
            else None
        )
    return result


def schedule_context(
    session, sport, player, season, kind, date_from=None, date_to=None, limit=10, offset=0
):
    """Team context only, never an inferred roster or a manufactured player log."""
    if sport == "NBA":
        latest = session.scalar(
            select(NbaLog)
            .where(NbaLog.espn_id == player, NbaLog.season == season)
            .order_by(NbaLog.gameday.desc(), NbaLog.game_id.desc())
            .limit(1)
        )
        model = NbaGame
    else:
        latest = session.scalar(
            select(NflLog)
            .join(NflGame)
            .where(NflLog.gsis_id == player, NflLog.season == season)
            .order_by(NflGame.gameday.desc(), NflLog.game_id.desc())
            .limit(1)
        )
        model = NflGame
    team = latest.team if latest else None
    codes = ["LA", "LAR"] if sport == "NFL" and team in ("LA", "LAR") else [team]
    games = (
        session.scalars(
            select(model)
            .where(
                model.season == season,
                model.season_type == kind,
                or_(model.home_team.in_(codes), model.away_team.in_(codes)),
            )
            .order_by(model.gameday, model.game_id)
        ).all()
        if team
        else []
    )
    eligible = [
        game
        for game in games
        if (date_from is None or game.gameday >= date_from)
        and (date_to is None or game.gameday <= date_to)
    ]
    team_bye = None
    if sport == "NFL" and team:
        weeks = session.scalars(
            select(NflGame.week).where(
                NflGame.season == season,
                NflGame.season_type == "REG",
                or_(NflGame.home_team.in_(codes), NflGame.away_team.in_(codes)),
            )
        ).all()
        team_bye = bye_week(weeks)
    return {
        "team": team,
        "team_basis": "last observed team in selected season; not verified current roster",
        "total": len(eligible),
        "limit": limit,
        "offset": offset,
        "coverage": "recorded_schedule" if games else "unavailable",
        "upcoming": fixture_context(games, sport, date_from or datetime.now(UTC).date()),
        "regular_season_bye": team_bye,
        "bye_status": "derived from complete last-observed team schedule"
        if team_bye
        else "unverified; an absent fixture is not proof of a bye",
        "read_at": datetime.now(UTC),
        "items": [
            {
                "game_id": game.game_id,
                "gameday": game.gameday,
                "home_team": game.home_team,
                "away_team": game.away_team,
                "status": game.status if sport == "NBA" else nfl_status(game),
            }
            for game in eligible[offset : offset + limit]
        ],
    }
