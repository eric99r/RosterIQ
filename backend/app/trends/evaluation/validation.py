from collections import Counter, defaultdict
from datetime import timedelta

from app.nfl.positions import position_group
from app.trends.calculation import DEFENSE_RULE_VERSION, RULE_VERSION, Policy, calculate, comparison

VERSION = "future-opportunity-v1"
TARGETS = {"NBA": (3, 14, Policy(5, 10, 5, 10)), "NFL": (2, 28, Policy(3, 3, 3, 3))}
DIRECTIONS = ("rising", "falling", "steady")
MODELS = ("role_rule", "recent_opportunity", "production_rule", "steady")
MIN_RATE_SAMPLE = 30


def summarize(counts, exclusions, matrices):
    assessed = counts["assessed"]
    results = {}
    for model, matrix in matrices.items():
        correct = sum(matrix[label, label] for label in DIRECTIONS)
        results[model] = {
            "correct": correct,
            "accuracy": correct / assessed if assessed >= MIN_RATE_SAMPLE else None,
            "false_positive_rising": sum(
                matrix[label, "rising"] for label in DIRECTIONS if label != "rising"
            ),
            "false_positive_falling": sum(
                matrix[label, "falling"] for label in DIRECTIONS if label != "falling"
            ),
            "actual_by_predicted": {
                actual: {predicted: matrix[actual, predicted] for predicted in DIRECTIONS}
                for actual in DIRECTIONS
            },
        }
    return {
        "decision_assets": counts["decision_assets"],
        "assessed": assessed,
        "exclusions": dict(sorted(exclusions.items())),
        "models": results,
    }


def asset_result(decision_rows, outcome_rows, sport, policy, count, decision_day, deadline):
    observations = [row.observation() for row in decision_rows]
    signal = calculate(observations, sport, policy)
    position = signal["position"] or "unknown"
    if sport == "NFL":
        position = position_group(position)
    role = signal["role"]
    if role["label"] not in DIRECTIONS:
        return position, "insufficient_decision_role", None
    production = signal["production"]["label"]
    if production not in DIRECTIONS:
        return position, "insufficient_decision_production", None
    past_ids = {row.game_id for row in decision_rows}
    future = sorted(
        (
            row.observation()
            for row in outcome_rows
            if row.played is True
            and decision_day < row.gameday <= deadline
            and row.game_id not in past_ids
        ),
        key=lambda row: (row.gameday, row.game_id),
    )[:count]
    if len(future) < count:
        return position, "insufficient_future_games", None
    if sport == "NFL" and any(position_group(row.position) != position for row in future):
        return position, "future_position_changed", None
    recent_ids = set(signal["recent_window"]["game_ids"])
    recent = sorted(
        (row for row in observations if row.game_id in recent_ids),
        key=lambda row: (row.gameday, row.game_id),
        reverse=True,
    )
    fields = role["fields"]
    floor = role["threshold"]["absolute_floor"]
    actual = comparison(
        future,
        recent,
        fields,
        floor,
        Policy(count, policy.recent_games, count, policy.recent_games),
    )["label"]
    if actual not in DIRECTIONS:
        return position, "missing_future_metric", None
    preceding = len(recent) - 1
    opportunity_baseline = comparison(
        recent[:1], recent[1:], fields, floor, Policy(1, preceding, 1, preceding)
    )["label"]
    predictions = (role["label"], opportunity_baseline, production, "steady")
    return position, None, (actual, dict(zip(MODELS, predictions, strict=True)))


def evaluate(decision, outcomes, holdout_from):
    if any(
        getattr(decision, field) != getattr(outcomes, field)
        for field in (
            "kind",
            "sport",
            "season",
            "defense",
            "source",
            "dataset",
            "namespace",
            "rule_version",
        )
    ):
        raise ValueError("Captures must describe the same source, sport, season and cohort")
    expected_version = DEFENSE_RULE_VERSION if decision.defense else RULE_VERSION
    if decision.rule_version != expected_version:
        raise ValueError("The archived rule version does not match this evaluator")
    if decision.capture_day < holdout_from:
        raise ValueError("Decision capture predates the declared holdout boundary")
    target_count, days, policy = TARGETS[decision.sport]
    deadline = decision.capture_day + timedelta(days=days)
    if outcomes.capture_day <= deadline:
        raise ValueError("Outcome capture must follow the entire holdout window")

    counts, exclusions = defaultdict(Counter), defaultdict(Counter)
    matrices = defaultdict(lambda: {model: Counter() for model in MODELS})
    for asset_id, rows in decision.assets.items():
        position, reason, result = asset_result(
            rows,
            outcomes.assets.get(asset_id, []),
            decision.sport,
            policy,
            target_count,
            decision.capture_day,
            deadline,
        )
        for group in ("all", position):
            counts[group]["decision_assets"] += 1
            if reason:
                exclusions[group][reason] += 1
            else:
                actual, labels = result
                counts[group]["assessed"] += 1
                for name, predicted in labels.items():
                    matrices[group][name][actual, predicted] += 1
    return {
        "evaluation_version": VERSION,
        "archive_kind": decision.kind,
        "sport": decision.sport,
        "season": decision.season,
        "cohort": "team_defense" if decision.defense else "athletes",
        "rule_version": decision.rule_version,
        "source": decision.source,
        "dataset": decision.dataset,
        "holdout_from": holdout_from,
        "decision_captured_at": decision.captured_at,
        "decision_import_observed_at": decision.import_observed_at,
        "outcomes_captured_at": outcomes.captured_at,
        "outcomes_import_observed_at": outcomes.import_observed_at,
        "outcomes_through": deadline,
        "recent_games": policy.recent_games,
        "baseline_games": policy.baseline_games,
        "future_games_required": target_count,
        "minimum_accuracy_sample": MIN_RATE_SAMPLE,
        "groups": {
            key: summarize(counts[key], exclusions[key], matrices[key]) for key in sorted(counts)
        },
    }
