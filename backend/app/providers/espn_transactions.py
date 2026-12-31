"""Read-only ESPN NFL activity from the signed-in league view."""

import re

from sqlalchemy import func, select

from app.identities.models import FantasyAsset, ProviderIdentity
from app.players.models import Sport
from app.providers import espn_league
from app.providers.espn_league import EspnError, require
from app.providers.transaction_history import timestamp, transaction_page

TRADE_EVENTS = {
    "TRADE_PROPOSAL": "Trade proposal",
    "TRADE_ACCEPT": "Trade acceptance",
    "TRADE_DECLINE": "Trade decline",
    "TRADE_VETO": "Trade veto",
    "TRADE_UPHOLD": "Trade upheld",
    "TRADE_ERROR": "Trade error",
}
KINDS = {
    "FREEAGENT": "free_agent",
    "WAIVER": "waiver",
    "WAIVER_ERROR": "waiver",
    "ROSTER": "lineup",
    "FUTURE_ROSTER": "lineup",
    "RETRO_ROSTER": "lineup",
    **dict.fromkeys(TRADE_EVENTS, "trade"),
}
STATUSES = {"EXECUTED": "complete", "PENDING": "pending", "CANCELED": "canceled"}


def team_side(item, field, team):
    value = item.get(field)
    return type(value) is int and value == team


def slot_label(value):
    return espn_league.SLOTS.get(value) if type(value) is int else None


def movements(items, team, initiated_here):
    adds, drops, lineup = [], [], []
    for item in items:
        from_here = team_side(item, "fromTeamId", team)
        to_here = team_side(item, "toTeamId", team)
        item_type = item.get("type")
        player = str(item["playerId"])
        if item_type == "LINEUP":
            unassigned_team = not (
                espn_league.integer(item.get("fromTeamId"))
                or espn_league.integer(item.get("toTeamId"))
            )
            if from_here or to_here or (initiated_here and unassigned_team):
                lineup.append(
                    {
                        "provider_player_id": player,
                        "from_slot": slot_label(item.get("fromLineupSlotId")),
                        "to_slot": slot_label(item.get("toLineupSlotId")),
                    }
                )
        elif item_type in ("ADD", "DROP", "TRADE"):
            if from_here and not to_here:
                drops.append(player)
            if to_here and not from_here:
                adds.append(player)
    return sorted(set(adds)), sorted(set(drops)), lineup


def normalize_transactions(raw, team, week, uses_budget):
    if not isinstance(raw, list):
        raise EspnError("ESPN did not return a transaction feed for this scoring period")
    rows = {}
    for row in raw:
        require(isinstance(row, dict))
        if type(row.get("scoringPeriodId")) is not int or row["scoringPeriodId"] != week:
            continue
        items = row.get("items")
        if items is None:
            items = []
        require(isinstance(items, list) and all(isinstance(item, dict) for item in items))
        initiated_here = team_side(row, "teamId", team)
        observed_here = any(
            team_side(item, field, team) for item in items for field in ("fromTeamId", "toTeamId")
        )
        if not initiated_here and not observed_here:
            continue
        key, event, status = row.get("id"), row.get("type"), row.get("status")
        require(isinstance(key, str) and re.fullmatch(r"[A-Za-z0-9_-]{1,100}", key))
        require(isinstance(event, str) and isinstance(status, str) and key not in rows)
        require(all(type(item.get("playerId")) is int and item["playerId"] != 0 for item in items))
        kind = KINDS.get(event, "other")
        adds, drops, lineup = movements(items, team, initiated_here)
        try:
            proposed = timestamp(row.get("proposedDate") or None)
            updated = timestamp(row.get("processDate") or None) or timestamp(
                row.get("acceptedDate") or None
            )
        except ValueError as error:
            raise EspnError("ESPN returned an invalid transaction time") from error
        rows[key] = {
            "transaction_id": key,
            "kind": kind,
            "event_label": TRADE_EVENTS.get(event),
            "status": "failed" if status.startswith("FAILED") else STATUSES.get(status, "unknown"),
            "created_at": proposed,
            "updated_at": updated,
            "waiver_bid": espn_league.integer(row.get("bidAmount"))
            if initiated_here and kind == "waiver" and uses_budget
            else None,
            "adds": adds,
            "drops": drops,
            "lineup_moves": lineup,
            "draft_picks": [],
            "budget_transfers": [],
        }
    return list(rows.values())


def history(session, selection, expected, week, limit, offset):
    if selection.mode != "private":
        raise EspnError("Connect the ESPN account that manages this team to load its history", 401)
    _, settings, teams = espn_league.league(selection, rosters=False)
    selected = espn_league.selected_team(selection, teams)
    if (
        espn_league.account_key(selection.mode, selection.league_id, selection.team_id, selected)
        != expected
    ):
        raise EspnError("ESPN owner evidence differs from this saved team", 401)
    acquisition = settings.get("acquisitionSettings")
    uses_budget = (
        isinstance(acquisition, dict) and acquisition.get("isUsingAcquisitionBudget") is True
    )
    data = espn_league.fetch(
        selection.league_id,
        selection.season,
        selection.mode,
        ("mTransactions2",),
        scoring_period=week,
    )
    require(data.get("id") == int(selection.league_id) and data.get("seasonId") == selection.season)
    rows = normalize_transactions(
        data.get("transactions"), int(selection.team_id), week, uses_budget
    )

    def names(ids):
        return dict(
            session.execute(
                select(
                    ProviderIdentity.provider_player_id,
                    func.coalesce(FantasyAsset.name, ProviderIdentity.source_name),
                )
                .outerjoin(FantasyAsset, FantasyAsset.id == ProviderIdentity.asset_id)
                .where(
                    ProviderIdentity.provider == "espn:nfl",
                    ProviderIdentity.sport == Sport.NFL,
                    ProviderIdentity.provider_player_id.in_(ids),
                )
            ).all()
        )

    return transaction_page(rows, selection.season, week, limit, offset, names)
