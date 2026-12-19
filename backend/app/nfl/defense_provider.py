"""Team-level nflverse observations, not sums of local individual-player records."""

from datetime import date

from app.nfl.provider import SCHEDULE_URL, download, number, rows

TEAMS = frozenset(
    "ARI ATL BAL BUF CAR CHI CIN CLE DAL DEN DET GB HOU IND JAX KC "
    "LAC LAR LV MIA MIN NE NO NYG NYJ PHI PIT SEA SF TB TEN WAS".split()
)
FIELDS = {
    "sacks": "def_sacks",
    "interceptions": "def_interceptions",
    "defensive_tds": "def_tds",
    "special_teams_tds": "special_teams_tds",
    "safeties": "def_safeties",
    "blocked_punts": "def_punt_blocks",
    "blocked_field_goals": "def_fg_blocks",
    "blocked_extra_points": "def_pat_blocks",
    "opponent_fumble_recoveries_all_units": "fumble_recovery_opp",
}
UNAVAILABLE = {
    "dst_fumble_recoveries": "Team recovery field is not restricted to defense/special teams",
    "fantasy_points_allowed": "Requires play-level scoring attribution and platform rules",
    "fantasy_yards_allowed": "No verified fantasy-specific denominator in this adapter",
    "fantasy_points": "No scoring preset applied; league rules vary",
}
METRICS = (*FIELDS, "scoreboard_points_against", *UNAVAILABLE)


def team_code(value):
    return {"LA": "LAR"}.get(value, value)


def fetch(season):
    return (
        download(
            "https://github.com/nflverse/nflverse-data/releases/download/"
            f"stats_team/stats_team_week_{season}.csv"
        ),
        download(SCHEDULE_URL),
    )


def catalog(payload):
    units = {}
    if not isinstance(payload, dict):
        raise ValueError("Invalid defense catalog")
    for key, row in payload.items():
        if row.get("position") != "DEF":
            continue
        if key not in TEAMS or row.get("player_id") != key or row.get("team") != key:
            raise ValueError("Unverified defense team identity")
        name = row.get("full_name") or " ".join(
            filter(None, [row.get("first_name"), row.get("last_name")])
        )
        if not name or len(name) > 140:
            raise ValueError("Invalid defense name")
        units[key] = name + " D/ST"
    if set(units) != TEAMS:
        raise ValueError("Incomplete defense catalog; expected 32 verified teams")
    return units


def normalize(raw, schedule, season):
    games = {}
    for row in rows(
        schedule,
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
        if int(row["season"]) != season or row["game_type"] not in (
            "REG",
            "WC",
            "DIV",
            "CON",
            "SB",
        ):
            continue
        key = row["game_id"]
        if not key or key in games:
            raise ValueError("Duplicate schedule game")
        if (
            team_code(row["home_team"]) not in TEAMS
            or team_code(row["away_team"]) not in TEAMS
            or row["home_team"] == row["away_team"]
        ):
            raise ValueError("Unknown schedule team")
        games[key] = dict(
            game_id=key,
            season=season,
            season_type="REG" if row["game_type"] == "REG" else "POST",
            week=int(row["week"]),
            gameday=date.fromisoformat(row["gameday"]),
            home_team=row["home_team"],
            away_team=row["away_team"],
            home_score=number(row["home_score"]),
            away_score=number(row["away_score"]),
        )
    logs, seen = [], set()
    for row in rows(
        raw, {"season", "season_type", "week", "team", "opponent_team", "game_id", *FIELDS.values()}
    ):
        code, opponent = team_code(row["team"]), team_code(row["opponent_team"])
        key = (code, row["game_id"])
        game = games.get(row["game_id"])
        if int(row["season"]) != season or key in seen or not game:
            raise ValueError("Unexpected season, duplicate observation or missing schedule")
        if (row["season_type"], int(row["week"])) != (game["season_type"], game["week"]) or {
            code,
            opponent,
        } != {team_code(game["home_team"]), team_code(game["away_team"])}:
            raise ValueError("Team observation disagrees with schedule")
        stats = {key: number(row[field]) for key, field in FIELDS.items()}
        if any(
            value is not None and (value < 0 or (key != "sacks" and not value.is_integer()))
            for key, value in stats.items()
        ):
            raise ValueError("Invalid defense count")
        stats["scoreboard_points_against"] = (
            game["away_score"] if code == team_code(game["home_team"]) else game["home_score"]
        )
        stats.update({key: None for key in UNAVAILABLE})
        seen.add(key)
        logs.append(
            dict(
                team=code,
                game_id=game["game_id"],
                season=season,
                season_type=game["season_type"],
                week=game["week"],
                opponent=opponent,
                stats=stats,
            )
        )
    if any((log["opponent"], log["game_id"]) not in seen for log in logs):
        raise ValueError("Incomplete team pair")
    if not logs:
        raise ValueError("Empty stats cannot replace existing data")
    return list(games.values()), logs
