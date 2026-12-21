"""Exact team-game opportunity evidence and weighted historical shares."""

from sqlalchemy import and_, case

from app.nfl.defense_provider import TEAMS, team_code
from app.nfl.models import NflLog, NflTeamOpportunity
from app.nfl.provider import number, rows

SHARES = {"pass_attempt_share": "attempts", "carry_share": "carries", "target_share": "targets"}


def normalize_team_opportunities(raw, games, season):
    schedule = {game["game_id"]: game for game in games}
    observations = []
    seen = set()
    for row in rows(
        raw, {"season", "season_type", "week", "team", "opponent_team", "game_id", *SHARES.values()}
    ):
        team, opponent = team_code(row["team"]), team_code(row["opponent_team"])
        key = (team, row["game_id"])
        game = schedule.get(row["game_id"])
        if int(row["season"]) != season or key in seen or game is None:
            raise ValueError("Duplicate or unmatched team opportunity observation")
        if (
            team not in TEAMS
            or opponent not in TEAMS
            or team == opponent
            or {team, opponent} != {team_code(game["home_team"]), team_code(game["away_team"])}
            or (row["season_type"], int(row["week"])) != (game["season_type"], game["week"])
        ):
            raise ValueError("Team opportunity observation disagrees with schedule")
        counts = {}
        for field in SHARES.values():
            value = number(row[field])
            if value is not None and (value < 0 or not value.is_integer()):
                raise ValueError("Invalid team opportunity count")
            counts[field] = int(value) if value is not None else None
        seen.add(key)
        observations.append({"team": team, "game_id": game["game_id"], "season": season, **counts})
    for row in observations:
        game = schedule[row["game_id"]]
        teams = {team_code(game["home_team"]), team_code(game["away_team"])}
        if any((team, game["game_id"]) not in seen for team in teams):
            raise ValueError("Incomplete team opportunity game pair")
    return observations


def join_team_opportunities(query):
    """Read paired player and team records in one SQL statement/snapshot."""
    team = case((NflLog.team == "LA", "LAR"), else_=NflLog.team)
    return query.outerjoin(
        NflTeamOpportunity,
        and_(NflTeamOpportunity.game_id == NflLog.game_id, NflTeamOpportunity.team == team),
    )


def team_evidence(team):
    if team is None:
        return None
    return {
        "team": team.team,
        "import_run_id": str(team.import_run_id),
        **{field: getattr(team, field) for field in SHARES.values()},
    }


def opportunity_shares(records, teams):
    """Ratio of sums over exact selected player-game/team pairs, with no silent partial sums."""
    return calculate_shares(
        [(log.stats, team_evidence(teams.get((log.game_id, log.team)))) for log, _ in records]
    )


def calculate_shares(pairs):
    shares = {}
    for metric, field in SHARES.items():
        numerator = denominator = missing_player = missing_team = invalid = zero_team = valid = 0
        for stats, team in pairs:
            player_count = stats.get(field)
            team_count = team.get(field) if team is not None else None
            if player_count is None:
                missing_player += 1
            if team_count is None:
                missing_team += 1
            if player_count is None or team_count is None:
                continue
            if player_count > team_count:
                invalid += 1
                continue
            numerator += player_count
            denominator += team_count
            zero_team += team_count == 0
            valid += 1
        complete = bool(pairs) and not (missing_player or missing_team or invalid)
        shares[metric] = {
            "value": 100 * numerator / denominator if complete and denominator else None,
            "numerator": numerator if complete else None,
            "denominator": denominator if complete else None,
            "expected_logs": len(pairs),
            "valid_logs": valid,
            "missing_player_logs": missing_player,
            "missing_team_logs": missing_team,
            "invalid_logs": invalid,
            "zero_team_logs": zero_team,
            "complete": complete,
        }
    return shares
