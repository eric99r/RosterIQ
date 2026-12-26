import hashlib
import json
import sys
from datetime import UTC, date, datetime, timedelta

import pytest

from app.trends.calculation import DEFENSE_RULE_VERSION, RULE_VERSION
from app.trends.evaluation.__main__ import main
from app.trends.evaluation.archive import Archive, Row
from app.trends.evaluation.validation import evaluate

DAY = date(2026, 11, 20)


def row(game, day, minutes, position="G", played=True):
    return Row(
        game_id=str(game),
        gameday=day,
        stats={"minutes": minutes, "points": 12},
        position=position,
        team="BOS",
        played=played,
    )


def nba_capture(day, assets, kind="synthetic"):
    return Archive(
        kind=kind,
        captured_at=datetime.combine(day, datetime.min.time(), UTC),
        sport="NBA",
        season=2026,
        defense=False,
        source="synthetic" if kind == "synthetic" else "sportsdataverse",
        dataset="nba_player_boxscores",
        namespace="espn:nba",
        import_observed_at=None,
        rule_version=RULE_VERSION,
        assets=assets,
    )


def test_holdout_uses_saved_past_and_only_first_future_played_games():
    history = [row(i, DAY - timedelta(days=15 - i), 20 if i < 10 else 30) for i in range(15)]
    decision = nba_capture(DAY, {"hit": history, "miss": history, "short": history})
    hit = [
        row("correction", DAY - timedelta(days=2), 99),
        row("14", DAY + timedelta(days=1), 0),
        row("same-day", DAY, 0),
        row("dnp", DAY + timedelta(days=2), None, played=False),
        *[row(f"future-{i}", DAY + timedelta(days=i), 40) for i in range(3, 6)],
        row("late", DAY + timedelta(days=9), 0),
    ]
    miss = [row(f"future-{i}", DAY + timedelta(days=i), 20) for i in range(1, 4)]
    short = [
        *miss[:2],
        row("outside", DAY + timedelta(days=15), 20),
    ]
    outcomes = nba_capture(DAY + timedelta(days=16), {"hit": hit, "miss": miss, "short": short})
    report = evaluate(decision, outcomes, DAY)
    result = report["groups"]["all"]
    assert report["archive_kind"] == "synthetic"
    assert result["decision_assets"] == 3
    assert result["assessed"] == 2
    assert result["exclusions"] == {"insufficient_future_games": 1}
    rules = result["models"]["role_rule"]
    assert rules["accuracy"] is None
    assert rules["correct"] == 1
    assert rules["false_positive_rising"] == 1
    assert rules["actual_by_predicted"]["falling"]["rising"] == 1
    assert rules["actual_by_predicted"]["rising"]["rising"] == 1
    assert result["models"]["recent_opportunity"]["correct"] == 0
    assert report["groups"]["G"] == result


def test_evaluator_requires_a_complete_later_window_and_matching_captures():
    rows = [row("a", DAY - timedelta(days=1), 30)]
    decision = nba_capture(DAY, {"test": rows})
    with pytest.raises(ValueError, match="entire holdout"):
        evaluate(decision, nba_capture(DAY + timedelta(days=14), {"test": rows}), DAY)
    later = nba_capture(DAY + timedelta(days=15), {"test": rows})
    with pytest.raises(ValueError, match="holdout boundary"):
        evaluate(decision, later, DAY + timedelta(days=1))
    with pytest.raises(ValueError, match="same source"):
        evaluate(decision, later.model_copy(update={"season": 2025}), DAY)
    with pytest.raises(ValueError, match="at/after capture day"):
        nba_capture(DAY, {"test": [row("day-of", DAY, 30)]})
    with pytest.raises(ValueError, match="duplicate games"):
        nba_capture(DAY, {"test": rows * 2})


def test_defense_uses_team_events_and_suppresses_changed_position():
    def defense_row(game, day, sacks, position):
        return Row(
            game_id=str(game),
            gameday=day,
            stats={"sacks": sacks, "interceptions": 1},
            position=position,
            team="BUF",
            played=True,
        )

    def archive(day, assets):
        return Archive(
            kind="synthetic",
            captured_at=datetime.combine(day, datetime.min.time(), UTC),
            sport="NFL",
            season=2026,
            defense=True,
            source="synthetic",
            dataset="team_defense_stats",
            namespace="sleeper:nfl",
            import_observed_at=None,
            rule_version=DEFENSE_RULE_VERSION,
            assets=assets,
        )

    past = [
        defense_row(i, DAY - timedelta(days=35 - i * 7), 0 if i < 2 else 2, "D/ST")
        for i in range(5)
    ]
    past.append(defense_row("last", DAY - timedelta(days=1), 2, "D/ST"))
    good_future = [
        defense_row("new-1", DAY + timedelta(days=7), 4, "D/ST"),
        defense_row("new-2", DAY + timedelta(days=14), 4, "D/ST"),
    ]
    bad_future = [good_future[0], good_future[1].model_copy(update={"position": "WR"})]
    result = evaluate(
        archive(DAY, {"good": past, "bad": past}),
        archive(DAY + timedelta(days=29), {"good": good_future, "bad": bad_future}),
        DAY,
    )
    group = result["groups"]["D/ST"]
    assert result["cohort"] == "team_defense"
    assert group["assessed"] == 1
    assert group["exclusions"] == {"future_position_changed": 1}
    assert group["models"]["role_rule"]["correct"] == 1


def test_cli_preserves_input_digests_and_refuses_to_overwrite(tmp_path, monkeypatch):
    decision, outcome, report = [
        tmp_path / f"{name}.json" for name in ("decision", "outcome", "report")
    ]
    rows = {"synthetic": [row("a", DAY - timedelta(days=1), 30)]}
    decision.write_text(nba_capture(DAY, rows).model_dump_json(), encoding="utf-8")
    outcome.write_text(
        nba_capture(DAY + timedelta(days=15), rows).model_dump_json(), encoding="utf-8"
    )
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "evaluation",
            "evaluate",
            "--decision",
            str(decision),
            "--outcomes",
            str(outcome),
            "--holdout-from",
            DAY.isoformat(),
            "--output",
            str(report),
        ],
    )
    main()
    result = json.loads(report.read_text(encoding="utf-8"))
    assert result["input_sha256"]["decision"] == hashlib.sha256(decision.read_bytes()).hexdigest()
    assert result["groups"]["all"]["assessed"] == 0
    with pytest.raises(SystemExit) as error:
        main()
    assert error.value.code == 2
