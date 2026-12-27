"""Read a bounded Yahoo NBA transaction collection for an authorized team."""

import re

from app.providers.transaction_history import timestamp, transaction_page
from app.providers.yahoo_league import collection, integer, require, required, value

RECENT_LIMIT = 25
MOVE_LABELS = {"add": "Add", "drop": "Drop", "add/drop": "Add/drop"}


def history(get, selection):
    league_key, team_key = selection.league_key, selection.team_key
    game_key = league_key.split(".")[0]
    root = get(f"league/{league_key}/transactions;team_key={team_key};count={RECENT_LIMIT}")
    league = root.find("league")
    require(league is not None and value(league, "league_key") == league_key)
    rows = collection(league, "transactions", "transaction")
    require(len(rows) <= RECENT_LIMIT)
    observed, names = {}, {}
    for row in rows:
        event = value(row, "type")
        if event not in MOVE_LABELS and event != "trade":
            continue
        if value(row, "status") != "successful":
            continue
        adds, drops = set(), set()
        from_waivers = False
        for player in collection(row, "players", "player"):
            source = value(player, "transaction_data/source_team_key")
            destination = value(player, "transaction_data/destination_team_key")
            if source == destination or team_key not in (source, destination):
                continue
            player_id = required(player, "player_id")
            require(re.fullmatch(r"[0-9]{1,20}", player_id))
            require(value(player, "player_key") == f"{game_key}.p.{player_id}")
            name = value(player, "name/full")
            if name:
                names[player_id] = name
            if destination == team_key:
                adds.add(player_id)
                from_waivers = (
                    from_waivers or value(player, "transaction_data/source_type") == "waivers"
                )
            else:
                drops.add(player_id)
        if not (adds or drops):
            continue
        key = required(row, "transaction_key")
        require(
            re.fullmatch(re.escape(league_key) + r"\.tr\.[0-9]{1,20}", key) and key not in observed
        )
        seconds = integer(value(row, "timestamp"))
        require(seconds is not None and 0 < seconds <= 253402300799)
        kind = "trade" if event == "trade" else "other"
        if from_waivers and event != "trade":
            kind = "waiver"
        observed[key] = {
            "transaction_id": key,
            "kind": kind,
            "event_label": MOVE_LABELS.get(event) if kind == "other" else None,
            "status": "complete",
            "created_at": timestamp(seconds * 1000),
            "updated_at": None,
            "waiver_bid": integer(value(row, "faab_bid")) if kind == "waiver" else None,
            "adds": sorted(adds),
            "drops": sorted(drops),
            "draft_picks": [],
            "budget_transfers": [],
        }
    return transaction_page(
        observed.values(), selection.season, None, RECENT_LIMIT, 0, lambda _: names
    )
