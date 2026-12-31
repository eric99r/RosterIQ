"""Normalize the documented Yahoo NBA XML resources into private roster snapshots."""

import re
from collections import Counter
from datetime import UTC, date, datetime

from pydantic import ValidationError

from app.profiles.lineup_schemas import DatedLineup, DatedLineupEntry
from app.profiles.roster_schemas import RosterImport
from app.providers.yahoo import YahooError

LEAGUE_KEY = r"[0-9]+\.l\.[0-9]+"
TEAM_KEY = LEAGUE_KEY + r"\.t\.[0-9]+"
BASKETBALL = ["PG", "SG", "SF", "PF", "C"]
SLOT_ELIGIBILITY = {
    **{position: [position] for position in BASKETBALL},
    "G": ["PG", "SG"],
    "F": ["SF", "PF"],
    "Util": BASKETBALL,
}
KINDS = {"BN": "bench", "IL": "injured", "IL+": "injured", "IR": "injured"}


def require(condition):
    if not condition:
        raise YahooError("Yahoo returned incomplete or inconsistent league data")


def value(node, path):
    return node.findtext(path) or None


def required(node, path):
    text = value(node, path)
    require(text is not None)
    return text


def integer(text):
    return int(text) if text is not None and re.fullmatch(r"[0-9]+", text) else None


def collection(node, path, element):
    container = node.find(path)
    require(container is not None)
    items = container.findall(element)
    count = container.get("count")
    require(count is None or integer(count) == len(items))
    return items


def account(root):
    users = collection(root, "users", "user")
    require(len(users) == 1)
    guid = required(users[0], "guid")
    require(len(guid) <= 150)
    return guid


def user_resource(root, guid):
    require(account(root) == guid)
    return root.find("users/user")


def discover(get, guid, season):
    root = get(f"users;use_login=1/games;game_codes=nba;seasons={season};game_types=full/teams")
    user = user_resource(root, guid)
    choices = []
    leagues = {}
    for game in collection(user, "games", "game"):
        require(value(game, "code") == "nba" and value(game, "season") == str(season))
        game_key = required(game, "game_key")
        require(game_key.isascii() and game_key.isdigit())
        for team in collection(game, "teams", "team"):
            team_key = required(team, "team_key")
            require(re.fullmatch(TEAM_KEY, team_key) and team_key.startswith(game_key + ".l."))
            league_key = team_key.rsplit(".t.", 1)[0]
            if league_key not in leagues:
                leagues[league_key] = league_metadata(
                    get(f"league/{league_key}"), league_key, season
                )
            league = leagues[league_key]
            choices.append(
                {
                    "league_key": league_key,
                    "team_key": team_key,
                    "league_name": required(league, "name"),
                    "team_name": required(team, "name"),
                    "season": season,
                    "size": integer(value(league, "num_teams")),
                }
            )
    require(len({row["team_key"] for row in choices}) == len(choices))
    return choices


def league_metadata(root, league_key, season):
    league = root.find("league")
    require(league is not None)
    require(value(league, "league_key") == league_key and value(league, "game_code") == "nba")
    require(value(league, "season") == str(season))
    team_count = integer(value(league, "num_teams"))
    require(team_count is not None and 2 <= team_count <= 100)
    return league


def rule_settings(league):
    settings = league.find("settings")
    require(settings is not None)
    format_code = value(settings, "scoring_type") or value(league, "scoring_type")
    scoring = {
        "head": "categories",
        "headone": "categories",
        "headpoint": "points",
        "point": "points",
        "roto": "rotisserie",
    }.get(format_code)
    roster_slots = []
    for row in settings.findall("roster_positions/roster_position"):
        slot = required(row, "position")
        count = integer(value(row, "count"))
        require(count is not None and 1 <= count <= 100)
        roster_slots.append(
            {
                "slot": slot,
                "kind": KINDS.get(slot, "starter"),
                "count": count,
                "eligible_positions": [] if slot in KINDS else SLOT_ELIGIBILITY.get(slot),
            }
        )
    require(bool(roster_slots))
    stat_rows = settings.findall("stat_categories/stats/stat")
    labels = {}
    categories = []
    for stat in stat_rows:
        key = required(stat, "stat_id")
        label = value(stat, "display_name") or value(stat, "name")
        labels[key] = f"yahoo:{key}" + (f" ({label})" if label else "")
        if value(stat, "enabled") == "1" and value(stat, "is_only_display_stat") != "1":
            categories.append(
                {
                    "key": labels[key],
                    "direction": {"0": "lower", "1": "higher"}.get(value(stat, "sort_order")),
                }
            )
    weights = {}
    for stat in settings.findall("stat_modifiers/stats/stat"):
        key = required(stat, "stat_id")
        weight = value(stat, "value")
        if weight is not None:
            try:
                weights[labels.get(key, f"yahoo:{key}")] = float(weight)
            except ValueError:
                weights[labels.get(key, f"yahoo:{key}")] = None

    def details(keys):
        return {
            key: value(settings, key) for key in keys if value(settings, key) is not None
        } or None

    def limit(key):
        raw = value(settings, key)
        count = integer(raw)
        if raw == "unlimited":
            return {"maximum": None}
        return {"maximum": count} if count is not None and 0 < count <= 10000 else None

    return {
        "league_size": integer(value(league, "num_teams")),
        "scoring_format": scoring,
        "categories": categories or None if scoring in ("categories", "rotisserie") else None,
        "scoring_weights": weights or None if scoring == "points" else None,
        "roster_slots": roster_slots,
        "lineup_locks": {
            "mode": {"date": "game_start", "week": "weekly"}.get(value(settings, "roster_type")),
            "details": details(("roster_type", "weekly_deadline", "allow_add_to_dl_extra_pos")),
        },
        "waivers": {
            "mode": "faab"
            if value(settings, "uses_faab") == "1"
            else {"R": "rolling"}.get(value(settings, "waiver_type")),
            "details": details(
                ("waiver_type", "waiver_rule", "waiver_time", "uses_faab", "faab_budget")
            ),
        },
        "transactions": {
            "weekly_add_limit": limit("max_weekly_adds"),
            "season_add_limit": limit("max_adds"),
            "details": details(("max_weekly_adds", "max_adds", "max_trades", "trade_end_date")),
        },
    }


def player_metadata(player, game_key):
    player_id = required(player, "player_id")
    require(player_id.isascii() and player_id.isdigit())
    require(value(player, "player_key") == f"{game_key}.p.{player_id}")
    eligibility = player.find("eligible_positions")
    positions = (
        None
        if eligibility is None
        else [required(row, ".") for row in eligibility.findall("position")]
    )
    return {
        "provider_player_id": player_id,
        "name": required(player, "name/full"),
        "eligible_positions": positions,
        "status": value(player, "status"),
    }


def team_roster(team, league_key, roster_date):
    key = required(team, "team_key")
    require(re.fullmatch(TEAM_KEY, key) and key.rsplit(".t.", 1)[0] == league_key)
    roster = team.find("roster")
    require(roster is not None and value(roster, "coverage_type") == "date")
    date_text = required(roster, "date")
    try:
        observed_date = date.fromisoformat(date_text)
    except ValueError:
        raise YahooError("Yahoo returned an invalid roster date") from None
    require(roster_date is None or observed_date == roster_date)
    return key, roster, observed_date


def dated_lineup(get, league_key, team_key, lineup_date):
    root = get(f"team/{team_key}/roster;date={lineup_date.isoformat()}")
    team = root.find("team")
    require(team is not None)
    key, roster, observed_date = team_roster(team, league_key, lineup_date)
    require(key == team_key)
    entries = []
    for player in collection(roster, "players", "player"):
        metadata = player_metadata(player, league_key.split(".")[0])
        require(value(player, "selected_position/coverage_type") in (None, "date"))
        require(value(player, "selected_position/date") in (None, lineup_date.isoformat()))
        slot = value(player, "selected_position/position")
        entries.append(
            DatedLineupEntry(
                provider_player_id=metadata["provider_player_id"],
                name=metadata["name"],
                slot=slot,
                slot_kind="starter" if slot in SLOT_ELIGIBILITY else KINDS.get(slot, "other"),
            )
        )
    require(len({entry.provider_player_id for entry in entries}) == len(entries))
    return DatedLineup(
        lineup_date=observed_date,
        observed_at=datetime.now(UTC),
        team_name=required(team, "name"),
        entries=entries,
    )


def normalize_team(team, league_key, roster_date):
    key, roster, observed_date = team_roster(team, league_key, roster_date)
    entries = []
    indices = Counter()
    for player in collection(roster, "players", "player"):
        metadata = player_metadata(player, league_key.split(".")[0])
        slot = value(player, "selected_position/position")
        kind = KINDS.get(slot, "starter") if slot else "other"
        slot = slot or "UNASSIGNED"
        indices[slot] += 1
        entries.append({**metadata, "slot": slot, "slot_kind": kind, "slot_index": indices[slot]})
    return {
        "external_team_id": key,
        "name": required(team, "name"),
        "entries": entries,
        "waiver_state": {
            "waiver_position": integer(value(team, "waiver_priority")),
            "total_moves": integer(value(team, "number_of_moves")),
        },
    }, observed_date


def managed_team(get, guid, league_key, team_key, season):
    root = get(f"users;use_login=1/games;game_keys={league_key.split('.')[0]}/teams")
    user = user_resource(root, guid)
    for game in collection(user, "games", "game"):
        require(value(game, "code") == "nba" and value(game, "season") == str(season))
        for team in collection(game, "teams", "team"):
            if value(team, "team_key") == team_key:
                return
    raise YahooError("The connected Yahoo account does not manage this team", 422)


def snapshot(get, guid, selection):
    league_key, team_key, season = selection.league_key, selection.team_key, selection.season
    require(team_key.rsplit(".t.", 1)[0] == league_key)
    managed_team(get, guid, league_key, team_key, season)
    league = league_metadata(get(f"league/{league_key}/settings"), league_key, season)
    # Yahoo provides dated daily NBA rosters. Request the same explicit date for
    # every team, including when the user chooses a past season.
    requested = selection.roster_date
    if requested is None:
        try:
            today = datetime.now(UTC).date()
            end = value(league, "end_date")
            requested = min(today, date.fromisoformat(end)) if end else today
        except ValueError:
            raise YahooError("Yahoo returned an invalid league end date") from None
    root = get(f"league/{league_key}/teams/roster;date={requested.isoformat()}")
    observed = league_metadata(root, league_key, season)
    require(value(league, "num_teams") == value(observed, "num_teams"))
    teams = collection(observed, "teams", "team")
    require(len(teams) == integer(value(league, "num_teams")))
    try:
        normalized = [normalize_team(team, league_key, requested)[0] for team in teams]
        return RosterImport.model_validate(
            {
                "schema_version": 1,
                "scope": "league",
                "complete": True,
                "source_as_of": datetime.now(UTC),
                "roster_date": requested,
                "account": {"platform": "yahoo", "external_account_id": guid},
                "league": {
                    "platform": "yahoo",
                    "sport": "NBA",
                    "external_league_id": league_key,
                    "season": season,
                    "name": required(league, "name"),
                    "settings": rule_settings(league),
                },
                "managed_external_team_id": team_key,
                "teams": normalized,
            },
            context={"provider_observed": True},
        )
    except (ValueError, ValidationError, TypeError):
        raise YahooError("Yahoo returned invalid roster or settings data") from None


def availability(get, league_key, status, offset):
    root = get(f"league/{league_key}/players;status={status};start={offset};count=25")
    league = root.find("league")
    require(league is not None and value(league, "league_key") == league_key)
    rows = collection(league, "players", "player")
    require(len(rows) <= 25)
    items = [player_metadata(player, league_key.split(".")[0]) for player in rows]
    require(len({item["provider_player_id"] for item in items}) == len(items))
    return {
        "items": items,
        "status": "free_agent" if status == "FA" else "waivers",
        "offset": offset,
        "next_offset": offset + len(items) if len(items) == 25 else None,
        "observed_at": datetime.now(UTC),
    }
