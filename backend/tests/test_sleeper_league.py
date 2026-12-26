import json
from pathlib import Path
from urllib.error import HTTPError, URLError

import pytest

from app.db import get_session
from app.players.models import Player, Sport
from app.providers import sleeper_league

ROOT = "/api/v1/profiles/sleeper"
SELECTION = {"league_id": "900", "season": 2026, "roster_id": "1", "user_id": "100"}


@pytest.fixture
def responses(monkeypatch):
    payload = json.loads((Path(__file__).parent / "fixtures" / "sleeper_league.json").read_text())
    monkeypatch.setattr(sleeper_league, "get", lambda path: payload[path])
    monkeypatch.setattr(
        sleeper_league,
        "load_catalog",
        lambda *args, **kwargs: {
            "123": {"full_name": "Example RB", "fantasy_positions": ["RB"]},
        },
    )
    return payload


def test_discover_preview_sync_refresh(client, responses):
    discovery = client.post(ROOT + "/leagues", json={"user": "example", "season": 2026})
    assert discovery.status_code == 200
    assert discovery.json()["account"]["user_id"] == "100"
    assert discovery.json()["leagues"][0]["size"] == 2
    choices = client.post(
        ROOT + "/teams", json={"league_id": "900", "season": 2026, "user_id": "100"}
    )
    assert choices.status_code == 200
    assert choices.json()[0]["relation"] == "co-owner"
    assert choices.json()[0]["name"] == "Test team"
    preview = client.post(ROOT + "/preview", json=SELECTION)
    assert preview.status_code == 200, preview.text
    assert preview.json()["entries"] == 7
    assert client.get("/api/v1/profiles/managed-teams").json()["total"] == 0
    result = client.post(ROOT + "/sync", json=SELECTION)
    assert result.status_code == 200, result.text
    managed = result.json()["managed_team_id"]
    url = f"/api/v1/profiles/managed-teams/{managed}/roster"
    roster = client.get(url).json()
    assert roster["snapshot"]["source"] == "sleeper"
    assert roster["snapshot"]["roster_count"] == 2
    assert roster["ownership_coverage"] == "complete_league"
    assert roster["waiver_state"]["waiver_budget_used"] == 12
    assert roster["settings_version"]["settings"]["scoring_weights"]["rec"] == 0.5
    assert roster["settings_version"]["settings"]["scoring_modifiers"] == []
    assert roster["settings_version"]["settings"]["waivers"]["mode"] == "faab"
    entries = {entry["provider_player_id"]: entry for entry in roster["entries"]}
    assert entries["123"]["slot_index"] == 2
    assert entries["123"]["eligible_positions"] == ["RB"]
    assert entries["KC"]["asset_type"] == "TEAM_DEFENSE"
    assert entries["124"]["slot_kind"] == "injured"
    assert entries["125"]["slot_kind"] == "taxi"
    assert entries["127"]["slot_index"] == 2  # Preserve observed overflow.
    refresh = client.post(ROOT + f"/managed-teams/{managed}/sync")
    assert refresh.status_code == 200
    assert refresh.json()["managed_team_id"] == managed
    assert client.get(url).json()["latest_attempt"]["source"] == "sleeper"


def test_partial_and_rate_limit_retain_snapshot(client, responses, monkeypatch):
    result = client.post(ROOT + "/sync", json=SELECTION).json()
    managed = result["managed_team_id"]
    refresh = ROOT + f"/managed-teams/{managed}/sync"
    read = f"/api/v1/profiles/managed-teams/{managed}/roster"
    responses["league/900/rosters"][1]["players"] = None
    assert client.post(refresh).status_code == 502
    assert client.get(read).json()["snapshot"]["id"] == result["snapshot_id"]
    assert client.get(read).json()["latest_attempt"]["status"] == "failed"

    def limited(path):
        raise sleeper_league.SleeperError("Sleeper rate limit reached. Try again later.", 429)

    monkeypatch.setattr(sleeper_league, "get", limited)
    assert client.post(refresh).status_code == 429
    roster = client.get(read).json()
    assert roster["snapshot"]["id"] == result["snapshot_id"]
    assert "rate limit" in roster["latest_attempt"]["error_summary"]
    assert client.get("/api/v1/imports/runs").json()["total"] == 0


def test_ownership_and_incomplete_league(client, responses):
    assert client.post(ROOT + "/sync", json={**SELECTION, "user_id": "102"}).status_code == 422
    responses["league/900/rosters"].pop()
    assert client.post(ROOT + "/sync", json=SELECTION).status_code == 502
    assert client.get("/api/v1/profiles/managed-teams").json()["total"] == 0


def test_transaction_history_is_scoped_sanitized_and_paginated(client, responses):
    result = client.post(ROOT + "/sync", json=SELECTION).json()
    managed = result["managed_team_id"]
    route = ROOT + f"/managed-teams/{managed}/transactions"
    with next(client.app.dependency_overrides[get_session]()) as session:
        session.add(
            Player(
                provider="sleeper:nfl", sport=Sport.NFL, provider_player_id="321", name="Test RB"
            )
        )
        session.commit()
    trade = {
        "type": "trade",
        "transaction_id": "1001",
        "roster_ids": [1, 2],
        "status": "complete",
        "created": 1700000000000,
        "status_updated": 1700000002000,
        "adds": {"321": 1, "322": 2},
        "drops": {"322": 1, "321": 2},
        "draft_picks": [
            {"season": "2027", "round": 2, "roster_id": 2, "previous_owner_id": 2, "owner_id": 1}
        ],
        "waiver_budget": [{"amount": 5, "sender": 1, "receiver": 2}],
        "metadata": {"note": "hidden provider note"},
        "creator": "hidden creator",
    }
    waiver = {
        "type": "waiver",
        "transaction_id": "1002",
        "roster_ids": [1],
        "status": "failed",
        "created": 1700000001000,
        "settings": {"waiver_bid": 0, "private": "hidden configuration"},
        "adds": {"323": 1},
        "drops": None,
    }
    pending = {**waiver, "transaction_id": "1003", "status": "pending", "created": 1700000000000}
    unrelated = {**waiver, "transaction_id": "1004", "roster_ids": [2], "adds": {"999": 2}}
    responses["league/900/transactions/11"] = [unrelated, waiver, pending, trade]
    response = client.get(route, params={"week": 11, "limit": 1})
    assert response.status_code == 200, response.text
    assert response.headers["cache-control"] == "no-store"
    assert "hidden" not in response.text
    result = response.json()
    assert result["total"] == 3 and result["next_offset"] == 1
    assert result["season"] == 2026 and result["week"] == 11
    [first] = result["items"]
    assert first["transaction_id"] == "1001"
    assert first["adds"] == [{"provider_player_id": "321", "name": "Test RB"}]
    assert first["drops"] == [{"provider_player_id": "322", "name": None}]
    assert first["draft_picks"] == [
        {"direction": "received", "season": 2027, "round": 2, "original_roster": 2}
    ]
    assert first["budget_transfers"] == [{"direction": "sent", "amount": 5}]
    rest = client.get(route, params={"week": 11, "offset": 1})
    assert rest.status_code == 200, rest.text
    assert "hidden" not in rest.text and "999" not in rest.text
    assert rest.json()["next_offset"] is None
    assert [row["status"] for row in rest.json()["items"]] == ["failed", "pending"]
    assert rest.json()["items"][0]["waiver_bid"] == 0
    assert client.get(route, params={"week": 19}).status_code == 422


def test_transaction_history_checks_ownership_and_rejects_invalid_response(client, responses):
    result = client.post(ROOT + "/sync", json=SELECTION).json()
    managed = result["managed_team_id"]
    route = ROOT + f"/managed-teams/{managed}/transactions?week=9"
    responses["league/900/rosters"][0]["co_owners"] = []
    assert client.get(route).status_code == 422
    responses["league/900/rosters"][0]["co_owners"] = ["100"]
    responses["league/900/transactions/9"] = [{"roster_ids": [1], "metadata": "hidden"}]
    failed = client.get(route)
    assert failed.status_code == 502
    assert "hidden" not in failed.text
    responses["league/900/transactions/9"] = []
    assert client.get(route).json()["items"] == []


@pytest.mark.parametrize(
    ("failure", "status"),
    [(HTTPError("example", 429, "private data", {}, None), 429), (URLError("private data"), 503)],
)
def test_transport_errors_are_sanitized(client, monkeypatch, failure, status):
    def fail(*args, **kwargs):
        raise failure

    monkeypatch.setattr(sleeper_league, "urlopen", fail)
    response = client.post(ROOT + "/leagues", json={"user": "example", "season": 2026})
    assert response.status_code == status
    assert "private data" not in response.text
