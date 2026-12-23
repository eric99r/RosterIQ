"""NFL-specific metrics and schedule rules over shared research arithmetic."""

from app.core.aggregation import Window as Window
from app.core.aggregation import WindowName as WindowName
from app.core.aggregation import aggregate as summarize
from app.core.aggregation import historical_splits as split_records
from app.nfl.defense_provider import team_code
from app.nfl.opportunity import opportunity_shares
from app.nfl.provider import METRICS

RATES = {
    "completion_pct": ("completions", "attempts"),
    "catch_pct": ("receptions", "targets"),
    "field_goal_pct": ("fg_made", "fg_att"),
}


def aggregate(records, window, metrics=METRICS, rate_definitions=RATES, *, sport="NFL"):
    return summarize(records, window, metrics, rate_definitions, sport=sport)


def historical_splits(records, *, sport, metrics=METRICS, rates=RATES, schedules=None, teams=None):
    def extra_summary(group):
        return {"opportunity_shares": opportunity_shares(group, teams)} if teams is not None else {}

    return split_records(
        records,
        sport=sport,
        metrics=metrics,
        rates=rates,
        schedules=schedules,
        normalize_team=str if sport == "NBA" else team_code,
        extra_summary=extra_summary,
    )
