"""Read-only Sleeper NFL league API and roster normalization."""

import json
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import urlopen

from pydantic import ValidationError
from sqlalchemy import select

from app.core.config import get_settings
from app.nfl.defense_provider import TEAMS
from app.players.models import Player, Sport
from app.profiles.roster_schemas import RosterImport
from app.providers.sleeper import load_catalog

BASE = "https://api.sleeper.app/v1/"
MAX_BYTES = 5 * 1024 * 1024
FLEX = {
    "FLEX": ["RB", "WR", "TE"],
    "SUPER_FLEX": ["QB", "RB", "WR", "TE"],
    "REC_FLEX": ["WR", "TE"],
    "WRRB_FLEX": ["WR", "RB"],
}
POSITIONS = {"QB", "RB", "WR", "TE", "K", "D/ST"}


class SleeperError(Exception):
    def __init__(self, message, status=502):
        super().__init__(message)
        self.status = status


def get(path):
    try:
        with urlopen(BASE + path, timeout=15) as response:
            raw = response.read(MAX_BYTES + 1)
    except HTTPError as error:
        if error.code == 404:
            raise SleeperError("Sleeper record was not found", 404) from None
        if error.code == 429:
            raise SleeperError("Sleeper rate limit reached. Try again later.", 429) from None
        raise SleeperError("Sleeper is temporarily unavailable", 503) from None
    except (URLError, OSError):
        raise SleeperError("Sleeper is temporarily unavailable", 503) from None
    try:
        if len(raw) > MAX_BYTES:
            raise ValueError
        return json.loads(raw)
    except ValueError:
        raise SleeperError("Sleeper returned an invalid response") from None


def require(condition):
    if not condition:
        raise SleeperError("Sleeper returned incomplete or inconsistent league data")


def league_choice(league, season, expected_id=None):
    require(isinstance(league, dict))
    require(league.get("sport") == "nfl" and league.get("season") == str(season))
    league_id = league.get("league_id")
    require(isinstance(league_id, str) and league_id.isascii() and league_id.isdigit())
    require(expected_id is None or league_id == expected_id)
    size = league.get("total_rosters")
    require(type(size) is int and 2 <= size <= 100)
    return {
        "league_id": league_id,
        "name": league.get("name") or "Sleeper league",
        "season": season,
        "size": size,
        "status": league.get("status"),
    }


def account(user):
    row = get(f"user/{user}")
    if row is None:
        raise SleeperError("Sleeper user was not found", 404)
    require(isinstance(row, dict))
    user_id = row.get("user_id")
    require(isinstance(user_id, str) and user_id.isascii() and user_id.isdigit())
    return {"user_id": user_id, "display_name": row.get("display_name")}


def discover(data):
    owner = account(data.user) if data.user else None
    if data.league_id:
        raw = get(f"league/{data.league_id}")
        if raw is None:
            raise SleeperError("Sleeper league was not found", 404)
        choices = [league_choice(raw, data.season, data.league_id)]
    else:
        leagues = get(f"user/{owner['user_id']}/leagues/nfl/{data.season}")
        require(isinstance(leagues, list))
        choices = [league_choice(league, data.season) for league in leagues]
    return {"account": owner, "leagues": choices}


def read_league(data):
    league = get(f"league/{data.league_id}")
    if league is None:
        raise SleeperError("Sleeper league was not found", 404)
    choice = league_choice(league, data.season, data.league_id)
    rosters = get(f"league/{data.league_id}/rosters")
    users = get(f"league/{data.league_id}/users")
    require(isinstance(rosters, list) and len(rosters) == choice["size"])
    require(isinstance(users, list))
    by_user = {}
    for user in users:
        require(isinstance(user, dict) and isinstance(user.get("user_id"), str))
        require(user["user_id"] not in by_user)
        by_user[user["user_id"]] = user
    ids = set()
    for roster in rosters:
        require(isinstance(roster, dict) and roster.get("league_id") == data.league_id)
        roster_id = roster.get("roster_id")
        require(type(roster_id) is int and roster_id > 0 and roster_id not in ids)
        ids.add(roster_id)
        owners(roster)
    return league, rosters, by_user


def owners(roster):
    primary = roster.get("owner_id")
    coowners = roster.get("co_owners") or []
    require(primary is None or isinstance(primary, str))
    require(isinstance(coowners, list) and all(isinstance(user, str) for user in coowners))
    return ([primary] if primary else []) + [user for user in coowners if user != primary]


def team_name(roster, users):
    user = users.get(roster.get("owner_id"), {})
    metadata = user.get("metadata") or {}
    require(isinstance(metadata, dict))
    return metadata.get("team_name") or user.get("display_name") or f"Team {roster['roster_id']}"


def team_choices(data):
    _, rosters, users = read_league(data)
    return [
        {
            "roster_id": str(roster["roster_id"]),
            "user_id": user,
            "name": team_name(roster, users),
            "display_name": users.get(user, {}).get("display_name"),
            "relation": "owner" if user == roster.get("owner_id") else "co-owner",
        }
        for roster in rosters
        for user in owners(roster)
        if data.user_id is None or user == data.user_id
    ]


def position(slot):
    return "D/ST" if slot == "DEF" else slot


def rule_settings(league):
    settings = league.get("settings")
    slots = league.get("roster_positions")
    weights = league.get("scoring_settings")
    require(isinstance(settings, dict))
    require(isinstance(slots, list) and bool(slots) and all(isinstance(s, str) for s in slots))
    require(isinstance(weights, dict) and bool(weights))
    require(all(type(value) in (int, float) for value in weights.values()))
    counts = Counter(position(slot) for slot in slots)
    for key, label in (("reserve_slots", "IR"), ("taxi_slots", "TAXI")):
        capacity = settings.get(key)
        require(capacity is None or (type(capacity) is int and 0 <= capacity <= 100))
        if capacity:
            counts[label] = capacity
    kinds = {"BN": "bench", "IR": "injured", "TAXI": "taxi"}
    roster_slots = [
        {
            "slot": slot,
            "kind": kinds.get(slot, "starter"),
            "count": count,
            "eligible_positions": []
            if slot in kinds
            else FLEX.get(slot, [slot] if slot in POSITIONS else None),
        }
        for slot, count in counts.items()
    ]
    return {
        "league_size": league["total_rosters"],
        "scoring_format": "points",
        "scoring_weights": weights,
        # Sleeper stores weights and bonus rules together in scoring_settings.
        "scoring_modifiers": [],
        "roster_slots": roster_slots,
        "lineup_locks": {
            "details": {
                key: settings[key]
                for key in (
                    "bench_lock",
                    "reserve_allow_out",
                    "reserve_allow_doubtful",
                    "reserve_allow_na",
                )
                if key in settings
            }
        },
        "waivers": {
            "mode": {0: "rolling", 1: "priority", 2: "faab"}.get(settings.get("waiver_type")),
            "details": {
                key: value
                for key, value in settings.items()
                if key.startswith(("waiver_", "daily_waivers"))
            },
        },
        "transactions": {
            "details": {
                key: settings[key]
                for key in ("disable_adds", "trade_deadline", "max_keepers")
                if key in settings
            }
        },
    }


def public_catalog(session, rosters):
    ids = {player for roster in rosters for player in player_ids(roster.get("players"))}
    players = {
        p.provider_player_id: p.name
        for p in session.scalars(
            select(Player).where(
                Player.provider == "sleeper:nfl",
                Player.sport == Sport.NFL,
                Player.provider_player_id.in_(ids),
            )
        )
    }
    try:
        catalog = load_catalog(Path(get_settings().sleeper_cache), offline=True)
    except (ValueError, OSError):
        catalog = {}
    if not isinstance(catalog, dict):
        catalog = {}
    return players, catalog


def player_ids(values):
    require(
        isinstance(values, list)
        and all(isinstance(value, str) and value and value != "0" for value in values)
    )
    require(len(values) == len(set(values)))
    return values


def normalize_roster(roster, league, players, catalog):
    members = player_ids(roster.get("players"))
    starters = roster.get("starters")
    require(starters is None or isinstance(starters, list))
    raw_starters = starters or []
    active = player_ids([value for value in raw_starters if value not in ("0", 0, None)])
    reserve = player_ids(roster.get("reserve") or [])
    taxi = player_ids(roster.get("taxi") or [])
    assigned = active + reserve + taxi
    require(len(assigned) == len(set(assigned)) and set(assigned) <= set(members))
    slots = [
        position(slot) for slot in league["roster_positions"] if slot not in ("BN", "IR", "TAXI")
    ]
    entries = []
    indices = Counter()

    def add(player, slot, kind):
        indices[kind, slot] += 1
        cached = catalog.get(player, {})
        if not isinstance(cached, dict):
            cached = {}
        defense = player in TEAMS
        name = (
            players.get(player)
            or cached.get("full_name")
            or (f"{player} D/ST" if defense else f"Sleeper player {player}")
        )
        eligible = cached.get("fantasy_positions")
        positions = (
            list(dict.fromkeys(position(p) for p in eligible))
            if isinstance(eligible, list) and all(isinstance(p, str) for p in eligible)
            else None
        )
        entries.append(
            {
                "provider_player_id": player,
                "name": name,
                "asset_type": "TEAM_DEFENSE" if defense else "ATHLETE",
                "slot": slot,
                "slot_kind": kind,
                "slot_index": indices[kind, slot],
                "eligible_positions": ["D/ST"] if defense else positions,
            }
        )

    # Count empty starter slots as well so duplicated positions retain their original index.
    for index, player in enumerate(raw_starters):
        slot = slots[index] if len(raw_starters) == len(slots) else "STARTER"
        if player in ("0", 0, None):
            indices["starter", slot] += 1
        else:
            add(player, slot, "starter")
    for player in reserve:
        add(player, "IR", "injured")
    for player in taxi:
        add(player, "TAXI", "taxi")
    settings = league["settings"]
    known = starters is not None and all(
        roster.get(field) is not None or settings.get(capacity) == 0
        for field, capacity in (("reserve", "reserve_slots"), ("taxi", "taxi_slots"))
    )
    for player in members:
        if player not in assigned:
            add(player, "BN" if known else "UNASSIGNED", "bench" if known else "other")
    state = roster.get("settings") or {}
    require(isinstance(state, dict))
    waiver = {
        key: state.get(key) for key in ("waiver_position", "waiver_budget_used", "total_moves")
    }
    return entries, waiver


def require_managed_roster(data, rosters):
    selected = next(
        (roster for roster in rosters if str(roster["roster_id"]) == data.roster_id), None
    )
    if selected is None or data.user_id not in owners(selected):
        raise SleeperError("Selected account does not manage this roster", 422)


def snapshot(session, data):
    league, rosters, users = read_league(data)
    require_managed_roster(data, rosters)
    fetched = datetime.now(UTC)
    try:
        settings = rule_settings(league)
        players, catalog = public_catalog(session, rosters)
        teams = []
        for roster in rosters:
            entries, waiver = normalize_roster(roster, league, players, catalog)
            teams.append(
                {
                    "external_team_id": str(roster["roster_id"]),
                    "name": team_name(roster, users),
                    "entries": entries,
                    "waiver_state": waiver,
                }
            )
        return RosterImport.model_validate(
            {
                "schema_version": 1,
                "account": {
                    "platform": "sleeper",
                    "external_account_id": data.user_id,
                    "display_name": users.get(data.user_id, {}).get("display_name"),
                },
                "league": {
                    "platform": "sleeper",
                    "sport": "NFL",
                    "external_league_id": data.league_id,
                    "season": data.season,
                    "name": league.get("name"),
                    "settings": settings,
                },
                "managed_external_team_id": data.roster_id,
                "source_as_of": fetched,
                "scope": "league",
                "complete": True,
                "teams": teams,
            },
            context={"provider_observed": True},
        )
    except (ValidationError, TypeError, ValueError, KeyError):
        raise SleeperError("Sleeper returned invalid roster or settings data") from None
