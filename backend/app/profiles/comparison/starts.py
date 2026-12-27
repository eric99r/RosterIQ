"""Conservative per-date starting-slot estimates from the saved NBA calendar."""

from collections import defaultdict
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, or_, select

from app.nba.models import NbaGame, NbaLog
from app.players.models import Sport
from app.profiles import roster_service, service
from app.profiles.comparison.checks import transaction_checks
from app.profiles.comparison.lineup import ACTIVE, nba_fit, permits
from app.profiles.comparison.schemas import Check
from app.profiles.comparison.start_schemas import StartDay, StartEstimate
from app.profiles.research import service as research

PHASES = ("REG", "POST")


def assigned_starters(slots, roster):
    """Maximize eligible starts, preserving priority in roster order."""
    assigned = {}

    def assign(player, seen):
        for index, slot in enumerate(slots):
            if index in seen or not permits(slot, player.eligible_positions):
                continue
            seen.add(index)
            if index not in assigned or assign(assigned[index], seen):
                assigned[index] = player
                return True
        return False

    for player in roster:
        assign(player, set())
    return list(assigned.values())


def available_slot(slots, roster, candidate):
    """Can the candidate start without reducing the number of other starts?"""
    return any(player is candidate for player in assigned_starters(slots, [*roster, candidate]))


def starter_slots(settings):
    return [
        slot
        for slot in settings.roster_slots or []
        if slot.kind == "starter"
        for _ in range(slot.count)
    ]


def player_teams(session, season, assets, today):
    keys = research.statistical_keys(session, Sport.NBA, {key for key in assets if key is not None})
    codes = latest_teams(session, season, [key for key in keys.values() if key], today)
    return {asset: codes.get(key) for asset, key in keys.items()}


def latest_teams(session, season, keys, today):
    rows = session.execute(
        select(NbaLog.espn_id, NbaLog.team)
        .where(
            NbaLog.season == season,
            NbaLog.espn_id.in_(keys),
            NbaLog.season_type.in_(PHASES),
            NbaLog.gameday <= today,
        )
        .order_by(NbaLog.gameday.desc(), NbaLog.game_id.desc())
    )
    teams = {}
    for key, team in rows:
        teams.setdefault(key, team)
    return teams


def team_calendar(session, season, codes, start, end):
    bounds = {}
    # Count only dates from the imported calendar. Each team's observed date
    # range must span the requested window before an off-day can be inferred.
    for column in (NbaGame.home_team, NbaGame.away_team):
        for code, first, last in session.execute(
            select(column, func.min(NbaGame.gameday), func.max(NbaGame.gameday))
            .where(NbaGame.season == season, NbaGame.season_type.in_(PHASES), column.in_(codes))
            .group_by(column)
        ):
            previous = bounds.get(code, (first, last))
            bounds[code] = min(first, previous[0]), max(last, previous[1])
    missing = sorted(
        code
        for code in codes
        if code not in bounds or bounds[code][0] > start or bounds[code][1] < end
    )
    if missing:
        return None, missing
    by_day = defaultdict(set)
    for day, home, away in session.execute(
        select(NbaGame.gameday, NbaGame.home_team, NbaGame.away_team).where(
            NbaGame.season == season,
            NbaGame.season_type.in_(PHASES),
            NbaGame.gameday.between(start, end),
            NbaGame.status == "scheduled",
            or_(NbaGame.home_team.in_(codes), NbaGame.away_team.in_(codes)),
        )
    ):
        by_day[day].update((home, away))
    return by_day, []


def start_state(player, team, playing, slots, incumbents):
    if team not in playing:
        return "off"
    return "fits" if available_slot(slots, incumbents, player) else "full"


def estimate(
    session, managed_id, snapshot_id, add_id, drop_id, offset, date_from, date_to, available_on
):
    if add_id == drop_id or date_from > date_to:
        raise service.InvalidProfile("Choose two different players and a valid matchup date range")
    roster = roster_service.read_roster(session, managed_id)
    if roster.snapshot is None or roster.snapshot.id != snapshot_id:
        raise service.ProfileConflict("The current roster changed. Reload My Teams.")
    managed = service.get_managed_team(session, managed_id)
    settings = roster.settings_version.settings
    if managed.league.sport != Sport.NBA or settings.scoring_format != "categories":
        raise service.InvalidProfile("Start estimates require an NBA category league")

    output = StartEstimate(status="needs_evidence", checks=[], days=[])
    if roster.freshness != "fresh" or roster.ownership_coverage != "complete_league":
        output.checks = [
            Check(key="snapshot", state="review", detail="Sync a fresh league-wide roster")
        ]
        return output
    context = research.read_context(session, managed_id, offset, snapshot_id)
    incoming = next(
        (
            entry
            for entry in context.entries
            if entry.asset_id == add_id and entry.status in ("available", "waivers")
        ),
        None,
    )
    if context.provider_status != "checked" or incoming is None:
        output.checks = [
            Check(
                key="availability",
                state="review",
                detail="Pickup availability changed or could not be verified",
            )
        ]
        return output
    outgoing = next((entry for entry in roster.entries if entry.canonical_id == drop_id), None)
    if outgoing is None or outgoing.slot_kind not in ACTIVE:
        raise service.InvalidProfile("Choose an active or bench player from this roster")

    fit, _ = nba_fit(settings, roster.entries, outgoing, incoming)
    output.checks = [fit, *transaction_checks(settings, roster.waiver_state, incoming.status)]
    if any(check.state == "blocked" for check in output.checks):
        output.status = "blocked"
        return output
    if fit.state != "verified":
        return output
    locks = settings.lineup_locks.mode if settings.lineup_locks else None
    if locks in ("weekly", "other"):
        output.checks.append(
            Check(
                key="locks",
                state="review",
                detail="Daily slot estimates require daily lineup changes",
            )
        )
        return output
    if locks is None:
        output.checks.append(
            Check(
                key="locks",
                state="review",
                detail="Confirm the league’s lineup locks before using these starts",
            )
        )
    if incoming.status == "waivers" and available_on is None:
        output.status = "needs_waiver_date"
        output.checks.append(
            Check(
                key="waiver_date",
                state="review",
                detail="Enter the first date the pickup can start if the waiver clears",
            )
        )
        return output

    today = datetime.now(UTC).date()
    start = max(date_from, today + timedelta(days=1), available_on or date_from)
    output.effective_on = start
    output.checks.append(
        Check(
            key="same_day",
            state="review",
            detail="Same-day games are excluded because tipoff times are unavailable",
        )
    )
    if start > date_to:
        output.status, output.pickup_starts, output.drop_starts = "estimated", 0, 0
        return output
    slots = starter_slots(settings)
    incumbents = [
        entry for entry in roster.entries if entry.id != outgoing.id and entry.slot_kind in ACTIVE
    ]
    if (
        not slots
        or any(not slot.eligible_positions for slot in slots)
        or any(not entry.eligible_positions for entry in (*incumbents, outgoing, incoming))
    ):
        output.checks.append(
            Check(
                key="positions",
                state="review",
                detail="Starting slots or player eligibility are incomplete",
            )
        )
        return output

    assets = [entry.canonical_id for entry in (*incumbents, outgoing)] + [incoming.asset_id]
    teams = player_teams(session, context.season, assets, today)
    if any(not teams.get(asset) for asset in assets):
        output.checks.append(
            Check(
                key="teams",
                state="review",
                detail="The professional team is unknown for one or more lineup players",
            )
        )
        return output
    calendar, missing = team_calendar(session, context.season, set(teams.values()), start, date_to)
    if calendar is None:
        output.checks.append(
            Check(
                key="calendar",
                state="review",
                detail=f"Imported calendar does not span the matchup for {', '.join(missing)}",
            )
        )
        return output

    output.pickup_team = teams[incoming.asset_id]
    output.drop_team = teams[outgoing.canonical_id]
    for day, playing in sorted(calendar.items()):
        active = [entry for entry in incumbents if teams[entry.canonical_id] in playing]
        pickup = start_state(incoming, teams[incoming.asset_id], playing, slots, active)
        drop = start_state(outgoing, teams[outgoing.canonical_id], playing, slots, active)
        if pickup != "off" or drop != "off":
            output.days.append(StartDay(date=day, pickup=pickup, drop=drop))
    output.status = "estimated"
    output.pickup_starts = sum(day.pickup == "fits" for day in output.days)
    output.drop_starts = sum(day.drop == "fits" for day in output.days)
    return output
