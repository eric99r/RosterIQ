from datetime import UTC, date, datetime, timedelta

import pytest

from app.db import get_session
from app.identities.models import AssetType
from app.identities.schemas import IdentityInput
from app.identities.service import create_asset_for_identity, resolve_identity
from app.nba.models import NbaAthlete, NbaLog
from app.nfl.models import NflAthlete, NflGame, NflLog
from app.players.models import Sport
from app.profiles import roster_service
from app.profiles.historical import rules as scoring
from app.profiles.roster_schemas import RosterImport
from app.profiles.schemas import LeagueSettings

ROOT = "/api/v1/profiles"
GAME = {"game_id": "one", "gameday": date(2026, 9, 10), "week": 1, "opponent": "KC"}


def test_imported_native_rules_and_unsupported_override():
    settings = LeagueSettings(
        scoring_format="points",
        scoring_weights={
            "espn:3": 0.04,
            "espn:17": 3,
            "espn:18": 5,
            "espn:20": -2,
            "espn:53": 1,
            "espn:89": 5,
        },
        scoring_modifiers=[],
    )
    rows = [
        (GAME, {"passing_yards": 399, "passing_interceptions": 1, "receptions": 2}),
        (
            {**GAME, "game_id": "two"},
            {"passing_yards": 400, "passing_interceptions": 0, "receptions": 0},
        ),
    ]
    result = scoring.points_result(rows, settings, Sport.NFL, AssetType.ATHLETE, "espn")
    assert [game["points"] for game in result["games"]] == pytest.approx([18.96, 21])
    settings.scoring_modifiers = LeagueSettings(
        scoring_modifiers=[
            {
                "rule": "espn:points_overrides",
                "parameters": {"stat_id": "53", "points_overrides": {"0": 2}},
            }
        ]
    ).scoring_modifiers
    blocked = scoring.points_result(rows, settings, Sport.NFL, AssetType.ATHLETE, "espn")
    assert blocked["points_total"] is None
    assert blocked["games"][0]["contributions"]
    assert blocked["issues"] == ["Unsupported scoring modifier espn:points_overrides"]


def test_sleeper_defense_rules_use_only_verified_defense_observations():
    settings = LeagueSettings(
        scoring_format="points",
        scoring_weights={"rec": 1, "int": 2, "sack": 1},
        scoring_modifiers=[],
    )
    rows = [(GAME, {"interceptions": 2, "sacks": 3})]
    result = scoring.points_result(rows, settings, Sport.NFL, AssetType.TEAM_DEFENSE, "sleeper")
    assert result["points_total"] == 7
    settings.scoring_weights["pts_allow_0"] = 10
    blocked = scoring.points_result(rows, settings, Sport.NFL, AssetType.TEAM_DEFENSE, "sleeper")
    assert blocked["points_total"] is None
    assert blocked["issues"] == ["Unsupported points rule pts_allow_0"]


def test_yahoo_nba_points_and_explicit_zero_weights():
    settings = LeagueSettings(
        scoring_format="points",
        scoring_weights={
            "yahoo:12 (PTS)": 1,
            "yahoo:16 (AST)": 1.5,
            "yahoo:19 (TO)": -1,
            "yahoo:15": 0,
        },
        scoring_modifiers=[],
    )
    rows = [(GAME, {"points": 24, "assists": 6, "turnovers": 2})]
    result = scoring.points_result(rows, settings, Sport.NBA, AssetType.ATHLETE, "yahoo")
    assert result["points_total"] == 31
    settings.scoring_weights = {"yahoo:12": 0}
    assert (
        scoring.points_result(rows, settings, Sport.NBA, AssetType.ATHLETE, "yahoo")["points_total"]
        == 0
    )
    settings.scoring_modifiers = None
    assert (
        scoring.points_result(rows, settings, Sport.NBA, AssetType.ATHLETE, "yahoo")["points_total"]
        is None
    )


def snapshot(session, sport, settings, when, season=2026, source="manual"):
    platform = "yahoo" if sport == Sport.NBA else "sleeper"
    data = RosterImport.model_validate(
        {
            "schema_version": 1,
            "scope": "team",
            "complete": True,
            "source_as_of": datetime.now(UTC) - timedelta(days=10 - when),
            "account": {"platform": platform, "external_account_id": "example"},
            "league": {
                "platform": platform,
                "sport": sport,
                "external_league_id": "example",
                "season": season,
                "settings": settings,
            },
            "managed_external_team_id": "one",
            "teams": [{"external_team_id": "one", "entries": []}],
        }
    )
    return roster_service.apply_snapshot(session, data, source)


def linked(session, sport, provider, key):
    identity = resolve_identity(
        session,
        IdentityInput(
            provider=provider,
            sport=sport,
            provider_player_id=key,
            source_name="Example player",
            provenance="synthetic public evidence",
        ),
    )
    return create_asset_for_identity(session, identity.id, reason="Test identity")


def scoring_path(managed_id):
    return f"{ROOT}/managed-teams/{managed_id}/historical-scoring"


def test_saved_nfl_versions_corrections_and_season_isolation(client):
    session_factory = client.app.dependency_overrides[get_session]
    with next(session_factory()) as session:
        player = linked(session, Sport.NFL, "nflverse:gsis", "sample")
        session.add(NflAthlete(gsis_id="sample", identity_id=player.id, name="Example player"))
        asset_id = str(player.asset_id)
        for season in (2025, 2026):
            session.add(
                NflGame(
                    game_id=str(season),
                    season=season,
                    season_type="REG",
                    week=1,
                    gameday=date(season, 9, 10),
                    home_team="DEN",
                    away_team="KC",
                    home_score=20,
                    away_score=21,
                )
            )
        session.flush()
        for season in (2025, 2026):
            session.add(
                NflLog(
                    gsis_id="sample",
                    game_id=str(season),
                    season=season,
                    season_type="REG",
                    week=1,
                    team="DEN",
                    opponent="KC",
                    position="RB",
                    stats={"receptions": 5, "rushing_yards": 100},
                )
            )
        session.commit()
        settings = {
            "scoring_format": "points",
            "scoring_weights": {"receptions": 0, "rushing_yards": 0.1},
            "scoring_modifiers": [
                {
                    "rule": "stat_threshold_bonus",
                    "parameters": {"stat": "rushing_yards", "minimum": 100, "points": 3},
                }
            ],
        }
        first = snapshot(session, Sport.NFL, settings, 1)
        settings["scoring_weights"]["receptions"] = 1
        latest = snapshot(session, Sport.NFL, settings, 2)
        previous_season = snapshot(session, Sport.NFL, settings, 3, season=2025)
    url = scoring_path(latest.managed_team_id)
    v1 = client.get(url, params={"asset_id": asset_id, "snapshot_id": str(first.snapshot_id)})
    v2 = client.get(url, params={"asset_id": asset_id})
    assert v1.status_code == v2.status_code == 200, (v1.text, v2.text)
    assert v1.json()["points_total"] == 13
    assert v2.json()["points_total"] == 18
    assert v2.json()["settings_version"] == 2
    assert v2.json()["games_observed"] == 1
    assert (
        client.get(
            url, params={"asset_id": asset_id, "snapshot_id": str(previous_season.snapshot_id)}
        ).status_code
        == 404
    )
    last_year = client.get(
        scoring_path(previous_season.managed_team_id), params={"asset_id": asset_id}
    ).json()
    assert last_year["season"] == 2025
    assert last_year["games"][0]["game_id"] == "2025"
    with next(session_factory()) as session:
        session.get(NflLog, ("sample", "2026")).stats = {"receptions": 5, "rushing_yards": 99}
        session.commit()
    correction = client.get(url, params={"asset_id": asset_id}).json()
    assert correction["settings_version_id"] == v2.json()["settings_version_id"]
    assert correction["points_total"] == pytest.approx(14.9)
    with next(session_factory()) as session:
        session.get(NflLog, ("sample", "2026")).stats = {"receptions": 0}
        session.commit()
    incomplete = client.get(url, params={"asset_id": asset_id}).json()
    assert incomplete["status"] == "incomplete"
    assert incomplete["points_total"] is None
    assert incomplete["games"][0]["missing_stats"] == ["rushing_yards"]
    assert incomplete["games"][0]["contributions"][0]["points"] == 0


def test_nba_categories_use_combined_attempts_and_exclude_dnp(client):
    with next(client.app.dependency_overrides[get_session]()) as session:
        player = linked(session, Sport.NBA, "espn:nba", "sample")
        asset_id = str(player.asset_id)
        session.add(NbaAthlete(espn_id="sample", identity_id=player.id, name="Example player"))
        session.flush()
        for n, dnp, made, attempts in ((1, False, 1, 1), (2, False, 3, 9), (3, True, 0, 0)):
            session.add(
                NbaLog(
                    espn_id="sample",
                    game_id=str(n),
                    season=2026,
                    season_type="REG",
                    gameday=date(2026, 11, n),
                    team="CHI",
                    opponent="BOS",
                    position="PG",
                    did_not_play=dnp,
                    starter=not dnp,
                    stats={
                        "field_goals_made": made,
                        "field_goals_attempted": attempts,
                        "turnovers": 2,
                    },
                )
            )
        session.commit()
        result = snapshot(
            session,
            Sport.NBA,
            {
                "scoring_format": "categories",
                "categories": [
                    {"key": "yahoo:5 (FG%)", "direction": "higher"},
                    {"key": "yahoo:19 (TO)", "direction": "lower"},
                ],
                "scoring_modifiers": [],
            },
            1,
            source="yahoo",
        )
    response = client.get(scoring_path(result.managed_team_id), params={"asset_id": asset_id})
    assert response.status_code == 200, response.text
    data = response.json()
    assert data["status"] == "available"
    assert data["games_observed"] == 2
    assert data["nba_games_excluded"] == 1
    assert [item["value"] for item in data["categories"]] == [40, 4]
    assert data["categories"][0]["denominator"] == 10
    assert data["categories"][1]["direction"] == "lower"
    assert data["points_total"] is None
    filtered = client.get(
        scoring_path(result.managed_team_id),
        params={
            "asset_id": asset_id,
            "date_from": "2026-11-02",
            "date_to": "2026-11-02",
        },
    ).json()
    assert filtered["games_observed"] == 1
    assert filtered["categories"][0]["value"] == pytest.approx(100 / 3)
