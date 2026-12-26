from datetime import UTC, datetime

from sqlalchemy import select

from app.imports.service import freshness
from app.nba.models import NbaAthlete, NbaLog
from app.nba.positions import matches_position as nba_matches
from app.nba.positions import season_positions
from app.nfl.models import DefenseLog, DefenseUnit, NflAthlete, NflGame, NflLog, NflTeamOpportunity
from app.nfl.opportunity import join_team_opportunities, team_evidence
from app.nfl.positions import FANTASY_POSITIONS, matches_position
from app.trends.calculation import DEFENSE_RULE_VERSION, RULE_VERSION, Observation, calculate


def observation_groups(session, *, sport, season, kind, as_of, q="", position=""):
    defense = sport == "NFL" and position == "D/ST"
    if defense:
        query = (
            select(DefenseLog, NflGame, DefenseUnit.name)
            .join(NflGame, DefenseLog.game_id == NflGame.game_id)
            .join(DefenseUnit, DefenseLog.team == DefenseUnit.team)
            .where(
                DefenseLog.season == season,
                DefenseLog.season_type == kind,
                NflGame.gameday <= as_of,
            )
        )
        if q:
            query = query.where(
                DefenseUnit.name.icontains(q, autoescape=True)
                | DefenseUnit.team.icontains(q, autoescape=True)
            )
        rows = [
            (
                log.team,
                name,
                Observation(log.game_id, game.gameday, log.stats, "D/ST", log.team),
            )
            for log, game, name in session.execute(query)
        ]
        source, dataset, namespace = "nflverse", "team_defense_stats", "sleeper:nfl"
    elif sport == "NBA":
        positions = season_positions(session, season)
        query = (
            select(NbaLog, NbaAthlete.name)
            .join(NbaAthlete)
            .where(NbaLog.season == season, NbaLog.season_type == kind, NbaLog.gameday <= as_of)
        )
        if q:
            query = query.where(NbaAthlete.name.icontains(q, autoescape=True))
        rows = [
            (
                log.espn_id,
                name,
                Observation(
                    log.game_id,
                    log.gameday,
                    log.stats,
                    positions.get(log.espn_id, log.position),
                    log.team,
                    None if log.did_not_play is None else not log.did_not_play,
                ),
            )
            for log, name in session.execute(query)
        ]
        source, dataset, namespace = "sportsdataverse", "nba_player_boxscores", "espn:nba"
    else:
        query = (
            select(NflLog, NflGame, NflAthlete.name, NflTeamOpportunity)
            .select_from(NflLog)
            .join(NflGame, NflLog.game_id == NflGame.game_id)
            .join(NflAthlete)
            .where(NflLog.season == season, NflLog.season_type == kind, NflGame.gameday <= as_of)
        )
        if q:
            query = query.where(NflAthlete.name.icontains(q, autoescape=True))
        rows = [
            (
                log.gsis_id,
                name,
                Observation(
                    log.game_id,
                    game.gameday,
                    log.stats,
                    log.position,
                    log.team,
                    team_counts=team_evidence(team),
                ),
            )
            for log, game, name, team in session.execute(join_team_opportunities(query))
        ]
        source, dataset, namespace = "nflverse", "weekly_stats", "nflverse:gsis"
    groups = {}
    for player, name, observation in rows:
        groups.setdefault(player, {"name": name, "observations": []})["observations"].append(
            observation
        )
    return groups, source, dataset, namespace


def list_trends(
    session,
    *,
    sport,
    season,
    kind,
    as_of,
    policy,
    q,
    position,
    role_label,
    production_label,
    sort,
    direction,
    limit,
    offset,
):
    groups, source, dataset, namespace = observation_groups(
        session, sport=sport, season=season, kind=kind, as_of=as_of, q=q, position=position
    )
    defense = sport == "NFL" and position == "D/ST"
    items = []
    for player, group in groups.items():
        result = calculate(group["observations"], sport, policy)
        if sport == "NFL" and not defense and result["position"] not in FANTASY_POSITIONS:
            continue
        if not (nba_matches if sport == "NBA" else matches_position)(result["position"], position):
            continue
        if role_label and result["role"]["label"] != role_label:
            continue
        if production_label and result["production"]["label"] != production_label:
            continue
        items.append(
            {"provider": namespace, "provider_player_id": player, "name": group["name"], **result}
        )
    items.sort(key=lambda item: (item["name"].casefold(), item["provider_player_id"]))
    if sort == "name":
        if direction == "desc":
            items.reverse()
    else:
        field = "role" if sort == "role_delta" else "production"
        known = [item for item in items if item[field]["absolute_delta"] is not None]
        unknown = [item for item in items if item[field]["absolute_delta"] is None]
        known.sort(key=lambda item: item[field]["absolute_delta"], reverse=direction == "desc")
        items = known + unknown
    return {
        "items": items[offset : offset + limit],
        "total": len(items),
        "limit": limit,
        "offset": offset,
        "sport": sport,
        "season": season,
        "season_type": kind,
        "as_of": as_of,
        "calculated_at": datetime.now(UTC),
        "rule_version": DEFENSE_RULE_VERSION if defense else RULE_VERSION,
        "source_status": freshness(session, source=source, dataset=dataset, scope=str(season)),
        "historical_caveat": (
            "As-of filters game dates in current corrected data; not a point-in-time archive"
        ),
        "interpretation": (
            "Descriptive sacks and interceptions per recorded team game"
            if defense
            else (
                "Descriptive opportunity and production changes; "
                "not predictions or injury explanations"
            )
        ),
    }
