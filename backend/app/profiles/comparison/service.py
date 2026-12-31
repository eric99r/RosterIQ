from datetime import UTC, datetime

from sqlalchemy import or_, select

from app.identities.models import AssetType, FantasyAsset
from app.nba.models import NbaGame
from app.nfl.models import NflGame
from app.players.models import Sport
from app.profiles import roster_service, service
from app.profiles.comparison import checks
from app.profiles.comparison.lineup import nba_fit
from app.profiles.comparison.schemas import AddDropComparison, CategoryImpact, Check, Sample
from app.profiles.historical import rules
from app.profiles.historical import service as history
from app.profiles.research import service as research


def schedule(session, sport, season, team):
    model = NbaGame if sport == Sport.NBA else NflGame
    scheduled = (
        (model.status == "scheduled",)
        if model is NbaGame
        else (model.home_score.is_(None), model.away_score.is_(None))
    )
    return [
        {
            "date": game.gameday,
            "opponent": game.away_team if game.home_team == team else game.home_team,
            "season_type": game.season_type,
        }
        for game in session.scalars(
            select(model)
            .where(
                model.season == season,
                model.season_type.in_(("REG", "POST")),
                model.gameday > datetime.now(UTC).date(),
                or_(model.home_team == team, model.away_team == team),
                *scheduled,
            )
            .order_by(model.gameday, model.game_id)
            .limit(5)
        )
    ]


def sample(session, asset, season, rows, scored):
    latest = rows[0][0] if rows else None
    missing = sorted({stat for game in scored["games"] for stat in game["missing_stats"]})
    issues = scored["issues"] + [f"Missing historical stat {stat}" for stat in missing]
    return Sample(
        name=asset.name,
        games=len(rows),
        from_date=rows[-1][0]["gameday"] if rows else None,
        through_date=latest["gameday"] if latest else None,
        points_total=scored["points_total"],
        points_average=scored["points_average"],
        scoring_issues=issues,
        schedule_team=latest["team"] if latest else None,
        schedule=schedule(session, asset.sport, season, latest["team"]) if latest else [],
    )


def remaining_roster_rows(session, roster, outgoing, season, date_from, date_to):
    remaining = [entry.canonical_id for entry in roster.entries if entry.id != outgoing.id]
    if None in remaining or len(set(remaining)) != len(remaining):
        return None
    keys = research.statistical_keys(session, Sport.NBA, remaining)
    rows = []
    for asset_id in remaining:
        if not (key := keys.get(asset_id)):
            return None
        member, _ = history.historical_rows(
            session, Sport.NBA, AssetType.ATHLETE, key, season, "REG", date_from, date_to
        )
        if not member:
            return None
        rows.extend(member)
    return rows


def difference(first, second):
    return first - second if first is not None and second is not None else None


def roster_rate(base, side):
    if base["numerator"] is None or side["numerator"] is None:
        return None
    attempts = base["denominator"] + side["denominator"]
    return 100 * (base["numerator"] + side["numerator"]) / attempts if attempts else None


def production_rate(category):
    games = category["games_observed"]
    value, attempts = (
        (category["numerator"], category["denominator"])
        if category["unit"] == "percent"
        else (category["value"], None)
    )
    return {
        "value": value / games if value is not None and games else None,
        "attempts": attempts / games if attempts is not None and games else None,
    }


def category_impacts(added, removed, remaining, settings, source):
    base = (
        rules.category_result(remaining, settings, Sport.NBA, source)["categories"]
        if remaining
        else []
    )
    base_by_key = {item["key"]: item for item in base}
    if remaining == []:
        base_by_key = dict.fromkeys(
            (item["key"] for item in added), {"numerator": 0, "denominator": 0}
        )
    results = []
    for gain, loss in zip(added, removed, strict=True):
        key = gain["key"]
        denominator_weighted = gain["unit"] == "percent"
        evidence = base_by_key.get(key)
        after = roster_rate(evidence, gain) if denominator_weighted and evidence else None
        before = roster_rate(evidence, loss) if denominator_weighted and evidence else None
        results.append(
            CategoryImpact(
                key=key,
                stat=gain["stat"],
                direction=gain["direction"],
                unit=gain["unit"],
                gained=gain["value"],
                lost=loss["value"],
                change=None if denominator_weighted else difference(gain["value"], loss["value"]),
                roster_before=before,
                roster_after=after,
                roster_change=difference(after, before),
                added_rate=production_rate(gain),
                dropped_rate=production_rate(loss),
            )
        )
    return results


def preview(session, managed_id, snapshot_id, add_id, drop_id, offset, date_from, date_to):
    if add_id == drop_id:
        raise service.InvalidProfile("Choose two different assets")
    if date_from is not None and date_to is not None and date_from > date_to:
        raise service.InvalidProfile("Start date must be on or before end date")
    roster = roster_service.read_roster(session, managed_id)
    if roster.snapshot is None or roster.snapshot.id != snapshot_id:
        raise service.ProfileConflict("The current roster changed. Reload My Teams.")

    context = research.read_context(session, managed_id, offset, snapshot_id)
    version = roster.settings_version
    settings = version.settings
    assets = {item.asset_id: item for item in context.entries}
    incoming = assets.get(add_id)
    availability = incoming.status if incoming else "unknown"
    outgoing = next((item for item in roster.entries if item.canonical_id == drop_id), None)
    complete = context.freshness == "fresh" and context.coverage == "complete_league"
    eligible = context.provider_status == "checked" and availability in ("available", "waivers")
    slot_candidate = incoming if eligible else None
    if context.sport == Sport.NBA:
        fit, slot_moves = nba_fit(settings, roster.entries, outgoing, slot_candidate)
    else:
        fit, slot_moves = checks.roster_slot(settings, roster, outgoing, slot_candidate), []
    evidence = [
        Check(
            key="snapshot",
            state="verified" if complete else "blocked",
            detail="Fresh league-wide snapshot"
            if complete
            else "A fresh, complete league snapshot is required",
        ),
        Check(
            key="availability",
            state="verified" if eligible else "blocked",
            detail=(
                "Provider confirmed free agency"
                if eligible and availability == "available"
                else "Provider confirmed a waiver claim is required"
                if eligible
                else "Incoming player is already rostered"
                if availability == "owned"
                else "Incoming player is missing verified availability on this provider page"
            ),
        ),
        Check(
            key="ownership",
            state="verified" if outgoing else "blocked",
            detail="Drop candidate is on the saved team"
            if outgoing
            else "Drop candidate must be on this team",
        ),
        fit,
        *checks.transaction_checks(settings, roster.waiver_state, availability),
    ]
    result = {
        "snapshot_id": snapshot_id,
        "settings_version": version.version,
        "sport": context.sport,
        "season": context.season,
        "league_size": settings.league_size,
        "scoring_format": settings.scoring_format,
        "date_from": date_from,
        "date_to": date_to,
        "availability": availability,
        "availability_observed_at": context.provider_observed_at,
        "drop_slot": outgoing.slot if outgoing else None,
        "incoming_eligibility": incoming.eligible_positions if incoming else None,
        "checks": evidence,
        "slot_moves": slot_moves,
        "incoming": None,
        "outgoing": None,
        "points_total_change": None,
        "points_average_change": None,
        "categories": [],
    }
    if any(check.state == "blocked" for check in evidence):
        return AddDropComparison(**result)

    samples, scores = [], []
    for asset_id in (add_id, drop_id):
        asset = service.require(session, FantasyAsset, asset_id)
        rows, _, keys = history.asset_history(
            session, asset, context.season, "REG", date_from, date_to
        )
        scored = history.evaluate(rows, settings, asset, roster.snapshot.source, keys)
        samples.append(sample(session, asset, context.season, rows, scored))
        scores.append(scored)
    scoring_verified = all(score["status"] == "available" for score in scores)
    evidence.append(
        Check(
            key="scoring",
            state="verified" if scoring_verified else "review",
            detail="Both samples have complete scoring evidence"
            if scoring_verified
            else "Scoring rules or historical observations are incomplete",
        )
    )
    added, removed = samples
    categories = []
    if scores[0]["categories"]:
        remaining = None
        if any(item["unit"] == "percent" for item in scores[0]["categories"]):
            remaining = remaining_roster_rows(
                session, roster, outgoing, context.season, date_from, date_to
            )
        categories = category_impacts(
            scores[0]["categories"],
            scores[1]["categories"],
            remaining,
            settings,
            roster.snapshot.source,
        )
    return AddDropComparison(
        **{
            **result,
            "incoming": added,
            "outgoing": removed,
            "points_total_change": difference(added.points_total, removed.points_total),
            "points_average_change": difference(added.points_average, removed.points_average),
            "categories": categories,
        }
    )
