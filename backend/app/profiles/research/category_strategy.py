from collections import defaultdict
from datetime import timedelta
from statistics import median

from sqlalchemy import and_, func, select

from app.identities.models import ProviderIdentity
from app.nba.models import NbaLog
from app.players.models import Sport
from app.profiles import roster_service, service
from app.profiles.historical.rules import category_result
from app.profiles.research.schemas import (
    CategoryGuide,
    CategoryStrategy,
    PositionPlayer,
    PositionStat,
)
from app.profiles.research.service import statistical_keys
from app.profiles.roster_models import RosterEntry, SnapshotTeam

WINDOW_DAYS = 30
MIN_GAMES = 3
MIN_RIVALS = 3


def snapshot_assets(session, snapshot_id):
    by_team = defaultdict(list)
    for team_id, asset_id in session.execute(
        select(SnapshotTeam.team_id, ProviderIdentity.asset_id)
        .join(RosterEntry, RosterEntry.snapshot_team_id == SnapshotTeam.id)
        .outerjoin(
            ProviderIdentity,
            and_(
                ProviderIdentity.provider == RosterEntry.provider,
                ProviderIdentity.provider_player_id == RosterEntry.provider_player_id,
                ProviderIdentity.sport == Sport.NBA,
                ProviderIdentity.asset_type == RosterEntry.asset_type,
                ProviderIdentity.provenance != "players API",
            ),
        )
        .where(
            SnapshotTeam.snapshot_id == snapshot_id,
            RosterEntry.slot_kind.in_(("starter", "bench")),
        )
    ):
        by_team[team_id].append(asset_id)
    return by_team


def team_categories(members, samples, categories):
    # Require at least two contributors and 75% verified coverage per category.
    threshold = max(2, (3 * len(members) + 3) // 4)
    result = {}
    for category in categories:
        observed = [
            samples[key][category.key]
            for key in set(members)
            if key in samples and samples[key][category.key]["value"] is not None
        ]
        if len(observed) < threshold:
            continue
        unit = observed[0]["unit"]
        if unit == "percent":
            made = sum(entry["numerator"] for entry in observed)
            attempts = sum(entry["denominator"] for entry in observed)
            value = 100 * made / attempts
        else:
            value = sum(entry["value"] / entry["games_observed"] for entry in observed) / len(
                observed
            )
        result[category.key] = (value, unit, len(observed))
    return result


def guidance(value, rivals, direction):
    if len(rivals) < MIN_RIVALS or direction is None:
        return "insufficient"
    better = sum((value > other) if direction == "higher" else (value < other) for other in rivals)
    percentile = (better + sum(value == other for other in rivals) / 2) / len(rivals)
    if percentile >= 2 / 3:
        return "strength"
    if percentile < 1 / 3:
        return "needs_support"
    return "competitive"


def player_categories(roster, samples, keys, rows):
    players = []
    for entry in roster.entries:
        if entry.slot_kind not in ("starter", "bench") or entry.canonical_id not in samples:
            continue
        sample = samples[entry.canonical_id]
        stats = []
        for category in sample.values():
            value = category["value"]
            if value is not None and category["unit"] == "total":
                value /= category["games_observed"]
            stats.append(
                PositionStat(
                    key=category["key"],
                    unit=category["unit"],
                    value=value,
                    attempts=category["denominator"],
                )
            )
        players.append(
            PositionPlayer(
                entry_id=entry.id, games=len(rows[keys[entry.canonical_id]]), categories=stats
            )
        )
    return players


def read_strategy(session, managed_id, snapshot_id):
    roster = roster_service.read_roster(session, managed_id)
    snapshot, version = roster.snapshot, roster.settings_version
    if snapshot is None or snapshot.id != snapshot_id:
        raise service.ProfileConflict("The current roster changed. Reload My Teams.")
    managed = service.get_managed_team(session, managed_id)
    settings = version.settings
    if managed.league.sport != Sport.NBA or settings.scoring_format != "categories":
        raise service.InvalidProfile("Category strategy requires saved NBA category settings")
    result = CategoryStrategy(
        status="needs_rosters",
        from_date=None,
        through_date=None,
        roster_players=sum(entry.slot_kind in ("starter", "bench") for entry in roster.entries),
        categories=[],
        players=[],
    )
    if roster.freshness != "fresh" or roster.ownership_coverage != "complete_league":
        return result

    result.status = "needs_games"
    teams = snapshot_assets(session, snapshot_id)
    keys = statistical_keys(
        session, Sport.NBA, {asset for ids in teams.values() for asset in ids if asset}
    )
    log_filter = (
        NbaLog.season == managed.league.season,
        NbaLog.espn_id.in_([key for key in keys.values() if key]),
        NbaLog.season_type == "REG",
        NbaLog.did_not_play.is_(False),
    )
    through = session.scalar(
        select(func.max(NbaLog.gameday)).where(
            *log_filter, NbaLog.gameday <= snapshot.source_as_of.date()
        )
    )
    if through is None:
        return result

    start = through - timedelta(days=WINDOW_DAYS - 1)
    rows = defaultdict(list)
    for key, stats in session.execute(
        select(NbaLog.espn_id, NbaLog.stats).where(
            *log_filter, NbaLog.gameday.between(start, through)
        )
    ):
        rows[key].append((None, stats))
    samples = {
        asset: {
            category["key"]: category
            for category in category_result(rows[key], settings, Sport.NBA, snapshot.source)[
                "categories"
            ]
        }
        for asset, key in keys.items()
        if key is not None and len(rows[key]) >= MIN_GAMES
    }
    categories = settings.categories or []
    own = team_categories(teams.pop(managed.team.id, []), samples, categories)
    peers = [team_categories(members, samples, categories) for members in teams.values()]
    result.status = "analyzed"
    result.from_date, result.through_date = start, through
    result.players = player_categories(roster, samples, keys, rows)
    for category in categories:
        key = category.key
        comparable = [team[key] for team in peers if key in team]
        rivals = [value for value, _, _ in comparable]
        value, unit, contributors = own.get(
            key, (None, comparable[0][1] if comparable else None, 0)
        )
        result.categories.append(
            CategoryGuide(
                key=key,
                unit=unit,
                team_value=value,
                league_median=median(rivals) if len(rivals) >= MIN_RIVALS else None,
                contributors=contributors,
                comparable_teams=len(rivals),
                guidance=guidance(value, rivals, category.direction)
                if value is not None
                else "insufficient",
            )
        )
    return result
