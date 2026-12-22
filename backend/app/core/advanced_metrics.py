"""Source-supported historical rate and variability calculations."""

from math import fsum
from statistics import pstdev

VERSION = "historical-advanced-v1"

# Each rate uses weighted sums of the underlying recorded counts.
RATES = {
    "NBA": {
        "effective_fg_pct": (
            "eFG%",
            "%",
            {"field_goals_made": 1, "three_point_field_goals_made": 0.5},
            {"field_goals_attempted": 1},
            100,
            "100 × (FGM + 0.5 × 3PM) / FGA",
        ),
        "true_shooting_pct": (
            "TS%",
            "%",
            {"points": 1},
            {"field_goals_attempted": 2, "free_throws_attempted": 0.88},
            100,
            "100 × PTS / (2 × (FGA + 0.44 × FTA))",
        ),
        "points_per_36": (
            "PTS/36",
            "points",
            {"points": 1},
            {"minutes": 1},
            36,
            "36 × PTS / minutes",
        ),
        "assist_turnover_ratio": (
            "AST/TO",
            "ratio",
            {"assists": 1},
            {"turnovers": 1},
            1,
            "AST / TO",
        ),
    },
    "NFL": {
        "passing_yards_per_attempt": (
            "Pass Y/A",
            "yards",
            {"passing_yards": 1},
            {"attempts": 1},
            1,
            "Passing yards / pass attempts",
        ),
        "rushing_yards_per_carry": (
            "Rush Y/C",
            "yards",
            {"rushing_yards": 1},
            {"carries": 1},
            1,
            "Rushing yards / carries",
        ),
        "receiving_yards_per_target": (
            "Rec Y/T",
            "yards",
            {"receiving_yards": 1},
            {"targets": 1},
            1,
            "Receiving yards / targets",
        ),
        "receiving_yards_per_reception": (
            "Rec Y/R",
            "yards",
            {"receiving_yards": 1},
            {"receptions": 1},
            1,
            "Receiving yards / receptions",
        ),
    },
    "D/ST": {},
}
CONSISTENCY = {
    "NBA": {"points": "PTS", "minutes": "MIN"},
    "NFL": {"fantasy_points_ppr": "PPR"},
    "D/ST": {"sacks": "Sacks", "interceptions": "INT"},
}
EXTRA = {"NBA": ("start_rate",), "NFL": ("opportunities_per_game",), "D/ST": ()}
UNAVAILABLE = {
    "NBA": {
        "usage_and_tracking": "Validated possession and player-tracking inputs are unavailable"
    },
    "NFL": {
        "routes_and_snaps": "Verified current-season route and snap denominators are unavailable",
        "red_zone_and_air_yards": "The required event inputs are outside the imported metric set",
    },
    "D/ST": {"fantasy_points_allowed": "Requires play attribution and league scoring rules"},
}
KEYS = {
    sport: (*RATES[sport], *EXTRA[sport], *(f"{field}_stddev" for field in CONSISTENCY[sport]))
    for sport in RATES
}


def weighted_count(log, terms):
    if any(log.stats.get(field) is None for field in terms):
        return None
    return fsum(log.stats[field] * weight for field, weight in terms.items())


def rate(pairs, label, unit, scale, definition, *, applicable=True):
    valid = [(num, den) for num, den in pairs if num is not None and den is not None]
    complete = applicable and bool(pairs) and len(valid) == len(pairs)
    numerator = fsum(num for num, _ in valid) if complete else None
    denominator = fsum(den for _, den in valid) if complete else None
    return {
        "label": label,
        "unit": unit,
        "definition": definition,
        "value": scale * numerator / denominator if complete and denominator > 0 else None,
        "numerator": numerator,
        "denominator": denominator,
        "sample_count": len(valid),
        "expected_count": len(pairs),
        "minimum_count": 1,
        "reason": None
        if complete and denominator > 0
        else (
            "not_applicable"
            if not applicable
            else "insufficient_sample"
            if not pairs
            else "missing_inputs"
            if not complete
            else "zero_denominator"
        ),
    }


def advanced_metrics(records, sport):
    logs = [log for log, _ in records]
    result = {}
    for key, (label, unit, num, den, scale, definition) in RATES[sport].items():
        result[key] = rate(
            [(weighted_count(log, num), weighted_count(log, den)) for log in logs],
            label,
            unit,
            scale,
            definition,
        )
    if sport == "NBA":
        result["start_rate"] = rate(
            [(float(log.starter) if log.starter is not None else None, 1) for log in logs],
            "Start %",
            "%",
            100,
            "100 × explicit starts / played games",
        )
    elif sport == "NFL":
        result["opportunities_per_game"] = rate(
            [(weighted_count(log, {"carries": 1, "targets": 1}), 1) for log in logs],
            "Opp/G",
            "opportunities",
            1,
            "(Carries + targets) / recorded games",
            applicable=not logs or logs[0].position in ("RB", "FB", "WR", "TE"),
        )
    for field, label in CONSISTENCY[sport].items():
        values = [log.stats[field] for log in logs if log.stats.get(field) is not None]
        complete = len(values) == len(logs) and len(values) >= 3
        result[f"{field}_stddev"] = {
            "label": f"{label} SD",
            "unit": label,
            "definition": f"Population standard deviation of per-game {label}",
            "value": pstdev(values) if complete else None,
            "numerator": None,
            "denominator": len(values) if complete else None,
            "sample_count": len(values),
            "expected_count": len(logs),
            "minimum_count": 3,
            "reason": None
            if complete
            else "missing_inputs"
            if len(values) != len(logs)
            else "insufficient_sample",
        }
    return result
