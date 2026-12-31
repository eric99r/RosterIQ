"""Bounded read-only ESPN NFL fantasy v3 transport and normalization.

ESPN has no supported public fantasy developer contract. The observed response
shape and enumerations follow the community espn-api adapter.
"""

import hashlib
import json
import re
from collections import Counter
from datetime import UTC, datetime
from types import SimpleNamespace
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, quote, urlencode, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener
from uuid import UUID

from pydantic import ValidationError

from app.core.config import get_settings
from app.profiles.roster_schemas import RosterImport

BASE = "https://lm-api-reads.fantasy.espn.com/apis/v3/games/ffl/seasons/"
MAX_BYTES = 10 * 1024 * 1024
VIEWS = ("mSettings", "mTeam", "mRoster")
SLOTS = {
    0: "QB",
    1: "TQB",
    2: "RB",
    3: "RB/WR",
    4: "WR",
    5: "WR/TE",
    6: "TE",
    7: "OP",
    8: "DT",
    9: "DE",
    10: "LB",
    11: "DL",
    12: "CB",
    13: "S",
    14: "DB",
    15: "DP",
    16: "D/ST",
    17: "K",
    18: "P",
    19: "HC",
    20: "BN",
    21: "IR",
    23: "FLEX",
    24: "ER",
    25: "Rookie",
}
SLOT_KINDS = {20: "bench", 21: "injured", 24: "other", 25: "other"}
FLEX = {
    3: ["RB", "WR"],
    5: ["WR", "TE"],
    7: ["QB", "RB", "WR", "TE"],
    11: ["DT", "DE"],
    14: ["CB", "S"],
    15: ["DT", "DE", "LB", "CB", "S"],
    23: ["RB", "WR", "TE"],
}
FANTASY_POOL_SLOTS = [0, 2, 4, 6, 16, 17]
# ESPN professional franchise IDs, corroborated with the community adapter.
PRO_TEAMS = dict(
    enumerate(
        (
            "",
            "ATL",
            "BUF",
            "CHI",
            "CIN",
            "CLE",
            "DAL",
            "DEN",
            "DET",
            "GB",
            "TEN",
            "IND",
            "KC",
            "LV",
            "LAR",
            "MIA",
            "MIN",
            "NE",
            "NO",
            "NYG",
            "NYJ",
            "PHI",
            "ARI",
            "PIT",
            "LAC",
            "SF",
            "SEA",
            "TB",
            "WAS",  # ESPN code 28 is Washington; canonical franchise code is WAS.
            "CAR",
            "JAX",
        ),
        start=0,
    )
)
PRO_TEAMS.pop(0)
PRO_TEAMS.update({33: "BAL", 34: "HOU"})


class EspnError(Exception):
    def __init__(self, message, status=502):
        super().__init__(message)
        self.status = status


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def require(condition):
    if not condition:
        raise EspnError("ESPN returned incomplete or inconsistent league data")


def normalize_owner(value):
    try:
        return UUID(value).hex if isinstance(value, str) else None
    except ValueError:
        return None


def credentials():
    settings = get_settings()
    token = settings.espn_s2.get_secret_value().strip()
    swid = settings.espn_swid.get_secret_value().strip()
    owner = normalize_owner(swid)
    # Validate cookie octets before constructing a Cookie header.
    if (
        not owner
        or not token
        or not re.fullmatch(r"[\x21\x23-\x2b\x2d-\x3a\x3c-\x5b\x5d-\x7e]{1,8192}", token)
    ):
        raise EspnError("Configure both ESPN_S2 and ESPN_SWID in the backend environment", 503)
    return token, swid, owner


def private_configured():
    try:
        credentials()
        return True
    except EspnError:
        return False


def owner_key(owner):
    return "owner:" + hashlib.sha256(owner.encode()).hexdigest()


def unique_owner(team):
    owners = team.get("owners") if team is not None else None
    if isinstance(owners, list) and len(owners) == 1:
        return normalize_owner(owners[0])
    return None


def account_key(mode, league_id, team_id, team=None):
    owner = credentials()[2] if mode == "private" else unique_owner(team)
    # Public selection is self-reported. The hash identifies the observed owner
    # without exposing the SWID, even when a later signed-in sync confirms it.
    return owner_key(owner) if owner else f"public:{league_id}:{team_id}"


def fetch(league_id, season, mode, views=VIEWS, pool_filter=None, *, scoring_period=None):
    params = [("view", view) for view in views]
    if scoring_period is not None:
        params.append(("scoringPeriodId", str(scoring_period)))
    url = BASE + f"{season}/segments/0/leagues/{league_id}?" + urlencode(params)
    headers = {"Accept": "application/json"}
    if mode == "private":
        token, swid, _ = credentials()
        headers["Cookie"] = f"espn_s2={token}; SWID={swid}"
    if pool_filter is not None:
        headers["X-Fantasy-Filter"] = json.dumps({"players": pool_filter})
    return read_json(url, mode, headers)


def read_json(url, mode, headers):
    try:
        request = Request(url, headers=headers)
        with build_opener(NoRedirect()).open(request, timeout=15) as response:
            raw = response.read(MAX_BYTES + 1)
    except HTTPError as error:
        if error.code in (401, 403, 301, 302, 303, 307, 308):
            message = (
                "ESPN denied private access. Check your local session cookies."
                if mode == "private"
                else "ESPN denied public access. Use private mode if you own the league."
            )
            raise EspnError(message, 401) from None
        if error.code == 404:
            raise EspnError("ESPN league or season was not found", 404) from None
        if error.code == 429:
            raise EspnError("ESPN rate limit reached. Try again later.", 429) from None
        raise EspnError("ESPN is temporarily unavailable", 503) from None
    except (URLError, OSError):
        raise EspnError("ESPN is temporarily unavailable", 503) from None
    try:
        if len(raw) > MAX_BYTES:
            raise ValueError
        data = json.loads(raw)
        if not isinstance(data, dict):
            raise ValueError
        return data
    except ValueError:
        raise EspnError("ESPN did not return a valid league response") from None


def league(lookup, *, rosters=True):
    views = VIEWS if rosters else ("mSettings", "mTeam")
    data = fetch(lookup.league_id, lookup.season, lookup.mode, views)
    require(data.get("id") == int(lookup.league_id) and data.get("seasonId") == lookup.season)
    settings = data.get("settings")
    require(isinstance(settings, dict))
    size = settings.get("size")
    require(type(size) is int and 2 <= size <= 100)
    if lookup.mode == "public":
        require(settings.get("isPublic") is True)
    teams = data.get("teams")
    require(isinstance(teams, list) and len(teams) == size)
    ids = set()
    for team in teams:
        require(isinstance(team, dict))
        key = team.get("id")
        require(type(key) is int and key > 0 and key not in ids)
        ids.add(key)
        require(isinstance(team.get("name"), str) and 0 < len(team["name"]) <= 150)
    name = settings.get("name")
    require(isinstance(name, str) and 0 < len(name) <= 150)
    return data, settings, teams


def owned(team, owner):
    owners = team.get("owners")
    return isinstance(owners, list) and owner in {normalize_owner(value) for value in owners}


def discover(lookup):
    _, settings, teams = league(lookup, rosters=False)
    owner = credentials()[2] if lookup.mode == "private" else None
    return {
        "league_name": settings["name"],
        "size": settings["size"],
        "season": lookup.season,
        "teams": [
            {"team_id": str(team["id"]), "name": team["name"]}
            for team in teams
            if owner is None or owned(team, owner)
        ],
        "ownership_verified": owner is not None,
    }


def selected_team(lookup, teams):
    selected = next((team for team in teams if str(team["id"]) == lookup.team_id), None)
    if selected is None:
        raise EspnError("Selected ESPN team was not found", 422)
    if lookup.mode == "private" and not owned(selected, credentials()[2]):
        raise EspnError("Configured ESPN account does not manage this team", 422)
    return selected


def fan_profile(owner, mode):
    # This is the same ESPN account identifier observed on the selected team or
    # configured in the user's own session. Never accept a raw fan ID from UI.
    fan_id = "{" + str(UUID(hex=owner)).upper() + "}"
    headers = {"Accept": "application/json"}
    if mode == "private":
        token, swid, _ = credentials()
        headers["Cookie"] = f"espn_s2={token}; SWID={swid}"
    query = urlencode({"displayHiddenPrefs": "true", "featureFlags": "challengeEntries"})
    url = "https://fan.api.espn.com/apis/v2/fans/" + quote(fan_id, safe="") + "?" + query
    profile = read_json(url, mode, headers)
    require(normalize_owner(profile.get("id")) == owner)
    return profile


def fan_selections(profile, season):
    preferences = profile.get("preferences")
    require(isinstance(preferences, list))
    choices = {}
    for preference in preferences:
        require(isinstance(preference, dict))
        if preference.get("type", {}).get("id") != 9:
            continue
        entry = preference.get("metaData", {}).get("entry", {})
        if entry.get("seasonId") != season:
            continue
        groups = entry.get("groups")
        metadata = entry.get("entryMetadata")
        require(isinstance(groups, list) and isinstance(metadata, dict))
        for group in groups:
            require(isinstance(group, dict))
            league_id = group.get("groupId")
            href = group.get("fantasyCastHref")
            require(type(league_id) is int and league_id > 0 and isinstance(href, str))
            try:
                team_ids = parse_qs(urlsplit(href).query).get("teamId", [])
            except ValueError:
                raise EspnError("ESPN returned invalid team preference data") from None
            require(len(team_ids) == 1 and re.fullmatch(r"[1-9][0-9]{0,18}", team_ids[0]))
            name, league_name = metadata.get("teamName"), group.get("groupName")
            require(isinstance(name, str) and isinstance(league_name, str))
            key = str(league_id), team_ids[0]
            choices[key] = {
                "league_id": key[0],
                "team_id": key[1],
                "name": name,
                "league_name": league_name,
                "season": season,
            }
    require(len(choices) <= 25)
    return list(choices.values())


def account_teams(lookup):
    if lookup.mode == "private":
        owner = credentials()[2]
    else:
        _, _, teams = league(lookup, rosters=False)
        owner = unique_owner(selected_team(lookup, teams))
        if owner is None:
            raise EspnError("This team has ambiguous owner information. Use private mode.", 422)
    try:
        choices = fan_selections(fan_profile(owner, lookup.mode), lookup.season)
    except (TypeError, AttributeError, ValueError):
        raise EspnError("ESPN returned invalid account preference data") from None
    for choice in choices:
        target = SimpleNamespace(
            league_id=choice["league_id"],
            team_id=choice["team_id"],
            season=lookup.season,
            mode=lookup.mode,
        )
        try:
            _, settings, teams = league(target, rosters=False)
            selected = selected_team(target, teams)
            require(owned(selected, owner))
            choice.update(
                {
                    "league_name": settings["name"],
                    "name": selected["name"],
                    "size": settings["size"],
                    "access": "available",
                    "error": None,
                }
            )
        except EspnError as error:
            choice.update(
                {
                    "size": None,
                    "access": "authentication_required" if error.status == 401 else "unavailable",
                    "error": str(error),
                }
            )
    return {"teams": choices, "ownership_verified": lookup.mode == "private"}


def slot_name(code):
    return SLOTS.get(code, f"ESPN_SLOT_{code}")


def slot_kind(code):
    return SLOT_KINDS.get(code, "starter" if code in SLOTS else "other")


def integer(value):
    return value if type(value) is int and value >= 0 else None


def observed_limit(value):
    if type(value) not in (int, float):
        return None
    if value == -1:
        return {"maximum": None}
    if 0 < value <= 10000 and int(value) == value:
        return {"maximum": int(value)}
    return None


def known_fields(document, keys):
    return {key: document[key] for key in keys if key in document} or None


def rule_settings(settings):
    roster = settings.get("rosterSettings")
    scoring = settings.get("scoringSettings")
    acquisitions = settings.get("acquisitionSettings", {})
    require(
        isinstance(roster, dict) and isinstance(scoring, dict) and isinstance(acquisitions, dict)
    )
    slots = roster.get("lineupSlotCounts")
    require(isinstance(slots, dict) and bool(slots))
    roster_slots = []
    for key, capacity in slots.items():
        require(isinstance(key, str) and key.isascii() and key.isdigit())
        require(type(capacity) is int and 0 <= capacity <= 100)
        if capacity == 0:
            continue
        code = int(key)
        kind = slot_kind(code)
        eligibility = FLEX.get(code, [slot_name(code)] if code in SLOTS else None)
        roster_slots.append(
            {
                "slot": slot_name(code),
                "kind": kind,
                "count": capacity,
                "eligible_positions": [] if kind in ("bench", "injured") else eligibility,
            }
        )
    require(bool(roster_slots))
    scoring_type = scoring.get("scoringType")
    weights = None
    modifiers = None
    items = scoring.get("scoringItems")
    if scoring_type == "H2H_POINTS":
        require(isinstance(items, list) and bool(items))
        weights = {}
        overrides = []
        for item in items:
            require(isinstance(item, dict) and type(item.get("statId")) is int)
            stat = str(item["statId"])
            key = f"espn:{stat}"
            require(key not in weights)
            points = item.get("points")
            require(type(points) in (int, float))
            weights[key] = points
            point_overrides = item.get("pointsOverrides")
            require(point_overrides is None or isinstance(point_overrides, dict))
            if point_overrides is None or point_overrides:
                overrides.append(
                    {
                        "rule": "espn:points_overrides",
                        "parameters": {
                            "stat_id": stat,
                            "points_overrides": point_overrides,
                        },
                    }
                )
        modifiers = overrides
    uses_budget = acquisitions.get("isUsingAcquisitionBudget")
    waivers = "faab" if uses_budget is True else None
    if uses_budget is False and acquisitions.get("acquisitionType") == "WAIVERS_TRADITIONAL":
        reset = acquisitions.get("waiverOrderReset")
        waivers = "priority" if reset is True else "rolling" if reset is False else None
    return {
        "league_size": settings["size"],
        "scoring_format": "points" if scoring_type == "H2H_POINTS" else None,
        "scoring_weights": weights,
        "scoring_modifiers": modifiers,
        "roster_slots": roster_slots,
        "lineup_locks": {
            "mode": {"INDIVIDUAL_GAME": "game_start"}.get(roster.get("lineupLocktimeType")),
            "details": known_fields(
                roster,
                (
                    "lineupLocktimeType",
                    "rosterLocktimeType",
                    "isBenchUnlimited",
                    "positionLimits",
                    "moveLimit",
                ),
            ),
        },
        "waivers": {
            "mode": waivers,
            "details": known_fields(
                acquisitions,
                (
                    "acquisitionType",
                    "isUsingAcquisitionBudget",
                    "acquisitionBudget",
                    "minimumBid",
                    "waiverHours",
                    "waiverOrderReset",
                    "waiverProcessDays",
                    "waiverProcessHour",
                    "transactionLockingEnabled",
                ),
            ),
        },
        "transactions": {
            "season_add_limit": observed_limit(acquisitions.get("acquisitionLimit")),
            "weekly_add_limit": observed_limit(acquisitions.get("matchupAcquisitionLimit"))
            if acquisitions.get("matchupLimitPerScoringPeriod") is True
            else None,
            "details": known_fields(
                acquisitions,
                (
                    "acquisitionLimit",
                    "matchupAcquisitionLimit",
                    "matchupLimitPerScoringPeriod",
                    "finalPlaceTransactionEligible",
                ),
            ),
        },
    }


def player_metadata(player, external_id):
    require(isinstance(player, dict) and type(external_id) is int and external_id != 0)
    require(player.get("id") == external_id)
    name = player.get("fullName")
    require(isinstance(name, str) and 0 < len(name) <= 150)
    defense = player.get("defaultPositionId") == 16
    if defense:
        pro_team = player.get("proTeamId")
        require(pro_team in PRO_TEAMS and external_id == -16000 - pro_team)
        name = f"{PRO_TEAMS[pro_team]} D/ST"
    else:
        require(external_id > 0)
    slots = player.get("eligibleSlots")
    require(slots is None or (isinstance(slots, list) and all(type(slot) is int for slot in slots)))
    eligibility = None if slots is None else list(dict.fromkeys(slot_name(slot) for slot in slots))
    status = player.get("injuryStatus")
    require(status is None or isinstance(status, str))
    return {
        "provider_player_id": str(external_id),
        "name": name,
        "asset_type": "TEAM_DEFENSE" if defense else "ATHLETE",
        "eligible_positions": eligibility,
        "status": status,
    }


def normalize_team(team, uses_budget):
    roster = team.get("roster")
    require(isinstance(roster, dict) and isinstance(roster.get("entries"), list))
    entries = []
    indices = Counter()
    for row in roster["entries"]:
        require(isinstance(row, dict) and isinstance(row.get("playerPoolEntry"), dict))
        pool = row["playerPoolEntry"]
        external_id = row.get("playerId")
        require(pool.get("id") == external_id)
        if pool.get("onTeamId") is not None:
            require(pool["onTeamId"] == team["id"])
        player = player_metadata(pool.get("player"), external_id)
        code = row.get("lineupSlotId")
        require(code is None or type(code) is int)
        kind = slot_kind(code) if code is not None else "other"
        slot = slot_name(code) if code is not None else "UNASSIGNED"
        indices[slot] += 1
        entries.append({**player, "slot": slot, "slot_kind": kind, "slot_index": indices[slot]})
    counters = team.get("transactionCounter", {})
    require(isinstance(counters, dict))
    return {
        "external_team_id": str(team["id"]),
        "name": team["name"],
        "entries": entries,
        "waiver_state": {
            "waiver_position": integer(team.get("waiverRank")),
            "waiver_budget_used": integer(counters.get("acquisitionBudgetSpent"))
            if uses_budget
            else None,
            "acquisitions": integer(counters.get("acquisitions")),
        },
    }


def snapshot(lookup, expected=None):
    data, settings, teams = league(lookup)
    selected = selected_team(lookup, teams)
    key = account_key(lookup.mode, lookup.league_id, lookup.team_id, selected)
    if expected is not None and key != expected:
        raise EspnError("ESPN owner evidence differs from this saved team", 401)
    try:
        period = data.get("scoringPeriodId")
        require(period is None or (type(period) is int and 1 <= period <= 53))
        normalized_settings = rule_settings(settings)
        uses_budget = (
            settings.get("acquisitionSettings", {}).get("isUsingAcquisitionBudget") is True
        )
        return RosterImport.model_validate(
            {
                "schema_version": 1,
                "scope": "league",
                "complete": True,
                "source_as_of": datetime.now(UTC),
                "roster_period": period,
                "account": {
                    "platform": "espn",
                    "external_account_id": key,
                    "display_name": "ESPN account"
                    if key.startswith("owner:")
                    else "ESPN public team",
                },
                "league": {
                    "platform": "espn",
                    "sport": "NFL",
                    "external_league_id": lookup.league_id,
                    "season": lookup.season,
                    "name": settings["name"],
                    "settings": normalized_settings,
                },
                "managed_external_team_id": lookup.team_id,
                "teams": [normalize_team(team, uses_budget) for team in teams],
            },
            context={"provider_observed": True},
        )
    except (ValueError, ValidationError, TypeError):
        raise EspnError("ESPN returned invalid roster or settings data") from None


def availability(lookup, status, offset, expected=None):
    _, _, teams = league(lookup, rosters=False)
    selected = selected_team(lookup, teams)
    if (
        expected is not None
        and account_key(lookup.mode, lookup.league_id, lookup.team_id, selected) != expected
    ):
        raise EspnError("ESPN owner evidence differs from this saved team", 401)
    requested = {"FA": "FREEAGENT", "W": "WAIVERS"}[status]
    data = fetch(
        lookup.league_id,
        lookup.season,
        lookup.mode,
        ("kona_player_info",),
        {
            "filterStatus": {"value": [requested]},
            "filterSlotIds": {"value": FANTASY_POOL_SLOTS},
            "limit": 25,
            "offset": offset,
            "sortPercOwned": {"sortPriority": 1, "sortAsc": False},
        },
    )
    rows = data.get("players")
    require(isinstance(rows, list) and len(rows) <= 25)
    items = []
    for row in rows:
        require(
            isinstance(row, dict) and row.get("status") == requested and row.get("onTeamId") == 0
        )
        player = player_metadata(row.get("player"), row.get("id"))
        require(isinstance(row.get("player").get("eligibleSlots"), list))
        require(set(row["player"]["eligibleSlots"]).intersection(FANTASY_POOL_SLOTS))
        items.append(player)
    require(len({item["provider_player_id"] for item in items}) == len(items))
    return {
        "items": items,
        "status": "free_agent" if status == "FA" else "waivers",
        "offset": offset,
        "next_offset": offset + len(items) if len(items) == 25 else None,
        "observed_at": datetime.now(UTC),
    }
