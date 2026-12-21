"""Bounded public downloads and strict source normalization; no name-based joins."""

import csv
import io
import math
import os
import time
from datetime import date
from pathlib import Path
from urllib.request import urlopen

METRICS = (
    "completions",
    "attempts",
    "passing_yards",
    "passing_tds",
    "passing_interceptions",
    "carries",
    "rushing_yards",
    "rushing_tds",
    "targets",
    "receptions",
    "receiving_yards",
    "receiving_tds",
    "fumbles_lost_total",
    "fg_made",
    "fg_att",
    "pat_made",
    "fantasy_points_ppr",
)
SCHEDULE_URL = "https://raw.githubusercontent.com/nflverse/nfldata/master/data/games.csv"
MAX_BYTES = 20 * 1024 * 1024
PLAYERS_URL = "https://github.com/nflverse/nflverse-data/releases/download/players/players.csv"


def load_espn_crosswalk(path: Path) -> dict[str, str]:
    """Cache stable identity evidence daily; ambiguous ESPN IDs cannot form a link."""
    cached = path.exists() and time.time() - path.stat().st_mtime < 86400
    if cached and path.stat().st_size > MAX_BYTES:
        raise ValueError("Identity snapshot exceeds download limit")
    raw = path.read_bytes() if cached else download(PLAYERS_URL)
    mapping: dict[str, set[str]] = {}
    for row in rows(raw, {"gsis_id", "espn_id"}):
        gsis, espn = row["gsis_id"].strip(), row["espn_id"].strip()
        if gsis and espn:
            mapping.setdefault(espn, set()).add(gsis)
    if not cached:
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary = path.with_suffix(".tmp")
        try:
            temporary.write_bytes(raw)
            os.replace(temporary, path)
        finally:
            temporary.unlink(missing_ok=True)
    return {key: next(iter(ids)) for key, ids in mapping.items() if len(ids) == 1}


def download(url: str) -> bytes:
    with urlopen(url, timeout=20) as response:
        raw = response.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise ValueError("Source exceeds download limit")
    return raw


def fetch_sources(season: int) -> tuple[bytes, bytes]:
    # Force refresh always downloads upstream stats and schedules; no HTTP data cache.
    return (
        download(
            f"https://github.com/nflverse/nflverse-data/releases/download/"
            f"stats_player/stats_player_week_{season}.csv"
        ),
        download(SCHEDULE_URL),
    )


def fetch_team_stats(season: int) -> bytes:
    return download(
        "https://github.com/nflverse/nflverse-data/releases/download/"
        f"stats_team/stats_team_week_{season}.csv"
    )


def rows(raw: bytes, required: set[str]) -> list[dict]:
    if len(raw) > MAX_BYTES:
        raise ValueError("Source exceeds download limit")
    reader = csv.DictReader(io.StringIO(raw.decode("utf-8-sig")))
    if not required.issubset(reader.fieldnames or []):
        raise ValueError("Unexpected source schema")
    result = list(reader)
    if not result or len(result) > 50000:
        raise ValueError("Unexpected source row count")
    return result


def number(value: str | None) -> float | None:
    if value in (None, "", "NA"):
        return None
    result = float(value)
    if not math.isfinite(result):
        raise ValueError("Nonfinite statistic")
    return result


def normalize(stats_raw: bytes, schedule_raw: bytes, season: int):
    games = {}
    for row in rows(
        schedule_raw,
        {
            "game_id",
            "season",
            "game_type",
            "week",
            "gameday",
            "home_team",
            "away_team",
            "home_score",
            "away_score",
        },
    ):
        if int(row["season"]) != season:
            continue
        kind = "REG" if row["game_type"] == "REG" else "POST"
        if row["game_type"] not in ("REG", "WC", "DIV", "CON", "SB"):
            continue
        key = row["game_id"]
        if not key or key in games:
            raise ValueError("Duplicate or missing game ID")
        games[key] = dict(
            game_id=key,
            season=season,
            season_type=kind,
            week=int(row["week"]),
            gameday=date.fromisoformat(row["gameday"]),
            home_team=row["home_team"],
            away_team=row["away_team"],
            home_score=int(row["home_score"]) if row["home_score"] else None,
            away_score=int(row["away_score"]) if row["away_score"] else None,
        )
    logs, athletes, seen = [], {}, set()
    skipped = 0
    required = {
        "player_id",
        "player_display_name",
        "position",
        "season",
        "season_type",
        "week",
        "game_id",
        "team",
        "opponent_team",
        *METRICS,
    }
    for row in rows(stats_raw, required):
        if int(row["season"]) != season:
            raise ValueError("Unexpected season in weekly source")
        gsis, game_id = row["player_id"], row["game_id"]
        if not gsis:
            # The upstream file can include anonymous/unattributed team events.
            # They cannot be assigned to an athlete; report their exclusion.
            skipped += 1
            continue
        key = (gsis, row["season_type"], int(row["week"]))
        game = games.get(game_id)
        if not gsis or key in seen or game is None:
            raise ValueError("Duplicate log or missing player/game identity")
        if (game["season_type"], game["week"]) != key[1:]:
            raise ValueError("Schedule and log disagree")
        if {row["team"], row["opponent_team"]} != {game["home_team"], game["away_team"]}:
            raise ValueError("Schedule and teams disagree")
        if not row["player_display_name"] or len(row["player_display_name"]) > 150:
            raise ValueError("Invalid player name")
        seen.add(key)
        values = {field: number(row[field]) for field in METRICS}
        for field, value in values.items():
            if (
                value is not None
                and field
                not in ("passing_yards", "rushing_yards", "receiving_yards", "fantasy_points_ppr")
                and (value < 0 or not value.is_integer())
            ):
                raise ValueError("Invalid count statistic")
        athletes[gsis] = row["player_display_name"]
        logs.append(
            dict(
                gsis_id=gsis,
                game_id=game_id,
                season=season,
                season_type=key[1],
                week=key[2],
                team=row["team"],
                opponent=row["opponent_team"],
                position=row["position"],
                stats=values,
            )
        )
    if not games or not logs:
        raise ValueError("No games or player statistics for this season")
    return list(games.values()), athletes, logs, skipped
