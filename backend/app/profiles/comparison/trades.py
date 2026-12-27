from collections import Counter, defaultdict
from datetime import timedelta
from itertools import product
from math import fsum, isclose
from statistics import median

from sqlalchemy import func, select

from app.identities.models import AssetType
from app.nba.models import NbaLog
from app.players.models import Sport
from app.profiles import roster_service, service
from app.profiles.comparison.lineup import ACTIVE, nba_fit
from app.profiles.comparison.trade_schemas import (
    TradeCategory,
    TradePage,
    TradePartner,
    TradeSide,
    TradeSuggestion,
)
from app.profiles.historical.rules import RATES, category_result, nba_metric
from app.profiles.models import FantasyTeam
from app.profiles.research.service import statistical_keys

WINDOW_DAYS = 30
MIN_GAMES = 3
MIN_RIVALS = 3
MAX_SUGGESTIONS = 12


def active_entries(entries):
    return [
        entry
        for entry in entries
        if entry.slot_kind in ACTIVE and entry.asset_type == AssetType.ATHLETE
    ]


def recent_samples(session, season, through, asset_ids, settings, source):
    keys = statistical_keys(session, Sport.NBA, asset_ids)
    occurrences = Counter(keys.values())
    keys = {asset: key for asset, key in keys.items() if key and occurrences[key] == 1}
    filters = (
        NbaLog.season == season,
        NbaLog.espn_id.in_(keys.values()),
        NbaLog.season_type == "REG",
        NbaLog.did_not_play.is_(False),
    )
    through = session.scalar(
        select(func.max(NbaLog.gameday)).where(*filters, NbaLog.gameday <= through)
    )
    if through is None:
        return None, None, {}
    start = through - timedelta(days=WINDOW_DAYS - 1)
    rows = defaultdict(list)
    for key, stats in session.execute(
        select(NbaLog.espn_id, NbaLog.stats).where(*filters, NbaLog.gameday.between(start, through))
    ):
        rows[key].append((None, stats))
    samples = {
        asset: (
            len(rows[key]),
            {
                item["key"]: item
                for item in category_result(rows[key], settings, Sport.NBA, source)["categories"]
            },
        )
        for asset, key in keys.items()
        if len(rows[key]) >= MIN_GAMES
    }
    return start, through, samples


def observed(sample, unit):
    return sample["numerator"] is not None if unit == "percent" else sample["value"] is not None


def roster_values(assets, samples, units):
    values = {}
    threshold = max(1, (3 * len(assets) + 3) // 4)
    players = [samples[asset][1] for asset in set(assets) if asset in samples]
    for key, unit in units.items():
        rows = [player[key] for player in players if observed(player[key], unit)]
        if len(rows) < threshold:
            continue
        if unit == "percent":
            made = fsum(item["numerator"] / item["games_observed"] for item in rows)
            attempts = fsum(item["denominator"] / item["games_observed"] for item in rows)
            if attempts:
                values[key] = (100 * made / attempts, len(rows))
        else:
            value = fsum(item["value"] / item["games_observed"] for item in rows) / len(rows)
            values[key] = (value, len(rows))
    return values


def sides_value(outgoing, incoming, roster, samples, units):
    return roster_values(
        [entry.canonical_id for entry in roster if entry.id != outgoing.id]
        + [incoming.canonical_id],
        samples,
        units,
    )


def partner_needs(partner_id, baselines, settings):
    own = baselines[partner_id]
    needs = []
    for category in settings.categories:
        key = category.key
        rivals = [
            row[key][0]
            for team_id, row in baselines.items()
            if team_id != partner_id and key in row
        ]
        if key not in own or category.direction is None or len(rivals) < MIN_RIVALS:
            continue
        center = median(rivals)
        value = own[key][0]
        below_median = value < center if category.direction == "higher" else value > center
        if below_median:
            needs.append(key)
    return needs


def side(outgoing, incoming, before, after, moves, samples, units, settings, priorities):
    categories, improved, worsened, unknown = [], [], [], []
    outgoing_games, outgoing_stats = samples[outgoing.canonical_id]
    incoming_games, incoming_stats = samples[incoming.canonical_id]
    for category in settings.categories:
        key = category.key
        unit = units[key]
        old, before_players = before.get(key, (None, 0))
        new, after_players = after.get(key, (None, 0))
        if not (observed(outgoing_stats[key], unit) and observed(incoming_stats[key], unit)):
            new, after_players = None, 0
        categories.append(
            TradeCategory(
                key=key,
                before=old,
                after=new,
                direction=category.direction,
                unit=unit,
                before_players=before_players,
                after_players=after_players,
            )
        )
        if key not in priorities:
            continue
        if old is None or new is None or category.direction is None:
            unknown.append(key)
        elif not isclose(old, new, abs_tol=1e-9):
            (improved if (new > old) == (category.direction == "higher") else worsened).append(key)
    return TradeSide(
        sends=outgoing.name,
        receives=incoming.name,
        sends_games=outgoing_games,
        receives_games=incoming_games,
        slot_moves=moves,
        categories=categories,
        improved=improved,
        worsened=worsened,
        unknown=unknown,
    )


def trade_net(side):
    return len(side.improved) - len(side.worsened)


def evaluate_pairs(
    page, manager, partner, settings, samples, units, manager_baseline, partner_baseline
):
    for mine, theirs in product(manager, partner):
        manager_fit, manager_moves = nba_fit(settings, manager, mine, theirs)
        partner_fit, partner_moves = nba_fit(settings, partner, theirs, mine)
        states = {manager_fit.state, partner_fit.state}
        if "blocked" in states:
            page.blocked += 1
            continue
        if "review" in states or any(entry.canonical_id not in samples for entry in (mine, theirs)):
            page.incomplete += 1
            continue
        manager_after = sides_value(mine, theirs, manager, samples, units)
        partner_after = sides_value(theirs, mine, partner, samples, units)
        our_side = side(
            mine,
            theirs,
            manager_baseline,
            manager_after,
            manager_moves,
            samples,
            units,
            settings,
            page.priorities,
        )
        their_side = side(
            theirs,
            mine,
            partner_baseline,
            partner_after,
            partner_moves,
            samples,
            units,
            settings,
            page.partner_priorities,
        )
        if our_side.unknown or their_side.unknown:
            page.incomplete += 1
        elif trade_net(our_side) <= 0 or trade_net(their_side) <= 0:
            page.one_sided += 1
        else:
            page.items.append(TradeSuggestion(manager=our_side, partner=their_side))

    def sort_key(item):
        ours, theirs = trade_net(item.manager), trade_net(item.partner)
        return (
            -min(ours, theirs),
            -(ours + theirs),
            item.manager.sends.casefold(),
            item.partner.sends.casefold(),
        )

    page.items.sort(key=sort_key)
    page.total = len(page.items)
    page.items = page.items[:MAX_SUGGESTIONS]


def suggest(session, managed_id, snapshot_id, partner_id, priorities):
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
        raise service.InvalidProfile("Trade research requires saved NBA category settings")
    category_keys = [category.key for category in settings.categories]
    if priorities and set(priorities) - set(category_keys):
        raise service.InvalidProfile("Choose priorities from the saved league categories")
    teams = session.scalars(
        select(FantasyTeam)
        .where(FantasyTeam.league_season_id == managed.league.id)
        .order_by(FantasyTeam.name, FantasyTeam.id)
    ).all()
    my_team_id = managed.team.id
    rivals = {team.id: team for team in teams if team.id != my_team_id}
    if partner_id is not None and partner_id not in rivals:
        raise service.ProfileNotFound("Trade partner not found in this league")
    entries = roster_service.read_snapshot_entries(
        session, snapshot_id, Sport.NBA, [team.id for team in teams]
    )
    active = {team_id: active_entries(players) for team_id, players in entries.items()}
    ownership = Counter(entry.canonical_id for players in active.values() for entry in players)
    verified = {key for key, count in ownership.items() if key is not None and count == 1}
    fresh = roster.freshness == "fresh" and roster.ownership_coverage == "complete_league"
    partners = []
    for team_id, team in rivals.items():
        count = len(active[team_id])
        resolved = sum(entry.canonical_id in verified for entry in active[team_id])
        coverage = "unavailable"
        if fresh and resolved:
            coverage = "ready" if count == resolved else "partial"
        partners.append(
            TradePartner(
                team_id=team_id,
                name=team.name or "Unnamed team",
                coverage=coverage,
                players=count,
                resolved=resolved,
            )
        )
    page = TradePage(
        status="ready" if fresh else "needs_snapshot",
        partners=partners,
        priorities=list(dict.fromkeys(priorities or category_keys)),
        partner_priorities=[],
        items=[],
    )
    if not fresh or partner_id is None:
        return page
    if not active[partner_id]:
        return page
    start, through, samples = recent_samples(
        session,
        managed.league.season,
        snapshot.source_as_of.date(),
        verified,
        settings,
        snapshot.source,
    )
    page.from_date, page.through_date = start, through
    if not samples:
        page.status = "no_games"
        return page
    units = {
        key: "percent" if nba_metric(key, snapshot.source) in RATES else "per_game"
        for key in category_keys
    }
    baselines = {
        team_id: roster_values([entry.canonical_id for entry in players], samples, units)
        for team_id, players in active.items()
    }
    needs = partner_needs(partner_id, baselines, settings)
    page.partner_priorities = needs or category_keys
    page.partner_priority_source = "below_median" if needs else "all_categories"
    evaluate_pairs(
        page,
        active[my_team_id],
        active[partner_id],
        settings,
        samples,
        units,
        baselines[my_team_id],
        baselines[partner_id],
    )
    return page
