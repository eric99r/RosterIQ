"""Evaluate explicitly supported imported rules against observed box scores."""

from dataclasses import dataclass
from decimal import Decimal
from math import isfinite

from app.identities.models import AssetType
from app.nba.provider import METRICS as NBA_METRICS
from app.nba.provider import RATES
from app.nfl.provider import METRICS as NFL_METRICS
from app.players.models import Sport

SLEEPER_ATHLETE = {
    "pass_att": "attempts",
    "pass_cmp": "completions",
    "pass_yd": "passing_yards",
    "pass_td": "passing_tds",
    "pass_int": "passing_interceptions",
    "rush_att": "carries",
    "rush_yd": "rushing_yards",
    "rush_td": "rushing_tds",
    "rec": "receptions",
    "rec_yd": "receiving_yards",
    "rec_td": "receiving_tds",
    "rec_tgt": "targets",
    "fgm": "fg_made",
    "fga": "fg_att",
    "xpm": "pat_made",
}
SLEEPER_DEFENSE = {
    "sack": "sacks",
    "int": "interceptions",
    "safe": "safeties",
}
SLEEPER_DEFENSE_ONLY = {
    "def_td",
    "def_st_td",
    "def_st_fum_rec",
    "def_st_fum_force",
    "blk_kick",
    "fum_rec",
}
ESPN_ATHLETE = {
    "0": "attempts",
    "1": "completions",
    "3": "passing_yards",
    "4": "passing_tds",
    "20": "passing_interceptions",
    "23": "carries",
    "24": "rushing_yards",
    "25": "rushing_tds",
    "42": "receiving_yards",
    "43": "receiving_tds",
    "53": "receptions",
    "58": "targets",
    "72": "fumbles_lost_total",
    "83": "fg_made",
    "84": "fg_att",
    "86": "pat_made",
}
ESPN_DEFENSE = {"95": "interceptions", "98": "safeties", "99": "sacks"}
ESPN_DEFENSE_ONLY = {str(code) for code in (*range(89, 93), *range(120, 138), 187)}
ESPN_BANDS = {
    "17": ("passing_yards", 300, 399),
    "18": ("passing_yards", 400, None),
    "37": ("rushing_yards", 100, 199),
    "38": ("rushing_yards", 200, None),
    "56": ("receiving_yards", 100, 199),
    "57": ("receiving_yards", 200, None),
}
YAHOO_NBA = {
    "2": "minutes",
    "5": "field_goal_pct",
    "8": "free_throw_pct",
    "10": "three_point_field_goals_made",
    "11": "three_point_pct",
    "12": "points",
    "13": "offensive_rebounds",
    "14": "defensive_rebounds",
    "15": "rebounds",
    "16": "assists",
    "17": "steals",
    "18": "blocks",
    "19": "turnovers",
}
NBA_LABELS = {
    "PTS": "points",
    "REB": "rebounds",
    "AST": "assists",
    "ST": "steals",
    "STL": "steals",
    "BLK": "blocks",
    "TO": "turnovers",
    "3PTM": "three_point_field_goals_made",
    "3PM": "three_point_field_goals_made",
    "FG%": "field_goal_pct",
    "FT%": "free_throw_pct",
    "3P%": "three_point_pct",
    "FGM": "field_goals_made",
    "FGA": "field_goals_attempted",
    "FTM": "free_throws_made",
    "FTA": "free_throws_attempted",
}
MANUAL_DEFENSE = {
    "sacks": "sacks",
    "dst_interceptions": "interceptions",
    "safeties": "safeties",
    "defensive_tds": "defensive_tds",
    "special_teams_tds": "special_teams_tds",
    "blocked_punts": "blocked_punts",
    "blocked_field_goals": "blocked_field_goals",
    "blocked_extra_points": "blocked_extra_points",
}


@dataclass(frozen=True)
class Rule:
    key: str
    metric: str
    weight: Decimal
    minimum: int | None = None
    maximum: int | None = None


def number(value):
    if type(value) in (int, float) and isfinite(value):
        return Decimal(str(value))
    return None


def native_id(key, prefix):
    return key.removeprefix(prefix).split(" ", 1)[0]


def other_asset_rule(key, asset_type, source):
    defense = asset_type == AssetType.TEAM_DEFENSE
    if source == "sleeper":
        if defense:
            return key in SLEEPER_ATHLETE
        return (
            key in SLEEPER_DEFENSE
            or key in SLEEPER_DEFENSE_ONLY
            or key.startswith(("pts_allow_", "yds_allow_"))
        )
    if source == "espn" and key.startswith("espn:"):
        stat = native_id(key, "espn:")
        if defense:
            return stat in ESPN_ATHLETE or stat in ESPN_BANDS
        return stat in ESPN_DEFENSE or stat in ESPN_DEFENSE_ONLY
    return False


def nba_metric(key, source):
    if source == "yahoo" and key.startswith("yahoo:"):
        return YAHOO_NBA.get(native_id(key, "yahoo:"))
    return NBA_LABELS.get(key, key) if key in {*NBA_LABELS, *NBA_METRICS, *RATES} else None


def point_metric(key, sport, asset_type, source):
    if not isinstance(key, str):
        return None
    if sport == Sport.NBA:
        metric = nba_metric(key, source)
        return metric if metric in NBA_METRICS else None
    defense = asset_type == AssetType.TEAM_DEFENSE
    if source == "sleeper":
        return (SLEEPER_DEFENSE if defense else SLEEPER_ATHLETE).get(key)
    if source == "espn" and key.startswith("espn:"):
        return (ESPN_DEFENSE if defense else ESPN_ATHLETE).get(native_id(key, "espn:"))
    if defense:
        return (
            False if key in NFL_METRICS and key != "fantasy_points_ppr" else MANUAL_DEFENSE.get(key)
        )
    if key in MANUAL_DEFENSE:
        return False
    return key if key in NFL_METRICS and key != "fantasy_points_ppr" else None


def point_rules(settings, sport, asset_type, source):
    rules, issues = [], []
    if not settings.scoring_weights:
        issues.append("Missing points weights")
    for key, weight in (settings.scoring_weights or {}).items():
        if sport == Sport.NFL and other_asset_rule(key, asset_type, source):
            continue
        metric = point_metric(key, sport, asset_type, source)
        band = (
            ESPN_BANDS.get(native_id(key, "espn:"))
            if sport == Sport.NFL and source == "espn" and key.startswith("espn:")
            else None
        )
        if metric is False:
            continue
        if weight == 0:
            if metric or band:
                rules.append(Rule(key, metric or band[0], Decimal(0)))
            continue
        if weight is None:
            issues.append(f"Missing weight for {key}")
        elif band:
            rules.append(Rule(key, band[0], Decimal(str(weight)), band[1], band[2]))
        elif metric:
            rules.append(Rule(key, metric, Decimal(str(weight))))
        else:
            issues.append(f"Unsupported points rule {key}")
    if settings.scoring_modifiers is None:
        issues.append("Scoring modifiers were not provided")
    for modifier in settings.scoring_modifiers or []:
        data = modifier.parameters
        if (
            sport == Sport.NFL
            and modifier.rule == "espn:points_overrides"
            and isinstance(stat_id := data.get("stat_id"), str)
            and other_asset_rule(f"espn:{stat_id}", asset_type, source)
        ):
            continue
        if modifier.rule == "stat_threshold_bonus":
            metric = point_metric(data.get("stat", ""), sport, asset_type, "manual")
            minimum, maximum = data.get("minimum"), data.get("maximum")
            weight = number(data.get("points"))
            if metric is False:
                continue
            if (
                metric
                and weight is not None
                and type(minimum) is int
                and minimum >= 0
                and (maximum is None or type(maximum) is int and maximum >= minimum)
                and set(data) <= {"stat", "minimum", "maximum", "points"}
            ):
                rules.append(Rule(modifier.rule, metric, weight, minimum, maximum))
                continue
        if modifier.rule == "espn:points_overrides" and data.get("points_overrides") is None:
            issues.append(f"Unknown ESPN points overrides for stat {data.get('stat_id', '?')}")
        else:
            issues.append(f"Unsupported scoring modifier {modifier.rule}")
    if not rules and not issues:
        issues.append("No active points rules for this asset type")
    return rules, issues


def points_result(rows, settings, sport, asset_type, source):
    rules, issues = point_rules(settings, sport, asset_type, source)
    games = []
    complete_values = []
    for game, stats in rows:
        contributions = []
        subtotal = Decimal(0)
        missing = set()
        for rule in rules:
            if rule.weight == 0:
                continue
            raw = number(stats.get(rule.metric))
            if raw is None:
                missing.add(rule.metric)
                continue
            if rule.minimum is None:
                value = raw * rule.weight
            else:
                inside = raw >= rule.minimum and (rule.maximum is None or raw <= rule.maximum)
                value = rule.weight if inside else Decimal(0)
            subtotal += value
            contributions.append(
                {
                    "rule": rule.key,
                    "stat": rule.metric,
                    "observed": float(raw),
                    "weight": float(rule.weight),
                    "points": float(value),
                    "minimum": rule.minimum,
                    "maximum": rule.maximum,
                }
            )
        complete = not issues and not missing
        if complete:
            complete_values.append(subtotal)
        games.append(
            {
                **game,
                "points": float(subtotal) if complete else None,
                "contributions": contributions,
                "missing_stats": sorted(missing),
            }
        )
    total = (
        sum(complete_values, Decimal(0)) if games and len(complete_values) == len(games) else None
    )
    return {
        "games": games,
        "categories": [],
        "issues": issues,
        "complete_games": len(complete_values),
        "points_total": float(total) if total is not None else None,
        "points_average": float(total / len(games)) if total is not None else None,
    }


def category_result(rows, settings, sport, source):
    issues = []
    results = []
    if sport != Sport.NBA or not settings.categories:
        issues.append("NBA category definitions were not provided")
    if settings.scoring_modifiers is None:
        issues.append("Scoring modifiers were not provided")
    elif settings.scoring_modifiers:
        issues.extend(
            f"Unsupported category modifier {item.rule}" for item in settings.scoring_modifiers
        )
    for category in settings.categories or []:
        metric = nba_metric(category.key, source) if sport == Sport.NBA else None
        if not metric:
            issues.append(f"Unsupported category {category.key}")
        if category.direction is None:
            issues.append(f"Unknown direction for {category.key}")
        numerator = denominator = None
        value = None
        paired = RATES.get(metric)
        fields = paired or ((metric,) if metric else ())
        observations = []
        for _, stats in rows:
            values = [number(stats.get(key)) for key in fields]
            if values and all(item is not None for item in values):
                observations.append(values)
        if rows and len(observations) == len(rows):
            totals = [sum(column, Decimal(0)) for column in zip(*observations, strict=True)]
            if paired:
                numerator, denominator = map(float, totals)
                value = float(100 * totals[0] / totals[1]) if totals[1] else None
            else:
                value = float(totals[0])
        results.append(
            {
                "key": category.key,
                "stat": metric,
                "direction": category.direction,
                "value": value,
                "unit": "percent" if paired else "total",
                "numerator": numerator,
                "denominator": denominator,
                "games_observed": len(observations),
            }
        )
    return {
        "games": [],
        "categories": results,
        "issues": issues,
        "complete_games": None,
        "points_total": None,
        "points_average": None,
    }
