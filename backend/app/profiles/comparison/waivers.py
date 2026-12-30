"""Evaluate one provider page against all verified NBA starters and bench players."""

from collections import Counter
from math import isclose

from sqlalchemy import select

from app.identities.models import AssetType
from app.players.models import Sport
from app.profiles import roster_service, service
from app.profiles.comparison import trades
from app.profiles.comparison.checks import transaction_checks
from app.profiles.comparison.lineup import nba_fit
from app.profiles.comparison.production import recent_samples
from app.profiles.comparison.schemas import WaiverPage, WaiverProduction, WaiverSwap
from app.profiles.comparison.service import production_rate, roster_rate
from app.profiles.research import service as research
from app.profiles.roster_models import SnapshotTeam


def shooting_base(entries, outgoing, samples, key):
    # Use actual attempts for the move, as in the add/drop preview. Never
    # treat a missing roster member as a zero-attempt shooter.
    base = {"numerator": 0, "denominator": 0}
    for entry in entries:
        if entry.id == outgoing.id:
            continue
        if entry.canonical_id not in samples:
            return None
        row = samples[entry.canonical_id][1][key]
        if row["numerator"] is None:
            return None
        for field in base:
            base[field] += row[field]
    return base


def impact(entries, outgoing, incoming, samples, settings):
    gained_games, gained = samples[incoming.asset_id]
    lost_games, lost = samples[outgoing.canonical_id]
    improved, worsened, unknown = [], [], []
    for category in settings.categories:
        key = category.key
        add, drop = gained[key], lost[key]
        if add["unit"] == "percent":
            base = shooting_base(entries, outgoing, samples, key)
            before = roster_rate(base, drop) if base else None
            after = roster_rate(base, add) if base else None
        else:
            before = drop["value"] / lost_games if drop["value"] is not None else None
            after = add["value"] / gained_games if add["value"] is not None else None
        if before is None or after is None or category.direction is None:
            unknown.append(key)
        elif not isclose(before, after, abs_tol=1e-9):
            better = (after > before) == (category.direction == "higher")
            (improved if better else worsened).append(key)
    return improved, worsened, unknown


def net(item, focus):
    return len(focus.intersection(item.improved)) - len(focus.intersection(item.worsened))


def best_swaps(page, candidates, roster, samples):
    settings = roster.settings_version.settings
    focus, needs = set(page.priorities), set(page.needs)

    def order(item):
        return (
            -net(item, focus),
            -net(item, needs),
            len(item.worsened) - len(item.improved),
            len(item.unknown),
            len(item.slot_moves),
            item.add_name.casefold(),
            item.drop_name.casefold(),
            item.add_id,
            item.drop_id,
        )

    drops = [
        entry for entry in trades.active_entries(roster.entries) if entry.canonical_id in samples
    ]
    for incoming in candidates:
        checks = transaction_checks(settings, roster.waiver_state, incoming.status)
        if incoming.asset_id not in samples or any(c.state == "blocked" for c in checks):
            continue
        choices = []
        for outgoing in drops:
            fit, moves = nba_fit(settings, roster.entries, outgoing, incoming)
            if fit.state != "verified":
                continue
            improved, worsened, unknown = impact(
                roster.entries, outgoing, incoming, samples, settings
            )
            if focus.intersection(unknown):
                continue
            gained = samples[incoming.asset_id][1]
            lost = samples[outgoing.canonical_id][1]
            swap = WaiverSwap(
                add_id=incoming.asset_id,
                add_name=incoming.name,
                drop_id=outgoing.canonical_id,
                drop_name=outgoing.name,
                availability=incoming.status,
                positions=incoming.eligible_positions,
                add_games=samples[incoming.asset_id][0],
                drop_games=samples[outgoing.canonical_id][0],
                improved=improved,
                worsened=worsened,
                unknown=unknown,
                checks=checks,
                slot_moves=moves,
                categories=[
                    WaiverProduction(
                        stat=stat["stat"],
                        added_rate=production_rate(stat),
                        dropped_rate=production_rate(lost[key]),
                    )
                    for key, stat in gained.items()
                ],
            )
            if net(swap, focus) > 0:
                choices.append(swap)
        if choices:
            page.items.append(min(choices, key=order))
    page.items.sort(key=order)


def rank(session, managed_id, snapshot_id, offset, priorities):
    roster = roster_service.read_roster(session, managed_id)
    snapshot = roster.snapshot
    if snapshot is None or snapshot.id != snapshot_id:
        raise service.ProfileConflict("The current roster changed. Reload My Teams.")
    managed = service.get_managed_team(session, managed_id)
    settings = roster.settings_version.settings
    if (
        managed.league.sport != Sport.NBA
        or settings.scoring_format != "categories"
        or not settings.categories
    ):
        raise service.InvalidProfile("Waiver rankings require saved NBA category settings")
    keys = [category.key for category in settings.categories]
    if priorities and set(priorities) - set(keys):
        raise service.InvalidProfile("Choose priorities from the saved league categories")
    if settings.scoring_modifiers:
        raise service.InvalidProfile("Waiver rankings cannot apply custom scoring modifiers")
    context = research.read_context(session, managed_id, offset, snapshot_id)
    page = WaiverPage(
        status=context.provider_status,
        observed_at=context.provider_observed_at,
        next_offset=context.next_offset,
    )
    if page.status != "checked":
        return page
    team_ids = session.scalars(
        select(SnapshotTeam.team_id).where(SnapshotTeam.snapshot_id == snapshot_id)
    ).all()
    entries = roster_service.read_snapshot_entries(session, snapshot_id, Sport.NBA, team_ids)
    active = {team: trades.active_entries(players) for team, players in entries.items()}
    ownership = Counter(entry.canonical_id for players in entries.values() for entry in players)
    verified = {key for key, count in ownership.items() if key is not None and count == 1}
    candidates = [
        entry
        for entry in context.entries
        if entry.status in ("available", "waivers")
        and entry.asset_type == AssetType.ATHLETE
        and entry.asset_id not in ownership
    ]
    page.candidates = len(candidates)
    page.from_date, page.through_date, samples = recent_samples(
        session,
        context.season,
        snapshot.source_as_of.date(),
        verified | {item.asset_id for item in candidates},
        settings,
        snapshot.source,
        anchor_ids=verified,
    )
    if not samples or not verified.intersection(samples):
        page.status = "no_games"
        return page
    _, baselines = trades.league_baselines(active, samples, settings, snapshot.source)
    page.needs = trades.partner_needs(managed.team.id, baselines, settings)
    page.priority_source = (
        "saved" if priorities else "below_median" if page.needs else "all_categories"
    )
    page.priorities = list(dict.fromkeys(priorities or page.needs or keys))
    best_swaps(page, candidates, roster, samples)
    return page
