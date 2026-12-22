"""Versioned, descriptive trend rules. No I/O and no predictions."""

from dataclasses import dataclass
from datetime import date
from math import fsum

from app.nfl.opportunity import calculate_shares
from app.nfl.positions import position_group

RULE_VERSION = "observed-opportunity-v1"
DEFENSE_RULE_VERSION = "observed-defense-events-v1"
LABELS = ("rising", "falling", "steady", "insufficient_evidence")


@dataclass(frozen=True)
class Observation:
    game_id: str
    gameday: date
    stats: dict
    position: str
    team: str
    played: bool | None = True
    team_counts: dict | None = None


@dataclass(frozen=True)
class Policy:
    recent_games: int = 3
    baseline_games: int = 5
    min_recent: int = 3
    min_baseline: int = 5

    def __post_init__(self):
        if not (1 <= self.min_recent <= self.recent_games <= 20):
            raise ValueError("Recent minimum must fit its window (1–20)")
        if not (1 <= self.min_baseline <= self.baseline_games <= 40):
            raise ValueError("Baseline minimum must fit its window (1–40)")


def evidence(records, fields):
    values = [
        fsum(row.stats[field] for field in fields)
        for row in records
        if all(row.stats.get(field) is not None for field in fields)
    ]
    complete = bool(records) and len(values) == len(records)
    return {
        "average": fsum(values) / len(records) if complete else None,
        "observed": len(values),
        "expected": len(records),
        "missing": len(records) - len(values),
        "complete": complete,
    }


def comparison(recent, baseline, fields, absolute_threshold, policy):
    r, b = evidence(recent, fields), evidence(baseline, fields)
    reasons = []
    if len(recent) < policy.min_recent:
        reasons.append("short_recent_sample")
    if len(baseline) < policy.min_baseline:
        reasons.append("short_baseline_sample")
    if not r["complete"]:
        reasons.append("missing_recent_metric")
    if not b["complete"]:
        reasons.append("missing_baseline_metric")
    delta = r["average"] - b["average"] if r["complete"] and b["complete"] else None
    # Negative/zero production baselines cannot define meaningful growth percentages.
    relative = delta / b["average"] * 100 if delta is not None and b["average"] > 0 else None
    threshold = max(absolute_threshold, abs(b["average"] or 0) * 0.10)
    label = (
        "insufficient_evidence"
        if reasons
        else ("rising" if delta >= threshold else "falling" if delta <= -threshold else "steady")
    )
    return {
        "label": label,
        "fields": list(fields),
        "recent": r,
        "baseline": b,
        "absolute_delta": delta,
        "relative_delta_pct": relative,
        "relative_delta_reason": (
            "missing_metric"
            if delta is None
            else "nonpositive_baseline"
            if relative is None
            else None
        ),
        "threshold": {
            "absolute_floor": absolute_threshold,
            "relative_pct": 10,
            "effective_absolute": threshold,
        },
        "reasons": reasons,
    }


def window_description(records, requested, minimum):
    return {
        "games": len(records),
        "requested_games": requested,
        "minimum_games": minimum,
        "start": min((r.gameday for r in records), default=None),
        "end": max((r.gameday for r in records), default=None),
        "game_ids": [r.game_id for r in records],
        "meets_minimum": len(records) >= minimum,
    }


def share_changes(recent, baseline, policy):
    result = {}
    recent_shares = calculate_shares([(row.stats, row.team_counts) for row in recent])
    baseline_shares = calculate_shares([(row.stats, row.team_counts) for row in baseline])
    enough = len(recent) >= policy.min_recent and len(baseline) >= policy.min_baseline
    same_position = len({position_group(row.position) for row in recent + baseline}) <= 1
    for name, current in recent_shares.items():
        previous = baseline_shares[name]
        delta = (
            current["value"] - previous["value"]
            if enough
            and same_position
            and current["value"] is not None
            and previous["value"] is not None
            else None
        )
        result[name] = {
            "recent": current,
            "baseline": previous,
            "percentage_point_delta": delta,
            "reason": None
            if delta is not None
            else "insufficient_sample"
            if not enough
            else "position_changed_between_observations"
            if not same_position
            else "missing_or_invalid_inputs",
            "definition": (
                "100 × sum(player count) / sum(matching team count); "
                "recent minus baseline in percentage points"
            ),
        }
    return result


def calculate(observations, sport, policy=Policy()):
    ordered = sorted(observations, key=lambda r: (r.gameday, r.game_id), reverse=True)
    eligible = [row for row in ordered if row.played is True]
    recent = eligible[: policy.recent_games]
    baseline = eligible[policy.recent_games : policy.recent_games + policy.baseline_games]
    latest = eligible[0] if eligible else (ordered[0] if ordered else None)
    position = latest.position if latest else ""
    defense = sport == "NFL" and position == "D/ST"
    role_fields = (
        ("minutes",)
        if sport == "NBA"
        else {
            "QB": ("attempts",),
            "RB": ("carries", "targets"),
            "WR": ("targets",),
            "TE": ("targets",),
            "D/ST": ("sacks",),
        }.get(position_group(position))
    )
    role = (
        comparison(recent, baseline, role_fields, 2 if sport == "NBA" else 1, policy)
        if role_fields
        else {
            "label": "insufficient_evidence",
            "fields": [],
            "recent": None,
            "baseline": None,
            "absolute_delta": None,
            "relative_delta_pct": None,
            "reasons": ["unsupported_position_opportunity_metric"],
            "threshold": None,
        }
    )
    production_field = (
        "interceptions" if defense else "points" if sport == "NBA" else "fantasy_points_ppr"
    )
    production = comparison(recent, baseline, (production_field,), 0.5 if defense else 2, policy)
    # A position change changes the interpretation of NFL opportunity; don't classify it.
    if sport == "NFL" and len({position_group(r.position) for r in recent + baseline}) > 1:
        role["label"] = "insufficient_evidence"
        role["reasons"].append("position_changed_between_observations")
    rates = {}
    if sport == "NBA":
        for name, made, attempted in (
            ("field_goal_pct", "field_goals_made", "field_goals_attempted"),
            (
                "three_point_pct",
                "three_point_field_goals_made",
                "three_point_field_goals_attempted",
            ),
            ("free_throw_pct", "free_throws_made", "free_throws_attempted"),
        ):
            values = []
            for window in (recent, baseline):
                complete = bool(window) and all(
                    r.stats.get(made) is not None and r.stats.get(attempted) is not None
                    for r in window
                )
                numerator = fsum(r.stats[made] for r in window) if complete else None
                denominator = fsum(r.stats[attempted] for r in window) if complete else None
                values.append(
                    {
                        "value": numerator / denominator * 100 if denominator else None,
                        "makes": numerator,
                        "attempts": denominator,
                    }
                )
            rates[name] = {
                "recent": values[0],
                "baseline": values[1],
                "percentage_point_delta": values[0]["value"] - values[1]["value"]
                if all(v["value"] is not None for v in values)
                else None,
                "definition": "100 * sum(makes) / sum(attempts)",
            }
    shares = share_changes(recent, baseline, policy) if sport == "NFL" and not defense else {}
    return {
        "rule_version": DEFENSE_RULE_VERSION if defense else RULE_VERSION,
        "position": position,
        "team": latest.team if latest else None,
        "role": role,
        "production": production,
        "recent_window": window_description(recent, policy.recent_games, policy.min_recent),
        "baseline_window": window_description(baseline, policy.baseline_games, policy.min_baseline),
        "evidence_complete": role["label"] != "insufficient_evidence"
        and production["label"] != "insufficient_evidence",
        "evidence_scope": "role and production classification only",
        "excluded_observations": {
            "dnp": sum(r.played is False for r in ordered),
            "unknown_participation": sum(r.played is None for r in ordered),
        },
        "shooting_rates": rates,
        "opportunity_share": {
            "percentage_point_delta": None,
            "reason": None if shares else "not_applicable",
            "metrics": shares,
        },
        "context": {"injury": "no_dated_evidence", "routes": "not_available"},
        "denominator": "explicitly played records"
        if sport == "NBA"
        else "recorded game logs; absent games are not zero or DNP",
    }
