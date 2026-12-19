import json
from contextlib import contextmanager
from datetime import date, timedelta
from pathlib import Path
from uuid import uuid4

import pytest

from app.db import get_session
from app.identities.models import AssetType, FantasyAsset
from app.identities.schemas import IdentityInput
from app.identities.service import resolve_identity
from app.nba.models import NbaAthlete, NbaLog
from app.nfl.models import DefenseLog, DefenseUnit, NflAthlete, NflGame, NflLog
from app.players.models import Sport
from app.trends.calculation import Observation, Policy, calculate

EXAMPLES = json.loads((Path(__file__).parent / "fixtures/trends.json").read_text())["examples"]


def observations(example):
    return [
        Observation(
            str(i),
            date(2026, 11, 1) + timedelta(days=i),
            {"minutes": minutes, "points": points},
            "G",
            "BOS",
        )
        for i, (minutes, points) in enumerate(zip(example["minutes"], example["points"]))
    ]


@pytest.mark.parametrize("example", EXAMPLES, ids=[e["name"] for e in EXAMPLES])
def test_hand_calculated_examples(example):
    result = calculate(observations(example), "NBA", Policy(3, 3, 3, 3))
    assert result["role"]["label"] == example["role"]
    assert result["production"]["label"] == example["production"]
    assert result["role"]["absolute_delta"] == example["role_delta"]
    assert result["production"]["absolute_delta"] == example["production_delta"]
    assert result["production"]["relative_delta_pct"] == example["production_relative"]
    if example["name"] == "missing_role":
        assert result["role"]["relative_delta_reason"] == "missing_metric"
    if example["name"] == "zero_baseline":
        assert result["production"]["relative_delta_reason"] == "nonpositive_baseline"
    assert result["recent_window"]["game_ids"] == ["5", "4", "3"]
    assert result["baseline_window"]["game_ids"] == ["2", "1", "0"]
    assert result["baseline_window"]["end"] < result["recent_window"]["start"]


def test_dnp_short_samples_and_configurable_minimum():
    rows = observations(EXAMPLES[0])
    rows.append(Observation("dnp", date(2026, 11, 8), {}, "G", "BOS", False))
    rows.append(Observation("unknown", date(2026, 11, 9), {}, "G", "BOS", None))
    result = calculate(rows, "NBA", Policy(3, 5, 3, 5))
    assert result["role"]["label"] == "insufficient_evidence"
    assert result["role"]["reasons"] == ["short_baseline_sample"]
    assert result["excluded_observations"] == {"dnp": 1, "unknown_participation": 1}
    result = calculate(rows, "NBA", Policy(3, 5, 3, 3))
    assert result["role"]["label"] == "steady"
    assert result["baseline_window"]["games"] == 3
    assert result["baseline_window"]["requested_games"] == 5
    assert calculate([], "NBA")["evidence_complete"] is False
    with pytest.raises(ValueError):
        Policy(3, 3, 4, 3)


def test_weighted_shooting_percentage_points_not_relative_growth():
    rows = [
        Observation(
            str(i),
            date(2026, 11, i + 1),
            {
                "minutes": 20,
                "points": 10,
                "field_goals_made": made,
                "field_goals_attempted": attempted,
                "free_throws_made": 0,
                "free_throws_attempted": 0,
            },
            "G",
            "BOS",
        )
        for i, (made, attempted) in enumerate([(5, 10), (1, 1), (0, 9)])
    ]
    result = calculate(rows, "NBA", Policy(2, 1, 2, 1))
    fg = result["shooting_rates"]["field_goal_pct"]
    assert fg["baseline"]["value"] == 50
    assert fg["recent"]["value"] == 10
    assert fg["percentage_point_delta"] == -40
    assert result["shooting_rates"]["free_throw_pct"]["percentage_point_delta"] is None
    assert result["opportunity_share"]["percentage_point_delta"] is None


def test_nfl_opportunity_is_separate_from_ppr_and_position_changes():
    rows = [
        Observation(
            str(i),
            date(2026, 9, 1) + timedelta(days=i * 7),
            {
                "carries": 10 if i < 3 else 15,
                "targets": 2,
                "fantasy_points_ppr": -2 if i < 3 else 0,
            },
            "RB",
            "BUF",
        )
        for i in range(6)
    ]
    result = calculate(rows, "NFL", Policy(3, 3, 3, 3))
    assert result["role"]["recent"]["average"] == 17
    assert result["role"]["baseline"]["average"] == 12
    assert result["role"]["label"] == "rising"
    assert result["production"]["relative_delta_pct"] is None
    rows[0] = Observation("0", rows[0].gameday, rows[0].stats, "WR", "BUF")
    assert (
        "position_changed_between_observations"
        in calculate(rows, "NFL", Policy(3, 3, 3, 3))["role"]["reasons"]
    )
    kicker = Observation("k", date(2026, 9, 1), {"fantasy_points_ppr": 5}, "K", "BUF")
    assert calculate([kicker], "NFL")["role"]["label"] == "insufficient_evidence"


@pytest.fixture
def seeded(client):
    factory = contextmanager(client.app.dependency_overrides[get_session])
    with factory() as session:
        for index, example in enumerate(EXAMPLES[:3]):
            player = f"trend-{index}"
            identity = resolve_identity(
                session,
                IdentityInput(
                    provider="espn:nba",
                    sport=Sport.NBA,
                    provider_player_id=player,
                    source_name=example["name"],
                    provenance="synthetic trend fixture",
                ),
            )
            session.add(NbaAthlete(espn_id=player, identity_id=identity.id, name=example["name"]))
            session.flush()
            for row in observations(example):
                session.add(
                    NbaLog(
                        espn_id=player,
                        game_id=row.game_id,
                        season=2026,
                        season_type="REG",
                        gameday=row.gameday,
                        team="BOS",
                        opponent="NY",
                        position="G",
                        did_not_play=False,
                        starter=True,
                        reason=None,
                        stats=row.stats,
                    )
                )
        identity = resolve_identity(
            session,
            IdentityInput(
                provider="nflverse:gsis",
                sport=Sport.NFL,
                provider_player_id="nfl-trend",
                source_name="Test Receiver",
                provenance="synthetic fixture",
            ),
        )
        session.add(NflAthlete(gsis_id="nfl-trend", identity_id=identity.id, name="Test Receiver"))
        session.flush()
        for i in range(6):
            game = NflGame(
                game_id=f"nfl-{i}",
                season=2026,
                season_type="REG",
                week=i + 1,
                gameday=date(2026, 9, 1) + timedelta(days=i * 7),
                home_team="BUF",
                away_team="KC",
            )
            session.add(game)
            session.flush()
            session.add(
                NflLog(
                    gsis_id="nfl-trend",
                    game_id=game.game_id,
                    season=2026,
                    season_type="REG",
                    week=i + 1,
                    team="BUF",
                    opponent="KC",
                    position="WR",
                    stats={"targets": 4 if i < 3 else 8, "fantasy_points_ppr": 10},
                )
            )
        session.commit()
    return factory


def test_api_filters_pagination_evidence_and_corrections(client, seeded):
    url = "/api/v1/trends?sport=NBA&recent_games=3&baseline_games=3&as_of=2026-11-06"
    response = client.get(url)
    assert response.status_code == 200
    data = response.json()
    assert data["total"] == 3
    assert data["source_status"]["source"] == "sportsdataverse"
    assert data["source_status"]["last_successful_run"] is None
    assert data["calculated_at"]
    rising = client.get(url + "&role_label=rising").json()
    assert rising["items"][0]["name"] == "more_opportunity"
    assert rising["total"] == 1
    assert client.get(url + "&production_label=rising").json()["items"][0]["name"] == "hot_scoring"
    sorted_data = client.get(url + "&sort=role_delta&direction=desc&limit=1&offset=1").json()
    assert sorted_data["items"][0]["name"] == "hot_scoring"
    assert sorted_data["total"] == 3
    assert client.get(url + "&q=%25").json()["total"] == 0
    assert client.get(url + "&q=more&position=G").json()["total"] == 1
    assert client.get(url + "&position=C").json()["total"] == 0
    with seeded() as session:
        log = session.get(NbaLog, ("trend-0", "5"))
        log.stats = {**log.stats, "points": 50}
        session.commit()
    assert client.get(url + "&q=hot").json()["items"][0]["production"]["recent"]["average"] == 30


def test_api_as_of_phase_season_and_nfl_default(client, seeded):
    nfl = client.get("/api/v1/trends?sport=NFL&as_of=2026-12-01").json()["items"][0]
    assert nfl["role"]["label"] == "rising"
    assert nfl["production"]["label"] == "steady"
    assert nfl["recent_window"]["games"] == nfl["baseline_window"]["games"] == 3
    early = client.get("/api/v1/trends?sport=NBA&as_of=2026-11-03").json()["items"][0]
    assert early["recent_window"]["games"] == 3
    assert early["baseline_window"]["games"] == 0
    assert early["role"]["label"] == "insufficient_evidence"
    for suffix in ("season_type=POST", "season=2023", "as_of=2026-01-01"):
        assert client.get("/api/v1/trends?sport=NBA&" + suffix).json()["total"] == 0


def test_defense_trends_use_team_game_evidence(client, seeded):
    with seeded() as session:
        asset = FantasyAsset(
            id=uuid4(), sport=Sport.NFL, asset_type=AssetType.TEAM_DEFENSE, name="Test Bills D/ST"
        )
        session.add(asset)
        session.flush()
        session.add(DefenseUnit(team="BUF", asset_id=asset.id, name=asset.name))
        session.flush()
        for i in range(6):
            session.add(
                DefenseLog(
                    team="BUF",
                    game_id=f"nfl-{i}",
                    season=2026,
                    season_type="REG",
                    week=i + 1,
                    opponent="KC",
                    stats={"sacks": 1 if i < 3 else 3, "interceptions": 1 if i < 3 else 0},
                )
            )
        session.commit()
    url = "/api/v1/trends?sport=NFL&position=D%2FST&as_of=2026-12-01"
    data = client.get(url).json()
    assert data["total"] == 1
    assert data["source_status"]["dataset"] == "team_defense_stats"
    row = data["items"][0]
    assert row["provider_player_id"] == "BUF"
    assert row["role"]["fields"] == ["sacks"]
    assert row["role"]["label"] == "rising"
    assert row["production"]["fields"] == ["interceptions"]
    assert row["production"]["label"] == "falling"
    assert row["production"]["recent"]["average"] == 0
    assert row["recent_window"]["game_ids"] == ["nfl-5", "nfl-4", "nfl-3"]
    assert client.get(url + "&q=BUF&role_label=rising").json()["total"] == 1
    assert client.get(url + "&production_label=rising").json()["total"] == 0
    assert client.get("/api/v1/trends?sport=NFL&position=WR").json()["total"] == 1
    with seeded() as session:
        log = session.get(DefenseLog, ("BUF", "nfl-5"))
        log.stats = {"sacks": 0, "interceptions": None}
        session.commit()
    assert client.get(url).json()["items"][0]["production"]["label"] == "insufficient_evidence"


@pytest.mark.parametrize(
    "query",
    [
        "sport=MLB",
        "sport=NBA&season=2022",
        "sport=NFL&season=2099",
        "sport=NBA&recent_games=0",
        "sport=NBA&recent_games=2&min_recent=3",
        "sport=NBA&baseline_games=2&min_baseline=3",
        "sport=NBA&role_label=hot",
        "sport=NBA&sort=unknown",
        "sport=NBA&as_of=bad",
        "sport=NBA&limit=101",
    ],
)
def test_api_invalid_requests(client, query):
    assert client.get("/api/v1/trends?" + query).status_code == 422
