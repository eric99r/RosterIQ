from uuid import uuid4

import pytest
from sqlalchemy import func, select

from app.db import get_session
from app.profiles.models import FantasyTeam, LeagueSettingsVersion, ManagedTeam
from app.profiles.schemas import LeagueSettings

ROOT = "/api/v1/profiles"

NBA = {
    "league_size": 10,
    "scoring_format": "categories",
    "categories": [{"key": "PTS", "direction": "higher"}, {"key": "TO", "direction": "lower"}],
    "scoring_modifiers": [],
    "roster_slots": [
        {"slot": "G", "kind": "starter", "count": 2, "eligible_positions": ["PG", "SG"]},
        {"slot": "BN", "kind": "bench", "count": 3, "eligible_positions": []},
    ],
    "lineup_locks": {"mode": "game_start", "details": {}},
    "waivers": {"mode": "rolling", "details": {"duration_days": 2}},
    "transactions": {
        "weekly_add_limit": {"maximum": 4},
        "season_add_limit": {"maximum": None},
        "details": {},
    },
}
NFL = {
    **NBA,
    "league_size": 12,
    "scoring_format": "points",
    "categories": None,
    "scoring_weights": {"receptions": 1.0, "rushing_yards": 0.1, "passing_tds": 4.0},
    "scoring_modifiers": [{"rule": "passing_bonus", "parameters": {"yards": 300, "points": 3}}],
    "roster_slots": [
        {"slot": "FLEX", "kind": "starter", "count": 1, "eligible_positions": ["RB", "WR", "TE"]},
        {"slot": "IR", "kind": "injured", "count": 1, "eligible_positions": []},
    ],
    "waivers": {"mode": "faab", "details": {"budget": 100}},
}


def post(client, path, data):
    response = client.post(ROOT + path, json=data)
    assert response.status_code == 201, response.text
    assert client.get(response.headers["Location"]).json() == response.json()
    return response.json()


def account(client, platform, external="acct-001"):
    return post(client, "/accounts", {"platform": platform, "external_account_id": external})


def league(client, platform, sport, settings=None, season=2026):
    data = {
        "platform": platform,
        "sport": sport,
        "external_league_id": "league-001",
        "season": season,
        "name": "Synthetic league",
    }
    if settings is not None:
        data["settings"] = settings
    return post(client, "/league-seasons", data)


def manage(client, a, league_row, external="team-01", name="Synthetic team"):
    return post(
        client,
        "/managed-teams",
        {
            "account_id": a["id"],
            "league_season_id": league_row["id"],
            "external_team_id": external,
            "name": name,
        },
    )


def test_three_platform_profiles_and_shared_league(client):
    teams = []
    for platform, sport, settings in [
        ("yahoo", "NBA", NBA),
        ("espn", "NFL", NFL),
        ("sleeper", "NFL", {**NFL, "league_size": 10}),
    ]:
        a = account(client, platform)
        league_row = league(client, platform, sport, settings)
        managed = manage(client, a, league_row)
        assert managed["league"]["current_settings"]["configuration_complete"]
        assert managed["league"]["current_settings"]["settings"] == LeagueSettings.model_validate(
            settings
        ).model_dump(mode="json")
        teams.append(managed)
    assert len({row["team"]["id"] for row in teams}) == 3
    assert client.get(ROOT + "/managed-teams?sport=NFL").json()["total"] == 2
    assert client.get(ROOT + "/league-seasons?platform=yahoo&sport=NBA").json()["total"] == 1
    assert client.get(ROOT + "/accounts?platform=sleeper").json()["total"] == 1
    second = account(client, "sleeper", "acct-002")
    shared = manage(client, second, teams[2]["league"])
    assert shared["id"] != teams[2]["id"]
    assert shared["team"]["id"] == teams[2]["team"]["id"]
    assert shared["league"]["id"] == teams[2]["league"]["id"]
    assert client.get(ROOT + "/managed-teams?account_id=" + second["id"]).json()["items"] == [
        shared
    ]
    assert client.get(ROOT + "/league-seasons").json()["total"] == 3
    assert client.get(ROOT + "/managed-teams?limit=1&offset=1").json()["total"] == 4
    with next(client.app.dependency_overrides[get_session]()) as session:
        assert session.scalar(select(func.count()).select_from(FantasyTeam)) == 3
        assert session.scalar(select(func.count()).select_from(ManagedTeam)) == 4


def test_unknown_settings_and_version_replay(client):
    a = account(client, "espn")
    league_row = league(client, "espn", "NFL")
    v1 = league_row["current_settings"]
    assert v1["version"] == 1 and not v1["configuration_complete"]
    assert "scoring_format" in v1["missing_settings"]
    assert v1["settings"]["league_size"] is None
    m = manage(client, a, league_row)
    url = ROOT + "/league-seasons/" + league_row["id"] + "/settings"
    response = client.post(url, json=NFL)
    assert response.status_code == 201, response.text
    v2 = response.json()
    assert v2["version"] == 2 and v2["configuration_complete"]
    assert v2["settings"]["transactions"]["season_add_limit"] == {"maximum": None}
    assert client.post(url, json=NFL).status_code == 200
    assert client.post(url, json=NFL).json() == v2
    assert client.get(url + "/1").json() == v1
    assert client.get(url).json()["total"] == 2
    updated = client.get(ROOT + "/managed-teams/" + m["id"]).json()
    assert updated["league"]["current_settings"] == v2
    partial = {**NFL, "scoring_weights": {"receptions": None, "passing_tds": 4}}
    v3 = client.post(url, json=partial).json()
    assert v3["version"] == 3 and not v3["configuration_complete"]
    assert "scoring_weights.receptions" in v3["missing_settings"]
    with next(client.app.dependency_overrides[get_session]()) as session:
        assert session.scalar(select(func.count()).select_from(LeagueSettingsVersion)) == 3


def test_duplicate_ids_cross_platform_and_season_rollover(client):
    a = account(client, "sleeper")
    league_row = league(client, "sleeper", "NFL", NFL)
    m = manage(client, a, league_row)
    assert (
        client.post(
            ROOT + "/accounts", json={"platform": "sleeper", "external_account_id": "acct-001"}
        ).status_code
        == 409
    )
    duplicate = {
        "platform": "sleeper",
        "sport": "NFL",
        "external_league_id": "league-001",
        "season": 2026,
    }
    assert client.post(ROOT + "/league-seasons", json=duplicate).status_code == 409
    team = {
        "account_id": a["id"],
        "league_season_id": league_row["id"],
        "external_team_id": "team-01",
    }
    assert client.post(ROOT + "/managed-teams", json=team).status_code == 409
    other = account(client, "yahoo")
    assert (
        client.post(ROOT + "/managed-teams", json={**team, "account_id": other["id"]}).status_code
        == 422
    )
    next_season = league(client, "sleeper", "NFL", NFL, 2027)
    next_team = manage(client, a, next_season)
    assert next_team["team"]["id"] != m["team"]["id"]
    assert next_season["current_settings"]["version"] == 1
    assert client.get(ROOT + "/managed-teams?season=2027").json()["items"] == [next_team]
    assert client.get(ROOT + "/managed-teams").json()["total"] == 2
    same_platform_other_sport = league(client, "sleeper", "NBA", NBA)
    assert same_platform_other_sport["id"] != league_row["id"]


@pytest.mark.parametrize(
    "settings",
    [
        {"league_size": 1},
        {"league_size": True},
        {"scoring_format": "categories"},
        {"scoring_format": "points", "categories": [{"key": "PTS"}]},
        {"scoring_weights": {"passing_tds": True}},
        {"roster_slots": [{"slot": "RB", "kind": "starter", "count": 0}]},
        {"roster_slots": [{"slot": "RB", "kind": "starter", "count": 1, "eligible_positions": []}]},
        {"roster_slots": [{"slot": "RB", "kind": "starter", "count": 1}] * 2},
        {"transactions": {"weekly_add_limit": {"maximum": -1}}},
        {"unexpected": True},
    ],
)
def test_invalid_nfl_settings(client, settings):
    response = client.post(
        ROOT + "/league-seasons",
        json={
            "platform": "espn",
            "sport": "NFL",
            "season": 2026,
            "external_league_id": "bad",
            "settings": settings,
        },
    )
    assert response.status_code == 422, response.text
    assert client.get(ROOT + "/league-seasons").json()["total"] == 0


def test_missing_records_and_private_profile_boundary(client):
    assert client.get(ROOT + "/accounts/" + str(uuid4())).status_code == 404
    assert client.get(ROOT + "/league-seasons/" + str(uuid4())).status_code == 404
    assert client.get(ROOT + "/managed-teams/" + str(uuid4())).status_code == 404
    assert (
        client.post(
            ROOT + "/accounts",
            json={"platform": "yahoo", "external_account_id": "abc", "access_token": "private"},
        ).status_code
        == 422
    )
    a = account(client, "yahoo", "private-account-example")
    league_row = league(client, "yahoo", "NBA", NBA)
    manage(client, a, league_row, name="Private synthetic roster")
    for path in ("/api/v1/players", "/api/v1/discovery/players", "/api/v1/imports/runs"):
        response = client.get(path)
        assert response.status_code == 200
        assert "Private synthetic roster" not in response.text
        assert "private-account-example" not in response.text
    assert client.get(ROOT + "/managed-teams").json()["total"] == 1
