"""Pure historical-window arithmetic, independent of storage and HTTP."""

from collections import defaultdict
from dataclasses import dataclass
from datetime import date
from math import fsum
from typing import Literal

from app.core.advanced_metrics import UNAVAILABLE, VERSION, advanced_metrics
from app.nba.scoring import fantasy_points
from app.nfl.defense_provider import team_code
from app.nfl.opportunity import opportunity_shares
from app.nfl.provider import METRICS

WindowName = Literal["season", "last3", "last5"]
RATES = {
    "completion_pct": ("completions", "attempts"),
    "catch_pct": ("receptions", "targets"),
    "field_goal_pct": ("fg_made", "fg_att"),
}


@dataclass(frozen=True)
class Window:
    name: WindowName = "season"
    date_from: date | None = None
    date_to: date | None = None

    @property
    def requested_logs(self):
        return {"last3": 3, "last5": 5}.get(self.name)

    def select(self, records):
        eligible = [
            (log, game)
            for log, game in records
            if (self.date_from is None or game.gameday >= self.date_from)
            and (self.date_to is None or game.gameday <= self.date_to)
        ]
        eligible.sort(key=lambda pair: (pair[1].gameday, pair[1].game_id), reverse=True)
        return eligible[: self.requested_logs] if self.requested_logs else eligible

    def describe(self):
        return {
            "window": self.name,
            "date_from": self.date_from,
            "date_to": self.date_to,
            "requested_logs": self.requested_logs,
            "denominator": "selected recorded game logs; absent games are not zero or DNP",
        }


def aggregate(records, window: Window, metrics=METRICS, rate_definitions=RATES, *, sport="NFL"):
    """Records are already selected; no rounding before sorting or calculating rates."""
    count = len(records)
    totals, averages, coverage = {}, {}, {}
    if sport == "NBA":
        metrics = (*metrics, "fantasy_points")
    for metric in metrics:
        values = (
            fantasy_points(log.stats)
            if sport == "NBA" and metric == "fantasy_points"
            else log.stats.get(metric)
            for log, _ in records
        )
        known = [value for value in values if value is not None]
        complete = count > 0 and len(known) == count
        totals[metric] = fsum(known) if complete else None
        averages[metric] = totals[metric] / count if complete else None
        coverage[metric] = {
            "observed": len(known),
            "expected": count,
            "missing": count - len(known),
            "complete": complete,
        }
    rates = {}
    for name, (numerator, denominator) in rate_definitions.items():
        num, den = totals[numerator], totals[denominator]
        rates[name] = {
            "value": num / den * 100 if num is not None and den and den > 0 else None,
            "numerator": num,
            "denominator": den,
            "definition": f"sum({numerator}) / sum({denominator}) × 100",
        }
    dates = [game.gameday for _, game in records]
    return {
        "logs": count,
        "stats": totals,
        "averages": averages,
        "coverage": coverage,
        "rates": rates,
        "period_start": min(dates) if dates else None,
        "period_end": max(dates) if dates else None,
        "short_sample": window.requested_logs is not None and count < window.requested_logs,
        "requested_logs": window.requested_logs,
        "advanced_metrics": advanced_metrics(records, sport),
        "advanced_rule_version": VERSION,
        "advanced_unavailable": UNAVAILABLE[sport],
    }


def historical_splits(records, *, sport, metrics=METRICS, rates=RATES, schedules=None, teams=None):
    """Bucket exactly the selected observations using the verified schedule sides."""
    venue = {"home": [], "away": [], "unknown": []}
    opponents = defaultdict(list)
    for log, game in records:
        fixture = schedules.get(log.game_id) if schedules is not None else game
        normalize = team_code if sport != "NBA" else str
        side = opponent = "unknown"
        if fixture is not None:
            home, away = normalize(fixture.home_team), normalize(fixture.away_team)
            own, opposing = normalize(log.team), normalize(log.opponent)
            if own != opposing and {own, opposing} == {home, away}:
                side = "home" if own == home else "away"
                opponent = opposing
        venue[side].append((log, game))
        opponents[opponent].append((log, game))

    def summarize(group):
        return {
            **aggregate(group, Window(), metrics, rates, sport=sport),
            "game_ids": [log.game_id for log, _ in group],
            **(
                {"opportunity_shares": opportunity_shares(group, teams)}
                if teams is not None
                else {}
            ),
        }

    return {
        "venue": {key: summarize(group) for key, group in venue.items()},
        "opponent": {key: summarize(group) for key, group in sorted(opponents.items())},
    }
