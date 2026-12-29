import json
import re
from datetime import UTC, datetime, timedelta
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import pytest
from cryptography.fernet import Fernet
from sqlalchemy import select

from app.core.config import Settings
from app.db import get_session
from app.profiles import yahoo_auth
from app.profiles.yahoo_models import YahooAuthorization, YahooConnection
from app.providers import yahoo, yahoo_scoreboard

ROOT = "/api/v1/profiles/yahoo"
FIXTURES = Path(__file__).parent / "fixtures" / "yahoo"
TRANSACTIONS = "league/460.l.42/transactions;team_key=460.l.42.t.1;count=25"


@pytest.fixture
def provider(monkeypatch):
    settings = Settings(
        yahoo_client_id="fake-client",
        yahoo_client_secret="fake-secret",
        yahoo_token_key=Fernet.generate_key().decode(),
        yahoo_redirect_uri="http://localhost:3000" + ROOT + "/callback",
    )
    monkeypatch.setattr(yahoo_auth, "get_settings", lambda: settings)
    routes = {
        "users;use_login=1": "user.xml",
        "users;use_login=1/games;game_codes=nba;seasons=2024;game_types=full/teams": "teams.xml",
        "users;use_login=1/games;game_keys=460/teams": "teams.xml",
        "league/460.l.42": "league.xml",
        "league/460.l.42/settings": "league.xml",
        "league/460.l.42/teams/roster;date=2025-04-13": "rosters.xml",
        "league/460.l.42/players;status=FA;start=0;count=25": "available.xml",
        "league/460.l.42/players;status=W;start=0;count=25": "available.xml",
        TRANSACTIONS: "transactions.xml",
        "league/460.l.42/scoreboard": "scoreboard.xml",
        "league/460.l.42/scoreboard;week=8": "scoreboard.xml",
        "league/460.l.42/scoreboard;week=9": "scoreboard.xml",
    }
    responses = {key: (FIXTURES / name).read_bytes() for key, name in routes.items()}
    grants = []

    def read(request, *, token_request=False):
        if token_request:
            grant = parse_qs(request.data.decode())
            grants.append(grant)
            if grant["grant_type"] == ["authorization_code"]:
                return json.dumps(
                    {
                        "access_token": "fake-access",
                        "refresh_token": "fake-refresh",
                        "expires_in": 3600,
                    }
                ).encode()
            assert grant["refresh_token"] == ["fake-refresh"]
            return json.dumps(
                {"access_token": "new-access", "refresh_token": "new-refresh", "expires_in": 3600}
            ).encode()
        assert request.headers["Authorization"] in ("Bearer fake-access", "Bearer new-access")
        assert request.get_method() == "GET"
        return responses[request.full_url.removeprefix(yahoo.API_URL)]

    monkeypatch.setattr(yahoo, "read", read)
    return responses, grants


def authorize(client):
    response = client.post(ROOT + "/authorize")
    assert response.status_code == 200
    params = parse_qs(urlsplit(response.json()["authorization_url"]).query)
    assert params["scope"] == ["fspt-r"]
    assert "fake-secret" not in response.text
    return params["state"][0]


def connected(client):
    state = authorize(client)
    response = client.get(
        ROOT + "/callback", params={"state": state, "code": "example-code"}, follow_redirects=False
    )
    assert response.status_code == 303
    assert response.headers["location"] == "/?yahoo=connected#teams"
    status = client.get(ROOT + "/status").json()
    assert status["connections"][0]["status"] == "connected"
    assert "fake-access" not in json.dumps(status)
    return status["connections"][0]["account_id"]


def selection(account_id):
    return {
        "account_id": account_id,
        "season": 2024,
        "league_key": "460.l.42",
        "team_key": "460.l.42.t.1",
    }


def test_callback_requires_browser_state_and_consumes_it(client, provider):
    state = authorize(client)
    forged = client.get(
        ROOT + "/callback", params={"state": "x" * 43, "code": "example"}, follow_redirects=False
    )
    assert "invalid_state" in forged.headers["location"]
    assert not provider[1]
    client.cookies.set(yahoo_auth.STATE_COOKIE, state, path=ROOT + "/callback")
    ok = client.get(
        ROOT + "/callback", params={"state": state, "code": "example"}, follow_redirects=False
    )
    assert "connected" in ok.headers["location"]
    client.cookies.set(yahoo_auth.STATE_COOKIE, state, path=ROOT + "/callback")
    replay = client.get(
        ROOT + "/callback", params={"state": state, "code": "example"}, follow_redirects=False
    )
    assert "invalid_state" in replay.headers["location"]
    assert len(provider[1]) == 1
    with next(client.app.dependency_overrides[get_session]()) as session:
        connection = session.scalar(select(YahooConnection))
        assert connection.access_token != "fake-access"
        assert connection.refresh_token != "fake-refresh"


def test_expired_callback_cannot_exchange_code(client, provider):
    state = authorize(client)
    with next(client.app.dependency_overrides[get_session]()) as session:
        attempt = session.scalar(select(YahooAuthorization))
        attempt.expires_at = datetime.now(UTC) - timedelta(seconds=1)
        session.commit()
    response = client.get(
        ROOT + "/callback", params={"state": state, "code": "example"}, follow_redirects=False
    )
    assert "invalid_state" in response.headers["location"]
    assert not provider[1]


def test_discovery_snapshot_availability_and_disconnect(client, provider):
    account_id = connected(client)
    data = selection(account_id)
    teams = client.post(ROOT + "/teams", json={"account_id": account_id, "season": 2024})
    assert teams.status_code == 200, teams.text
    assert teams.json()[0]["league_key"] == data["league_key"]
    preview = client.post(ROOT + "/preview", json=data)
    assert preview.status_code == 200, preview.text
    assert preview.json()["entries"] == 5
    assert client.get("/api/v1/profiles/managed-teams").json()["total"] == 0
    result = client.post(ROOT + "/sync", json=data)
    assert result.status_code == 200, result.text
    managed = result.json()["managed_team_id"]
    url = f"/api/v1/profiles/managed-teams/{managed}/roster"
    roster = client.get(url).json()
    assert roster["snapshot"]["source"] == "yahoo"
    assert roster["snapshot"]["roster_date"] == "2025-04-13"
    assert roster["snapshot"]["roster_count"] == 2
    assert roster["ownership_coverage"] == "complete_league"
    settings = roster["settings_version"]["settings"]
    assert settings["scoring_format"] == "categories"
    assert settings["lineup_locks"]["mode"] == "game_start"
    assert settings["waivers"]["mode"] == "rolling"
    assert settings["categories"][1]["direction"] == "lower"
    assert settings["transactions"]["weekly_add_limit"]["maximum"] == 4
    entries = {entry["provider_player_id"]: entry for entry in roster["entries"]}
    assert entries["101"]["eligible_positions"] == ["PG", "SG", "G", "Util"]
    assert entries["103"]["slot_kind"] == "injured"
    assert entries["105"]["eligible_positions"] is None
    assert roster["waiver_state"]["waiver_position"] == 2
    for status, label in (("FA", "free_agent"), ("W", "waivers")):
        page = client.get(ROOT + f"/managed-teams/{managed}/availability?status={status}")
        assert page.status_code == 200
        assert page.json()["status"] == label
        assert page.json()["items"][0]["provider_player_id"] == "106"
        assert page.json()["next_offset"] is None
    assert client.post(ROOT + f"/accounts/{account_id}/disconnect").status_code == 204
    assert client.get(ROOT + "/status").json()["connections"] == []
    assert client.get(url).json()["snapshot"]["id"] == result.json()["snapshot_id"]
    assert client.post(ROOT + f"/managed-teams/{managed}/sync").status_code == 401


def test_recent_transactions_are_scoped_to_the_saved_yahoo_team(client, provider):
    account_id = connected(client)
    result = client.post(ROOT + "/sync", json=selection(account_id))
    assert result.status_code == 200, result.text
    managed = result.json()["managed_team_id"]
    url = ROOT + f"/managed-teams/{managed}/transactions"
    response = client.get(url)
    assert response.status_code == 200, response.text
    assert response.headers["cache-control"] == "no-store"
    page = response.json()
    assert (page["season"], page["week"], page["total"], page["next_offset"]) == (
        2024,
        None,
        2,
        None,
    )
    trade, claim = page["items"]
    assert trade["kind"] == "trade" and trade["status"] == "complete"
    assert trade["adds"] == [{"provider_player_id": "104", "name": "Example Trade"}]
    assert claim["kind"] == "waiver" and claim["waiver_bid"] == 0
    assert claim["adds"] == [{"provider_player_id": "106", "name": "Example Claim"}]
    assert claim["drops"] == [{"provider_player_id": "101", "name": None}]
    assert claim["created_at"] == "2025-04-07T04:26:40Z"
    assert all(
        secret not in response.text
        for secret in ("Private note", "Other Team Player", "fake-access")
    )

    responses, _ = provider
    feed = responses[TRANSACTIONS]
    responses[TRANSACTIONS] = feed.replace(b"<league_key>460.l.42", b"<league_key>460.l.99")
    assert client.get(url).status_code == 502
    responses[TRANSACTIONS] = (
        b'<fantasy_content xmlns="http://fantasysports.yahooapis.com/fantasy/v2/base.rng">'
        b"<league><league_key>460.l.42</league_key>"
        b"<transactions count='0'/></league></fantasy_content>"
    )
    empty = client.get(url)
    assert empty.status_code == 200, empty.text
    assert empty.json()["items"] == []
    responses["users;use_login=1/games;game_keys=460/teams"] = responses[
        "users;use_login=1/games;game_keys=460/teams"
    ].replace(b".t.1", b".t.7")
    del responses[TRANSACTIONS]
    assert client.get(url).status_code == 422
    assert client.post(ROOT + f"/accounts/{account_id}/disconnect").status_code == 204
    assert client.get(url).status_code == 401


def test_dated_lineup_checks_team_and_date_without_replacing_current_snapshot(client, provider):
    account_id = connected(client)
    responses, _ = provider
    synced = client.post(ROOT + "/sync", json=selection(account_id))
    assert synced.status_code == 200, synced.text
    managed = synced.json()["managed_team_id"]
    path = "team/460.l.42.t.1/roster;date=2025-04-12"
    roster_feed = (FIXTURES / "rosters.xml").read_bytes()
    team = re.search(rb"<team>.*?</team>", roster_feed, flags=re.DOTALL).group()
    root = b'<fantasy_content xmlns="http://fantasysports.yahooapis.com/fantasy/v2/base.rng">'
    feed = root + team + b"</fantasy_content>"
    matching = feed.replace(b"2025-04-13", b"2025-04-12")
    responses[path] = matching
    url = ROOT + f"/managed-teams/{managed}/lineup"
    query = {"lineup_date": "2025-04-12"}

    preview = client.get(url, params=query)
    assert preview.status_code == 200, preview.text
    assert preview.headers["cache-control"] == "no-store"
    assert preview.json()["lineup_date"] == query["lineup_date"]
    assert preview.json()["team_name"] == "Example Team"
    assert [(entry["slot"], entry["slot_kind"]) for entry in preview.json()["entries"]] == [
        ("PG", "starter"),
        ("Util", "starter"),
        ("IL+", "injured"),
        ("BN", "bench"),
    ]
    assert "fake-access" not in preview.text
    roster = client.get(f"/api/v1/profiles/managed-teams/{managed}/roster").json()
    assert roster["snapshot"]["id"] == synced.json()["snapshot_id"]
    assert roster["snapshot"]["roster_date"] == "2025-04-13"

    responses[path] = feed
    assert client.get(url, params=query).status_code == 502
    responses[path] = matching.replace(b"460.l.42.t.1", b"460.l.42.t.2")
    assert client.get(url, params=query).status_code == 502
    responses[path] = re.sub(
        rb"(<selected_position>\s*<coverage_type>date</coverage_type>\s*<date>)2025-04-12",
        rb"\g<1>2025-04-11",
        matching,
        count=1,
    )
    assert client.get(url, params=query).status_code == 502
    assert client.get(url, params={"lineup_date": "2025-10-01"}).status_code == 422

    assert client.post(ROOT + f"/accounts/{account_id}/disconnect").status_code == 204
    assert client.get(url, params=query).status_code == 401


def test_scoreboard_preserves_raw_shots_provider_results_and_exact_week(
    client, provider, monkeypatch
):
    account_id = connected(client)
    responses, _ = provider
    settings_path = "league/460.l.42/settings"
    additional = "".join(
        f"<stat><stat_id>{key}</stat_id><enabled>1</enabled><sort_order>1</sort_order></stat>"
        for key in (5, 8, 10, 15, 16, 17, 18)
    ).encode()
    responses[settings_path] = responses[settings_path].replace(
        b"</stats>", additional + b"</stats>"
    )
    synced = client.post(ROOT + "/sync", json=selection(account_id))
    assert synced.status_code == 200, synced.text
    managed = synced.json()["managed_team_id"]
    url = ROOT + f"/managed-teams/{managed}/scoreboard"

    current = client.get(url)
    assert current.status_code == 200, current.text
    assert current.headers["cache-control"] == "no-store"
    body = current.json()
    assert (body["week"], body["mode"], body["status"]) == (8, "one_win", "final")
    assert body["before_start"] is False
    assert (body["starts_on"], body["ends_on"]) == ("2024-12-09", "2024-12-15")
    assert body["own"]["totals"] == {
        "field_goal_pct": 50,
        "field_goal_pct_attempts": 100,
        "points": 138,
        "turnovers": 0,
    }
    assert body["own"]["reported_rates"] == {"field_goal_pct": 50, "free_throw_pct": 75}
    roster_list = client.get(
        f"/api/v1/profiles/managed-teams/{managed}/matchup-baseline",
        params={"snapshot_id": synced.json()["snapshot_id"]},
    )
    assert roster_list.status_code == 200, roster_list.text
    assert [team["id"] for team in roster_list.json()["opponents"]] == [body["opponent_team_id"]]
    assert body["opponent_team_id"] is not None
    assert body["opponent"]["totals"]["field_goal_pct_attempts"] == 100
    assert body["opponent"]["totals"]["free_throw_pct_attempts"] == 16
    assert body["category_results"] == {
        "points": "win",
        "turnovers": "tie",
        "free_throw_pct": "loss",
    }
    assert body["final_result"] == "win"
    assert "Private fixture manager" not in current.text
    assert "fake-access" not in current.text
    assert client.get(url, params={"week": 8}).status_code == 200
    assert client.get(url, params={"week": 9}).status_code == 502

    feed = responses["league/460.l.42/scoreboard"]
    scheduled = (
        feed.replace(b"<week>8</week>", b"<week>9</week>")
        .replace(b"<status>postevent</status>", b"<status>preevent</status>")
        .replace(b"2024-12-09", b"2024-12-16")
        .replace(b"2024-12-15", b"2024-12-22")
    )
    responses["league/460.l.42/scoreboard;week=9"] = re.sub(
        rb"<(team_stats|stat_winners)>.*?</\1>", b"", scheduled, flags=re.DOTALL
    )

    now = datetime(2024, 12, 16, 2, tzinfo=UTC)

    class FixedClock(datetime):
        @classmethod
        def now(cls, tz=None):
            return now.astimezone(tz)

    monkeypatch.setattr(yahoo_scoreboard, "datetime", FixedClock)
    next_week = client.get(url, params={"week": 9})
    assert next_week.status_code == 200, next_week.text
    assert next_week.json()["status"] == "scheduled"
    assert next_week.json()["before_start"] is True
    assert next_week.json()["opponent"]["name"] == "Example opponent"
    assert next_week.json()["opponent_team_id"] == body["opponent_team_id"]
    assert next_week.json()["own"]["totals"] == {}
    assert next_week.json()["final_result"] is None
    now = datetime(2024, 12, 16, 5, tzinfo=UTC)
    assert client.get(url, params={"week": 9}).json()["before_start"] is False

    responses["league/460.l.42/scoreboard"] = feed.replace(b"460.l.42.t.2", b"460.l.42.t.9")
    unmatched = client.get(url)
    assert unmatched.status_code == 200, unmatched.text
    assert unmatched.json()["opponent"]["name"] == "Example opponent"
    assert unmatched.json()["opponent_team_id"] is None

    responses["league/460.l.42/scoreboard"] = feed.replace(b"460.l.42.t.2", b"460.l.99.t.2")
    assert client.get(url).status_code == 502
    responses["league/460.l.42/scoreboard"] = feed.replace(b"460.l.42.t.1", b"460.l.42.t.3")
    no_matchup = client.get(url)
    assert no_matchup.status_code == 200, no_matchup.text
    assert no_matchup.json()["status"] == "no_matchup"
    assert no_matchup.json()["opponent"] is None

    assert client.post(ROOT + f"/accounts/{account_id}/disconnect").status_code == 204
    assert client.get(url).status_code == 401


def test_refresh_rotation_and_partial_or_rate_limit_failure(client, provider, monkeypatch):
    account_id = connected(client)
    with next(client.app.dependency_overrides[get_session]()) as session:
        connection = session.scalar(select(YahooConnection))
        connection.expires_at = datetime.now(UTC) - timedelta(seconds=1)
        session.commit()
    data = selection(account_id)
    result = client.post(ROOT + "/sync", json=data)
    assert result.status_code == 200, result.text
    assert provider[1][-1]["grant_type"] == ["refresh_token"]
    with next(client.app.dependency_overrides[get_session]()) as session:
        connection = session.scalar(select(YahooConnection))
        _, cipher = yahoo_auth.configuration()
        assert yahoo_auth.decode(cipher, connection.refresh_token) == "new-refresh"

    managed = result.json()["managed_team_id"]
    refresh = ROOT + f"/managed-teams/{managed}/sync"
    url = f"/api/v1/profiles/managed-teams/{managed}/roster"
    path = "league/460.l.42/teams/roster;date=2025-04-13"
    provider[0][path] = provider[0][path].replace(b'<teams count="2">', b'<teams count="3">')
    assert client.post(refresh).status_code == 502
    roster = client.get(url).json()
    assert roster["snapshot"]["id"] == result.json()["snapshot_id"]
    assert roster["latest_attempt"]["status"] == "failed"

    def rate_limited(*args, **kwargs):
        raise yahoo.YahooError("Yahoo rate limit reached. Try again later.", 429)

    monkeypatch.setattr(yahoo, "read", rate_limited)
    assert client.post(refresh).status_code == 429
    assert client.get(url).json()["snapshot"]["id"] == result.json()["snapshot_id"]
    assert client.get("/api/v1/imports/runs").json()["total"] == 0


def test_expired_refresh_requires_reconnect(client, provider, monkeypatch):
    account_id = connected(client)
    with next(client.app.dependency_overrides[get_session]()) as session:
        connection = session.scalar(select(YahooConnection))
        connection.expires_at = datetime.now(UTC) - timedelta(seconds=1)
        session.commit()

    def invalid_grant(*args, **kwargs):
        raise yahoo.YahooError("Yahoo access expired. Reconnect your account.", 401)

    monkeypatch.setattr(yahoo, "exchange", invalid_grant)
    response = client.post(ROOT + "/teams", json={"account_id": account_id, "season": 2024})
    assert response.status_code == 401
    assert client.get(ROOT + "/status").json()["connections"][0]["status"] == "reconnect_required"
    with next(client.app.dependency_overrides[get_session]()) as session:
        connection = session.scalar(select(YahooConnection))
        assert connection.access_token is None
        assert connection.refresh_token is None
