from app.identities.models import AssetType
from app.players.models import Sport
from app.profiles import roster_service, service
from app.profiles.comparison.checks import transaction_checks
from app.profiles.comparison.lineup import ACTIVE, nba_fit
from app.profiles.comparison.schemas import Check, Replacement, ReplacementPage
from app.profiles.comparison.service import category_impacts, difference, remaining_roster_rows
from app.profiles.historical import rules
from app.profiles.historical import service as history
from app.profiles.research import service as research


def observations(session, key, season, date_from, date_to):
    if key is None:
        return []
    rows, _ = history.historical_rows(
        session, Sport.NBA, AssetType.ATHLETE, key, season, "REG", date_from, date_to
    )
    return rows


def per_game(value, games):
    return value / games if value is not None and games else None


def ordered_replacements(items):
    def order(item):
        known = not item.unknown and all(check.state != "blocked" for check in item.checks)
        verified = any(check.key == "slot" and check.state == "verified" for check in item.checks)
        rankable = known and verified
        return (
            not rankable,
            len(item.worsened) - len(item.improved),
            -len(item.improved),
            item.name.casefold(),
            item.asset_id,
        )

    items.sort(key=order)
    for index, item in enumerate(items, 1):
        if order(item)[0]:
            break
        item.rank = index
    return items


def rank(session, managed_id, snapshot_id, drop_id, offset, priorities, date_from, date_to):
    if date_from is not None and date_to is not None and date_from > date_to:
        raise service.InvalidProfile("Start date must be on or before end date")
    roster = roster_service.read_roster(session, managed_id)
    if roster.snapshot is None or roster.snapshot.id != snapshot_id:
        raise service.ProfileConflict("The current roster changed. Reload My Teams.")
    league = service.get_managed_team(session, managed_id).league
    settings = roster.settings_version.settings
    if (
        league.sport != Sport.NBA
        or settings.scoring_format != "categories"
        or not settings.categories
    ):
        raise service.InvalidProfile("Replacement ranking requires saved NBA category settings")
    category_keys = [entry.key for entry in settings.categories]
    if priorities and set(priorities) - set(category_keys):
        raise service.InvalidProfile("Choose priorities from the saved league categories")
    priorities = list(dict.fromkeys(priorities or category_keys))
    outgoing = next((item for item in roster.entries if item.canonical_id == drop_id), None)
    if outgoing is None or outgoing.slot_kind not in ACTIVE:
        raise service.InvalidProfile("Choose an active or bench player from this roster")
    context = research.read_context(session, managed_id, offset, snapshot_id)
    page = ReplacementPage(
        provider_status=context.provider_status,
        observed_at=context.provider_observed_at,
        next_offset=context.next_offset,
        priorities=priorities,
        outgoing_games=0,
        items=[],
    )
    if context.provider_status != "checked":
        return page
    outgoing_key = next(
        (entry.statistical_key for entry in context.entries if entry.asset_id == drop_id), None
    )
    removed = observations(session, outgoing_key, context.season, date_from, date_to)
    page.outgoing_games = len(removed)
    source = roster.snapshot.source
    lost = rules.category_result(removed, settings, Sport.NBA, source)["categories"]
    remaining = remaining_roster_rows(session, roster, outgoing, context.season, date_from, date_to)
    items = []
    for candidate in context.entries:
        if (
            candidate.status not in ("available", "waivers")
            or candidate.asset_type != AssetType.ATHLETE
        ):
            continue
        rows = observations(session, candidate.statistical_key, context.season, date_from, date_to)
        gained = rules.category_result(rows, settings, Sport.NBA, source)["categories"]
        categories = category_impacts(gained, lost, remaining, settings, source)
        improved, worsened, unknown = [], [], []
        for impact in categories:
            if impact.unit == "total":
                impact.gained = per_game(impact.gained, len(rows))
                impact.lost = per_game(impact.lost, len(removed))
                impact.change = difference(impact.gained, impact.lost)
            if impact.key not in priorities:
                continue
            delta = impact.roster_change if impact.unit == "percent" else impact.change
            if delta is None or impact.direction is None:
                unknown.append(impact.key)
            elif abs(delta) > 1e-9:
                (improved if (delta > 0) == (impact.direction == "higher") else worsened).append(
                    impact.key
                )
        fit, moves = nba_fit(settings, roster.entries, outgoing, candidate)
        constraints = [fit, *transaction_checks(settings, roster.waiver_state, candidate.status)]
        if unknown:
            constraints.append(
                Check(
                    key="scoring",
                    state="review",
                    detail="Some priority category evidence is missing",
                )
            )
        items.append(
            Replacement(
                asset_id=candidate.asset_id,
                name=candidate.name,
                availability=candidate.status,
                checks=constraints,
                slot_moves=moves,
                games=len(rows),
                from_date=rows[-1][0]["gameday"] if rows else None,
                through_date=rows[0][0]["gameday"] if rows else None,
                categories=categories,
                improved=improved,
                worsened=worsened,
                unknown=unknown,
            )
        )
    page.items = ordered_replacements(items)
    return page
