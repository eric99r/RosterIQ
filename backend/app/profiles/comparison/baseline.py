"""Estimate remaining NBA production for two rosters against a shared calendar."""

from collections import Counter
from datetime import UTC, datetime, timedelta
from math import fsum

from sqlalchemy import select

from app.nba.schedule import EASTERN
from app.players.models import Sport
from app.profiles import roster_service, service
from app.profiles.comparison.baseline_schemas import BaselineTeam, MatchupBaseline, MatchupOpponent
from app.profiles.comparison.lineup import ACTIVE
from app.profiles.comparison.production import recent_samples
from app.profiles.comparison.schemas import Check
from app.profiles.comparison.service import production_rate
from app.profiles.comparison.starts import (
    SAME_DAY_LOCKS,
    assigned_starters,
    estimate_calendar,
    player_teams,
    starter_slots,
)
from app.profiles.historical.rules import RATES, nba_metric
from app.profiles.models import FantasyTeam

STANDARD_STATS = {
    "field_goal_pct",
    "free_throw_pct",
    "three_point_field_goals_made",
    "points",
    "rebounds",
    "assists",
    "steals",
    "blocks",
    "turnovers",
}


def planned_starts(entries, slots, teams, calendar):
    starts = Counter()
    for playing in calendar.values():
        available = [entry for entry in entries if teams[entry.canonical_id] in playing]
        starts.update(entry.canonical_id for entry in assigned_starters(slots, available))
    return starts


def totals(name, starts, samples, metrics):
    result = BaselineTeam(name=name, starts=sum(starts.values()), totals={}, missing_categories=[])
    for key, metric in metrics.items():
        values, attempts = [], []
        for asset, games in starts.items():
            sample = samples.get(asset)
            rate = production_rate(sample[1][key]) if sample else None
            if (
                rate is None
                or rate["value"] is None
                or (metric in RATES and rate["attempts"] is None)
            ):
                break
            values.append(rate["value"] * games)
            if metric in RATES:
                attempts.append(rate["attempts"] * games)
        else:
            result.totals[metric] = round(fsum(values), 6)
            if metric in RATES:
                result.totals[f"{metric}_attempts"] = round(fsum(attempts), 6)
            continue
        result.missing_categories.append(metric)
    return result


def review(output, key, detail):
    output.status = "needs_evidence"
    output.checks.append(Check(key=key, state="review", detail=detail))
    return output


def estimate(
    session, managed_id, snapshot_id, opponent_id, date_from, date_to, drop_id, available_on
):
    roster = roster_service.read_roster(session, managed_id)
    snapshot = roster.snapshot
    if snapshot is None or snapshot.id != snapshot_id:
        raise service.ProfileConflict("The current roster changed. Reload My Teams.")
    managed = service.get_managed_team(session, managed_id)
    settings = roster.settings_version.settings
    if managed.league.sport != Sport.NBA or settings.scoring_format != "categories":
        raise service.InvalidProfile("Remaining production requires an NBA category league")

    team_id = managed.team.id
    others = {
        team.id: team.name or "Unnamed team"
        for team in session.scalars(
            select(FantasyTeam)
            .where(FantasyTeam.league_season_id == managed.league.id, FantasyTeam.id != team_id)
            .order_by(FantasyTeam.name, FantasyTeam.id)
        )
    }
    if opponent_id is not None and opponent_id not in others:
        raise service.ProfileNotFound("Opponent not found in this league")
    entries = roster_service.read_snapshot_entries(
        session,
        snapshot_id,
        Sport.NBA,
        [team_id, *others],
    )
    active = {
        key: [entry for entry in rows if entry.slot_kind in ACTIVE] for key, rows in entries.items()
    }
    output = MatchupBaseline(
        status="choose_opponent",
        opponents=[
            MatchupOpponent(id=key, name=name, roster_available=bool(active[key]))
            for key, name in others.items()
        ],
        checks=[],
    )
    if roster.freshness != "fresh" or roster.ownership_coverage != "complete_league":
        return review(
            output, "snapshot", "Sync a fresh league-wide roster to estimate remaining production"
        )
    if opponent_id is None:
        return output
    if date_from is None or date_to is None or date_from > date_to:
        raise service.InvalidProfile("Choose a valid matchup date range")

    own, opponent = active[team_id], active[opponent_id]
    if not own or not opponent:
        return review(output, "roster", "Both teams need a saved active or bench roster")
    slots = starter_slots(settings)
    if (
        not slots
        or any(not slot.eligible_positions for slot in slots)
        or any(not entry.eligible_positions for entry in (*own, *opponent))
    ):
        return review(output, "positions", "Starting slots or player eligibility are incomplete")
    locks = settings.lineup_locks.mode if settings.lineup_locks else None
    if locks in ("weekly", "other"):
        return review(output, "locks", "This estimate needs daily lineup changes")
    if locks is None:
        output.checks.append(
            Check(key="locks", state="review", detail="Confirm the league’s lineup locks")
        )
    outgoing = next((player for player in own if player.canonical_id == drop_id), None)
    if drop_id is not None and outgoing is None:
        raise service.InvalidProfile("Choose an active or bench drop from this roster")

    now = datetime.now(UTC)
    today = now.astimezone(EASTERN).date()
    first = max(date_from, today)
    if first > date_to:
        return review(output, "dates", "There are no eligible future dates in this matchup")
    assets = [entry.canonical_id for entry in (*own, *opponent)]
    if None in assets or len(set(assets)) != len(assets):
        return review(output, "identity", "Some roster players lack an unambiguous identity")
    teams = player_teams(session, managed.league.season, assets, today)
    if any(not teams.get(asset) for asset in assets):
        return review(output, "teams", "The professional team is unknown for one or more players")
    today_block = (
        "Confirm per-game lineup locks before counting today's starts"
        if locks not in SAME_DAY_LOCKS
        else None
    )
    calendar, missing, first, same_day = estimate_calendar(
        session, managed.league.season, set(teams.values()), first, date_to, now, today_block
    )
    if same_day:
        output.checks.append(same_day)
    if calendar is None:
        if not missing:
            return review(output, "dates", "There are no verified dates left in this matchup")
        return review(
            output,
            "calendar",
            f"Imported calendar does not span the matchup for {', '.join(missing)}",
        )
    move_date = max(first, available_on or (today + timedelta(days=1)))
    before = {day: playing for day, playing in calendar.items() if day < move_date}
    after = {day: playing for day, playing in calendar.items() if day >= move_date}
    # Match the start-estimate rule after the hypothetical move date. The drop
    # can start only if everyone else can retain their feasible starts.
    after_order = [player for player in own if player is not outgoing] + (
        [outgoing] if outgoing else []
    )
    own_counts = planned_starts(own, slots, teams, before)
    own_counts.update(planned_starts(after_order, slots, teams, after))
    opponent_counts = planned_starts(opponent, slots, teams, calendar)
    sample_from, sample_through, samples = recent_samples(
        session,
        managed.league.season,
        today,
        set(own_counts) | set(opponent_counts),
        settings,
        snapshot.source,
    )
    metrics = {
        category.key: metric
        for category in settings.categories or []
        if (metric := nba_metric(category.key, snapshot.source)) in STANDARD_STATS
    }
    output.status = "estimated"
    output.from_date, output.through_date = first, date_to
    output.sample_from, output.sample_through = sample_from, sample_through
    output.own = totals(managed.team.name or "Your roster", own_counts, samples, metrics)
    output.opponent = totals(others[opponent_id], opponent_counts, samples, metrics)
    return output
