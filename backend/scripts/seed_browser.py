"""Synthetic populated browser fixture; use only the isolated E2E database."""

from datetime import UTC, date, datetime

from sqlalchemy import func, select

from app.core.config import get_settings
from app.db import build_engine, build_session_factory
from app.identities.models import AssetType, ProviderIdentity
from app.identities.schemas import IdentityInput, SourceIdentity
from app.identities.service import create_asset_for_identity, resolve_identity
from app.imports.models import ImportRun, RunStatus
from app.nba.models import NbaAthlete, NbaGame, NbaLog, NbaPosition
from app.nba.provider import METRICS as NBA_METRICS
from app.nfl.defense_provider import METRICS as DEFENSE_METRICS
from app.nfl.defense_provider import TEAMS, UNAVAILABLE
from app.nfl.models import DefenseLog, DefenseUnit, NflAthlete, NflGame, NflLog, NflTeamOpportunity
from app.nfl.provider import METRICS as NFL_METRICS
from app.players.discovery import populate_nba_catalog
from app.players.models import Sport
from app.providers.sleeper import import_catalog


def run_record(session, source, dataset):
    now = datetime.now(UTC)
    run = ImportRun(
        source=source,
        dataset=dataset,
        scope="2026",
        status=RunStatus.SUCCEEDED,
        started_at=now,
        ended_at=now,
        fetched_at=now,
        fetch_mode="fixture",
    )
    session.add(run)
    session.flush()
    return run.id


def seed(session):
    if session.scalar(select(func.count()).select_from(ProviderIdentity)):
        raise RuntimeError("Browser fixture expects an empty database")
    import_catalog(
        session,
        {
            "123": {
                "player_id": "123",
                "full_name": "Sample Quarterback",
                "position": "QB",
                "team": "KC",
            }
        },
        commit=False,
    )
    nfl_id = resolve_identity(
        session,
        IdentityInput(
            provider="nflverse:gsis",
            sport=Sport.NFL,
            provider_player_id="00-0000001",
            source_name="Sample Quarterback",
            provenance="synthetic fixture",
        ),
        trusted_references=(
            SourceIdentity(provider="sleeper:nfl", sport=Sport.NFL, provider_player_id="123"),
        ),
    )
    session.add(
        NflAthlete(
            gsis_id=nfl_id.provider_player_id, identity_id=nfl_id.id, name=nfl_id.source_name
        )
    )
    nfl_run = run_record(session, "nflverse", "weekly_stats")
    run_record(session, "nflverse", "team_defense_stats")
    run_record(session, "sportsdataverse", "nba_player_boxscores")
    for team in sorted(TEAMS):
        source = resolve_identity(
            session,
            IdentityInput(
                provider="sleeper:nfl",
                sport=Sport.NFL,
                provider_player_id=team,
                source_name=team + " D/ST",
                asset_type=AssetType.TEAM_DEFENSE,
                provenance="synthetic fixture",
            ),
        )
        asset = create_asset_for_identity(session, source.id, reason="fixture")
        session.add(DefenseUnit(team=team, asset_id=asset.asset_id, name=team + " D/ST"))
    session.flush()
    teams = sorted(TEAMS)
    for week in range(1, 9):
        for pair in range(0, len(teams), 2):
            home, away = teams[pair : pair + 2]
            game = NflGame(
                game_id=f"fixture-{week}-{home}",
                season=2026,
                season_type="REG",
                week=week,
                gameday=date(2026, 9, week * 3),
                home_team=home,
                away_team=away,
                home_score=21,
                away_score=17,
            )
            session.add(game)
            session.flush()
            for team, opponent in [(home, away), (away, home)]:
                session.add(
                    DefenseLog(
                        team=team,
                        game_id=game.game_id,
                        season=2026,
                        season_type="REG",
                        week=week,
                        opponent=opponent,
                        stats={**dict.fromkeys(DEFENSE_METRICS, 1), **dict.fromkeys(UNAVAILABLE)},
                    )
                )
                session.add(
                    NflTeamOpportunity(
                        team=team,
                        game_id=game.game_id,
                        season=2026,
                        attempts=35,
                        carries=25,
                        targets=30,
                        import_run_id=nfl_run,
                    )
                )
                if team == "KC":
                    session.add(
                        NflLog(
                            gsis_id=nfl_id.provider_player_id,
                            game_id=game.game_id,
                            season=2026,
                            season_type="REG",
                            week=week,
                            team=team,
                            opponent=opponent,
                            position="QB",
                            stats={
                                **dict.fromkeys(NFL_METRICS, 0),
                                "attempts": 30,
                                "completions": 20,
                                "passing_yards": 220 + week,
                                "passing_tds": 2,
                                "fantasy_points_ppr": 20 + week,
                            },
                        )
                    )
    for player, name, position in [("101", "Sample Guard", "PG"), ("102", "Sample Forward", "PF")]:
        identity = resolve_identity(
            session,
            IdentityInput(
                provider="espn:nba",
                sport=Sport.NBA,
                provider_player_id=player,
                source_name=name,
                provenance="synthetic fixture",
            ),
        )
        session.add(NbaAthlete(espn_id=player, identity_id=identity.id, name=name))
        session.flush()
        session.add(
            NbaPosition(
                espn_id=player, season=2026, positions=position, fetched_at=datetime.now(UTC)
            )
        )
        for day in range(1, 9):
            game_id = f"nba-fixture-{day}"
            if session.get(NbaGame, game_id) is None:
                session.add(
                    NbaGame(
                        game_id=game_id,
                        season=2026,
                        season_type="REG",
                        gameday=date(2026, 11, day),
                        home_team="BOS",
                        away_team="NY",
                        status="final",
                        source_status="STATUS_FINAL",
                    )
                )
            session.add(
                NbaLog(
                    espn_id=player,
                    game_id=game_id,
                    season=2026,
                    season_type="REG",
                    gameday=date(2026, 11, day),
                    team="BOS",
                    opponent="NY",
                    position=position,
                    did_not_play=False,
                    starter=True,
                    stats={
                        **dict.fromkeys(NBA_METRICS, 0),
                        "minutes": 30,
                        "points": 15 + day + int(player) % 2,
                        "field_goals_made": 6,
                        "field_goals_attempted": 12,
                        "rebounds": 5,
                        "assists": 4,
                    },
                )
            )
        session.flush()
    populate_nba_catalog(session)


def main():
    engine = build_engine(get_settings().database_url)
    try:
        with build_session_factory(engine).begin() as session:
            seed(session)
    finally:
        engine.dispose()


if __name__ == "__main__":
    main()
