"""SportsDataverse/hoopR ESPN box scores. Internal seasons use their starting year."""

import csv
import io
import math
from datetime import date
from urllib.request import urlopen

BASE_URL = "https://github.com/sportsdataverse/sportsdataverse-data/releases/download/espn_nba_player_boxscores"
METRICS = (
    "minutes",
    "points",
    "rebounds",
    "assists",
    "steals",
    "blocks",
    "turnovers",
    "field_goals_made",
    "field_goals_attempted",
    "three_point_field_goals_made",
    "three_point_field_goals_attempted",
    "free_throws_made",
    "free_throws_attempted",
    "offensive_rebounds",
    "defensive_rebounds",
)
RATES = {
    "field_goal_pct": ("field_goals_made", "field_goals_attempted"),
    "three_point_pct": ("three_point_field_goals_made", "three_point_field_goals_attempted"),
    "free_throw_pct": ("free_throws_made", "free_throws_attempted"),
}
MAX_BYTES = 40 * 1024 * 1024


def fetch(season):
    with urlopen(f"{BASE_URL}/player_box_{season + 1}.csv", timeout=30) as response:
        raw = response.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise ValueError("NBA snapshot exceeds size limit")
    return raw


def boolean(value):
    if value in ("", "NA", None):
        return None
    if value.lower() not in ("true", "false"):
        raise ValueError("Invalid participation flag")
    return value.lower() == "true"


def number(value, metric):
    if value in ("", "NA", None):
        return None
    result = float(value)
    if not math.isfinite(result) or result < 0 or (metric != "minutes" and not result.is_integer()):
        raise ValueError("Invalid NBA statistic")
    return result


def normalize(raw, season):
    reader = csv.DictReader(io.StringIO(raw.decode("utf-8-sig")))
    required = {
        "game_id",
        "season",
        "season_type",
        "game_date",
        "athlete_id",
        "athlete_display_name",
        "team_abbreviation",
        "opponent_team_abbreviation",
        "athlete_position_abbreviation",
        "did_not_play",
        "starter",
        *METRICS,
    }
    if not required.issubset(reader.fieldnames or []):
        raise ValueError("NBA schema changed")
    athletes, logs, keys = {}, [], set()
    skipped = 0
    for row in reader:
        if int(row["season"]) != season + 1:
            raise ValueError("Unexpected NBA season")
        if row["season_type"] not in ("2", "3"):
            skipped += 1
            continue
        player, game = row["athlete_id"].strip(), row["game_id"].strip()
        if not player:
            # Never invent an identity or attach anonymous rows by name/team.
            skipped += 1
            continue
        if not game or not row["athlete_display_name"].strip():
            raise ValueError("Missing NBA identity")
        key = (player, game)
        if key in keys:
            raise ValueError("Duplicate NBA player/game")
        keys.add(key)
        gameday = date.fromisoformat(row["game_date"][:10])
        if not date(season, 7, 1) <= gameday < date(season + 1, 7, 1):
            raise ValueError("Game outside NBA season")
        dnp = boolean(row["did_not_play"])
        stats = {metric: number(row[metric], metric) for metric in METRICS}
        for made, attempted in RATES.values():
            if (
                stats[made] is not None
                and stats[attempted] is not None
                and stats[made] > stats[attempted]
            ):
                raise ValueError("Makes exceed attempts")
        if dnp is True and any(value for value in stats.values()):
            raise ValueError("DNP conflicts with recorded statistics")
        athletes[player] = row["athlete_display_name"].strip()
        logs.append(
            dict(
                espn_id=player,
                game_id=game,
                season=season,
                season_type="REG" if row["season_type"] == "2" else "POST",
                gameday=gameday,
                team=row["team_abbreviation"],
                opponent=row["opponent_team_abbreviation"],
                position=row["athlete_position_abbreviation"],
                did_not_play=dnp,
                starter=boolean(row["starter"]),
                reason=(row.get("reason") or None) if dnp is True else None,
                stats=stats,
            )
        )
    if not logs:
        raise ValueError("Empty NBA snapshot cannot replace existing data")
    return athletes, logs, skipped
