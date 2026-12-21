from datetime import date, timedelta
from types import SimpleNamespace

import pytest

from app.core.advanced_metrics import advanced_metrics
from app.core.game_research import fixture_context
from app.nba.provider import METRICS, RATES
from app.nfl.aggregation import historical_splits
from app.trends.calculation import Observation, Policy, calculate


def log(day=1, *, team="BOS", opponent="NY", starter=True, position="G", **stats):
    return SimpleNamespace(
        game_id=f"g{day}",
        gameday=date(2026, 11, day),
        team=team,
        opponent=opponent,
        starter=starter,
        position=position,
        stats=stats,
    )


def test_nba_rates_weighted_and_sample_coverage():
    first = log(
        points=26,
        field_goals_made=10,
        three_point_field_goals_made=4,
        field_goals_attempted=20,
        free_throws_attempted=4,
        minutes=24,
        assists=6,
        turnovers=2,
    )
    result = advanced_metrics([(first, first)], "NBA")
    assert result["effective_fg_pct"]["value"] == 60
    assert result["true_shooting_pct"]["value"] == pytest.approx(100 * 26 / (2 * (20 + 0.44 * 4)))
    assert result["points_per_36"]["value"] == 39
    assert result["assist_turnover_ratio"]["value"] == 3
    assert result["start_rate"]["value"] == 100
    assert result["points_stddev"]["reason"] == "insufficient_sample"
    second = log(
        2,
        points=10,
        minutes=10,
        field_goals_made=2,
        three_point_field_goals_made=0,
        field_goals_attempted=2,
        free_throws_attempted=0,
        starter=False,
    )
    third = log(
        3,
        points=0,
        minutes=10,
        field_goals_made=0,
        three_point_field_goals_made=0,
        field_goals_attempted=1,
        free_throws_attempted=0,
        starter=None,
    )
    combined = advanced_metrics([(row, row) for row in (first, second, third)], "NBA")
    assert combined["effective_fg_pct"]["value"] == pytest.approx(100 * 14 / 23)
    assert combined["start_rate"]["value"] is None
    assert combined["start_rate"]["sample_count"] == 2
    assert combined["assist_turnover_ratio"]["reason"] == "missing_inputs"
    assert combined["points_stddev"]["value"] == pytest.approx(10.7082525802)
    first.stats["points"] = 30
    assert advanced_metrics([(first, first)], "NBA")["points_per_36"]["value"] == 45


def test_nfl_efficiency_and_zero_denominators():
    rows = [
        log(
            1,
            position="RB",
            passing_yards=0,
            attempts=0,
            rushing_yards=40,
            carries=5,
            receiving_yards=20,
            targets=5,
            receptions=2,
        ),
        log(
            2,
            position="RB",
            passing_yards=0,
            attempts=0,
            rushing_yards=10,
            carries=10,
            receiving_yards=0,
            targets=0,
            receptions=0,
        ),
    ]
    metrics = advanced_metrics([(row, row) for row in rows], "NFL")
    assert metrics["rushing_yards_per_carry"]["value"] == pytest.approx(50 / 15)
    assert metrics["receiving_yards_per_target"]["value"] == 4
    assert metrics["receiving_yards_per_reception"]["value"] == 10
    assert metrics["opportunities_per_game"]["value"] == 10
    assert metrics["passing_yards_per_attempt"]["reason"] == "zero_denominator"


def test_splits_use_exact_schedule_and_keep_unknown_bucket():
    logs = [log(1, points=10), log(2, points=20), log(3, points=30)]
    schedules = {
        "g1": SimpleNamespace(home_team="BOS", away_team="NY"),
        "g2": SimpleNamespace(home_team="NY", away_team="BOS"),
    }
    result = historical_splits(
        [(row, row) for row in logs], sport="NBA", metrics=METRICS, rates=RATES, schedules=schedules
    )
    assert result["venue"]["home"]["stats"]["points"] == 10
    assert result["venue"]["away"]["stats"]["points"] == 20
    assert result["venue"]["unknown"]["stats"]["points"] == 30
    assert result["opponent"]["NY"]["logs"] == 2
    assert result["opponent"]["unknown"]["game_ids"] == ["g3"]


def test_fixture_windows_and_unknown_coverage():
    today = date(2026, 11, 1)
    games = [
        SimpleNamespace(game_id=str(i), gameday=today + timedelta(days=i), status=status)
        for i, status in [
            (0, "scheduled"),
            (6, "scheduled"),
            (7, "scheduled"),
            (8, "cancelled"),
            (13, "postponed"),
            (14, "scheduled"),
        ]
    ]
    result = fixture_context(games, "NBA", today)
    assert result["scheduled_next_7_days"] == 2
    assert result["scheduled_next_14_days"] == 3
    assert fixture_context([], "NBA", today)["scheduled_next_7_days"] is None
    games[1].status = "unknown"
    assert fixture_context(games, "NBA", today)["scheduled_next_7_days"] is None
    fixture = SimpleNamespace(
        game_id="nfl",
        gameday=today + timedelta(days=3),
        home_team="KC",
        away_team="BUF",
        home_score=None,
        away_score=None,
    )
    next_fixture = fixture_context([fixture], "NFL", today)["next_recorded_fixture"]
    assert next_fixture["game_id"] == "nfl" and next_fixture["status"] == "unknown"


def test_team_defense_consistency_requires_three_complete_games():
    rows = [log(day, position="D/ST", sacks=day, interceptions=0) for day in range(1, 4)]
    result = advanced_metrics([(row, row) for row in rows], "D/ST")
    assert result["sacks_stddev"]["value"] == pytest.approx((2 / 3) ** 0.5)
    assert result["interceptions_stddev"]["value"] == 0
    rows[0].stats["sacks"] = None
    assert (
        advanced_metrics([(row, row) for row in rows], "D/ST")["sacks_stddev"]["reason"]
        == "missing_inputs"
    )


def test_share_trends_use_weighted_disjoint_windows_and_minimum_samples():
    observations = [
        Observation(
            f"g{i}",
            date(2026, 11, i + 1),
            {"targets": 2 if i < 3 else 3, "fantasy_points_ppr": 10},
            "WR",
            "BUF",
            team_counts={"targets": 10},
        )
        for i in range(6)
    ]
    result = calculate(observations, "NFL", Policy(3, 3, 3, 3))
    share = result["opportunity_share"]["metrics"]["target_share"]
    assert share["percentage_point_delta"] == 10
    assert share["recent"]["denominator"] == share["baseline"]["denominator"] == 30
    assert (
        calculate(observations[:4], "NFL", Policy(3, 3, 3, 3))["opportunity_share"]["metrics"][
            "target_share"
        ]["percentage_point_delta"]
        is None
    )
