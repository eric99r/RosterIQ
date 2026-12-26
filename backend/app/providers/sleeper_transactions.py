"""Read and allowlist a saved team's Sleeper transaction feed."""

from datetime import UTC, datetime, timedelta

from sqlalchemy import select

from app.players.models import Player, Sport
from app.providers import sleeper_league
from app.providers.sleeper_league import SleeperError, require

EPOCH = datetime(1970, 1, 1, tzinfo=UTC)


def roster_id(value):
    return type(value) is int and value > 0


def asset_id(value):
    return isinstance(value, str) and value.isascii() and value.isalnum() and len(value) <= 30


def timestamp(value):
    if value is None:
        return None
    require(type(value) is int and value >= 0)
    try:
        return EPOCH + timedelta(milliseconds=value)
    except OverflowError:
        raise SleeperError("Sleeper returned an invalid transaction time") from None


def player_moves(row, name, team):
    raw = row.get(name)
    if raw is None:
        return []
    require(isinstance(raw, dict))
    require(all(asset_id(key) and roster_id(owner) for key, owner in raw.items()))
    return sorted(key for key, owner in raw.items() if owner == team)


def transfers(row, key, team, start, end, fields):
    raw = row.get(key)
    if raw is None:
        return []
    require(isinstance(raw, list))
    items = []
    for item in raw:
        require(isinstance(item, dict) and roster_id(item.get(start)) and roster_id(item.get(end)))
        if team in (item[start], item[end]) and item[start] != item[end]:
            values = fields(item)
            items.append({"direction": "received" if item[end] == team else "sent", **values})
    return items


def pick_fields(item):
    season, round_ = item.get("season"), item.get("round")
    require(
        isinstance(season, str)
        and len(season) == 4
        and season.isascii()
        and season.isdigit()
        and type(round_) is int
        and round_ > 0
        and roster_id(item.get("roster_id"))
    )
    return {"season": int(season), "round": round_, "original_roster": item["roster_id"]}


def budget_fields(item):
    amount = item.get("amount")
    require(type(amount) is int and amount >= 0)
    return {"amount": amount}


def normalize_transactions(raw, team):
    require(isinstance(raw, list))
    transactions = {}
    for row in raw:
        require(isinstance(row, dict))
        participants = row.get("roster_ids")
        require(isinstance(participants, list) and all(roster_id(item) for item in participants))
        if team not in participants:
            continue
        key = row.get("transaction_id")
        require(isinstance(key, str) and key.isascii() and key.isdigit() and len(key) <= 30)
        require(key not in transactions)
        kind, status = row.get("type"), row.get("status")
        require(isinstance(kind, str) and isinstance(status, str))
        settings = row.get("settings")
        require(settings is None or isinstance(settings, dict))
        bid = (settings or {}).get("waiver_bid") if kind == "waiver" else None
        require(bid is None or type(bid) is int and bid >= 0)
        transactions[key] = {
            "transaction_id": key,
            "kind": kind if kind in ("free_agent", "waiver", "trade") else "other",
            "status": status if status in ("complete", "failed", "pending") else "unknown",
            "created_at": timestamp(row.get("created")),
            "updated_at": timestamp(row.get("status_updated")),
            "waiver_bid": bid,
            "adds": player_moves(row, "adds", team),
            "drops": player_moves(row, "drops", team),
            "draft_picks": transfers(
                row, "draft_picks", team, "previous_owner_id", "owner_id", pick_fields
            ),
            "budget_transfers": transfers(
                row, "waiver_budget", team, "sender", "receiver", budget_fields
            ),
        }
    return sorted(
        transactions.values(),
        key=lambda row: (row["updated_at"] or row["created_at"] or EPOCH, row["transaction_id"]),
        reverse=True,
    )


def history(session, selection, week, limit, offset):
    _, rosters, _ = sleeper_league.read_league(selection)
    sleeper_league.require_managed_roster(selection, rosters)
    raw = sleeper_league.get(f"league/{selection.league_id}/transactions/{week}")
    rows = normalize_transactions(raw, int(selection.roster_id))
    observed_at = datetime.now(UTC)
    page = rows[offset : offset + limit]
    ids = {key for row in page for field in ("adds", "drops") for key in row[field]}
    names = dict(
        session.execute(
            select(Player.provider_player_id, Player.name).where(
                Player.provider == "sleeper:nfl",
                Player.sport == Sport.NFL,
                Player.provider_player_id.in_(ids),
            )
        ).all()
    )
    for row in page:
        for field in ("adds", "drops"):
            row[field] = [{"provider_player_id": key, "name": names.get(key)} for key in row[field]]
    return {
        "season": selection.season,
        "week": week,
        "observed_at": observed_at,
        "items": page,
        "total": len(rows),
        "offset": offset,
        "next_offset": offset + limit if offset + limit < len(rows) else None,
    }
