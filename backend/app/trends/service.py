from datetime import UTC, datetime

from sqlalchemy import select

from app.imports.service import freshness
from app.nba.models import NbaAthlete, NbaLog
from app.nfl.models import NflAthlete, NflGame, NflLog
from app.trends.calculation import RULE_VERSION, Observation, calculate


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
    if sport == "NBA":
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
                    log.position,
                    log.team,
                    None if log.did_not_play is None else not log.did_not_play,
                ),
            )
            for log, name in session.execute(query)
        ]
        source, dataset, namespace = "sportsdataverse", "nba_player_boxscores", "espn:nba"
    else:
        query = (
            select(NflLog, NflGame, NflAthlete.name)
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
                Observation(log.game_id, game.gameday, log.stats, log.position, log.team),
            )
            for log, game, name in session.execute(query)
        ]
        source, dataset, namespace = "nflverse", "weekly_stats", "nflverse:gsis"
    groups = {}
    for player, name, observation in rows:
        groups.setdefault(player, {"name": name, "observations": []})["observations"].append(
            observation
        )
    items = []
    for player, group in groups.items():
        result = calculate(group["observations"], sport, policy)
        if position and result["position"] != position:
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
        "rule_version": RULE_VERSION,
        "source_status": freshness(session, source=source, dataset=dataset, scope=str(season)),
        "historical_caveat": (
            "As-of filters game dates in current corrected data; not a point-in-time archive"
        ),
        "interpretation": (
            "Descriptive opportunity and production changes; not predictions or injury explanations"
        ),
    }
