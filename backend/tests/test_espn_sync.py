import json
from copy import deepcopy
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import parse_qs, urlsplit

import pytest
from sqlalchemy import select

from app.core.config import Settings
from app.db import get_session
from app.identities.models import AssetType, ProviderIdentity
from app.identities.schemas import IdentityInput
from app.identities.service import create_asset_for_identity, resolve_identity
from app.nfl import espn_identity_import
from app.nfl.defense_provider import TEAMS
from app.players.models import Sport
from app.providers import espn_league
from app.providers.sleeper import import_catalog

ROOT = "/api/v1/profiles/espn"
OWNER = "{11111111-1111-4111-8111-111111111111}"
SELECTION = {"league_id": "900", "team_id": "1", "season": 2026, "mode": "public"}


@pytest.fixture
def provider(monkeypatch):
    payload = json.loads((Path(__file__).parent / "fixtures" / "espn_league.json").read_text())
    settings = Settings(espn_s2="", espn_swid="")
    monkeypatch.setattr(espn_league, "get_settings", lambda: settings)
    private = deepcopy(payload["league"])
    private["id"] = 901
    private["settings"]["isPublic"] = False
    private["settings"]["name"] = "Example private league"
    private["teams"][0]["name"] = "Example private team"
    calls = []

    def read(url, mode, headers):
        parsed = urlsplit(url)
        calls.append((parsed.hostname, mode, bool(headers.get("Cookie"))))
        assert (headers.get("Cookie") is not None) == (mode == "private")
        if mode == "private":
            assert headers["Cookie"] == "espn_s2=synthetic-token%2F123=; SWID=" + OWNER
        if parsed.hostname == "fan.api.espn.com":
            return payload["fan"]
        if "kona_player_info" in parsed.query:
            return payload["pool"]
        if "mTransactions2" in parsed.query:
            assert parse_qs(parsed.query)["scoringPeriodId"] == ["11"]
            return payload["transactions"]
        if parsed.path.endswith("/900"):
            return payload["league"]
        if parsed.path.endswith("/901"):
            if mode == "public":
                raise espn_league.EspnError("ESPN denied public access", 401)
            return private
        raise AssertionError("Unexpected provider URL")

    monkeypatch.setattr(espn_league, "read_json", read)
    return payload, settings, calls


def private_config(provider):
    from pydantic import SecretStr

    provider[1].espn_s2 = SecretStr("synthetic-token%2F123=")
    provider[1].espn_swid = SecretStr(OWNER)


def test_public_sync_and_related_team_discovery(client, provider):
    result = client.post(
        ROOT + "/teams", json={k: v for k, v in SELECTION.items() if k != "team_id"}
    )
    assert result.status_code == 200
    assert result.json()["size"] == 2
    choices = client.post(ROOT + "/account-teams", json=SELECTION)
    assert choices.status_code == 200, choices.text
    assert [choice["access"] for choice in choices.json()["teams"]] == [
        "available",
        "authentication_required",
    ]
    assert OWNER not in choices.text
    preview = client.post(ROOT + "/preview", json=SELECTION)
    assert preview.status_code == 200, preview.text
    assert preview.json()["entries"] == 4
    assert preview.json()["roster_period"] == 16
    assert client.get("/api/v1/profiles/managed-teams").json()["total"] == 0
    result = client.post(ROOT + "/sync", json=SELECTION)
    assert result.status_code == 200, result.text
    managed = result.json()["managed_team_id"]
    url = f"/api/v1/profiles/managed-teams/{managed}/roster"
    roster = client.get(url).json()
    assert roster["snapshot"]["source"] == "espn"
    assert roster["ownership_coverage"] == "complete_league"
    assert roster["snapshot"]["roster_period"] == 16
    settings = roster["settings_version"]["settings"]
    assert settings["scoring_weights"]["espn:41"] == 0.5
    assert settings["scoring_modifiers"][0]["parameters"]["points_overrides"] == {"0": 4}
    assert settings["transactions"]["weekly_add_limit"]["maximum"] == 4
    assert settings["transactions"]["season_add_limit"]["maximum"] is None
    assert roster["waiver_state"]["acquisitions"] == 11
    assert roster["waiver_state"]["waiver_budget_used"] is None
    entries = {entry["provider_player_id"]: entry for entry in roster["entries"]}
    assert entries["-16012"]["asset_type"] == "TEAM_DEFENSE"
    assert entries["222"]["slot_kind"] == "bench"
    assert entries["111"]["eligible_positions"] == ["QB", "OP", "BN"]
    page = client.get(ROOT + f"/managed-teams/{managed}/availability")
    assert page.status_code == 200, page.text
    assert page.json()["items"][0]["provider_player_id"] == "444"
    assert page.json()["status"] == "free_agent"
    assert all(not sent_cookie for _, _, sent_cookie in provider[2])

    # One authenticated account can connect both teams, and the existing public
    # team retains its ID and snapshots after the session is configured.
    private_config(provider)
    choices = client.post(ROOT + "/account-teams", json={"season": 2026, "mode": "private"})
    assert choices.status_code == 200, choices.text
    assert choices.json()["ownership_verified"] is True
    assert all(choice["access"] == "available" for choice in choices.json()["teams"])
    same = client.post(ROOT + "/sync", json={**SELECTION, "mode": "private"})
    assert same.status_code == 200
    assert same.json()["managed_team_id"] == managed
    second = client.post(ROOT + "/sync", json={**SELECTION, "league_id": "901", "mode": "private"})
    assert second.status_code == 200, second.text
    profiles = client.get("/api/v1/profiles/managed-teams").json()
    assert profiles["total"] == 2
    assert len({team["account"]["id"] for team in profiles["items"]}) == 1
    assert OWNER not in json.dumps(profiles)
    assert "synthetic-token" not in json.dumps(profiles)


def test_private_configuration_and_ownership(client, provider):
    assert client.get(ROOT + "/status").json() == {"private_configured": False}
    assert (
        client.post(ROOT + "/account-teams", json={"season": 2026, "mode": "private"}).status_code
        == 503
    )
    private_config(provider)
    assert client.get(ROOT + "/status").json() == {"private_configured": True}
    result = client.post(ROOT + "/sync", json={**SELECTION, "mode": "private", "team_id": "2"})
    assert result.status_code == 422
    assert client.get("/api/v1/profiles/managed-teams").json()["total"] == 0


def test_transactions_match_signed_in_team_period_and_eligibility(client, provider):
    saved = client.post(ROOT + "/sync", json=SELECTION).json()
    route = ROOT + f"/managed-teams/{saved['managed_team_id']}/transactions"
    before = len(provider[2])
    assert client.get(route, params={"week": 11}).status_code == 401
    assert len(provider[2]) == before
    private_config(provider)
    provider[0]["league"]["settings"]["acquisitionSettings"]["isUsingAcquisitionBudget"] = True
    base = {
        "scoringPeriodId": 11,
        "teamId": 1,
        "status": "EXECUTED",
        "type": "ROSTER",
        "processDate": 1700000003000,
        "proposedDate": 1700000001000,
        "memberId": "private owner evidence",
        "items": [
            {
                "type": "LINEUP",
                "playerId": 111,
                "fromTeamId": 0,
                "toTeamId": 0,
                "fromLineupSlotId": 20,
                "toLineupSlotId": 0,
            }
        ],
    }
    provider[0]["transactions"] = {
        "id": 900,
        "seasonId": 2026,
        "transactions": [
            {**base, "id": "lineup"},
            {
                **base,
                "id": "failed-claim",
                "type": "WAIVER",
                "status": "FAILED_INVALIDPLAYERSOURCE",
                "bidAmount": 0,
                "processDate": 0,
                "items": [{"type": "ADD", "playerId": 333, "fromTeamId": 0, "toTeamId": 1}],
            },
            {
                **base,
                "id": "trade",
                "teamId": 2,
                "type": "TRADE_ACCEPT",
                "items": [
                    {"type": "TRADE", "playerId": 444, "fromTeamId": 2, "toTeamId": 1},
                    {"type": "TRADE", "playerId": 555, "fromTeamId": 1, "toTeamId": 2},
                    {"type": "TRADE", "playerId": 999, "fromTeamId": 2, "toTeamId": 3},
                ],
            },
            {**base, "id": "canceled", "type": "WAIVER", "status": "CANCELED", "items": []},
            {**base, "id": "unrelated", "teamId": 2},
            {**base, "id": "different-week", "scoringPeriodId": 12},
            {**base, "id": "unassigned-week", "scoringPeriodId": 0},
        ],
    }
    response = client.get(route, params={"week": 11})
    assert response.status_code == 200, response.text
    assert response.headers["cache-control"] == "no-store"
    assert "private owner evidence" not in response.text
    assert "synthetic-token" not in response.text and "999" not in response.text
    rows = {item["transaction_id"]: item for item in response.json()["items"]}
    assert set(rows) == {"lineup", "failed-claim", "trade", "canceled"}
    lineup = rows["lineup"]["lineup_moves"]
    assert [(move["from_slot"], move["to_slot"]) for move in lineup] == [("BN", "QB")]
    claim = rows["failed-claim"]
    assert claim["status"] == "failed" and claim["waiver_bid"] == 0
    assert claim["updated_at"] is None
    assert [move["provider_player_id"] for move in claim["adds"]] == ["333"]
    trade = rows["trade"]
    assert trade["event_label"] == "Trade acceptance"
    assert [move["provider_player_id"] for move in trade["adds"]] == ["444"]
    assert [move["provider_player_id"] for move in trade["drops"]] == ["555"]
    assert rows["canceled"]["status"] == "canceled"
    provider[0]["transactions"].pop("transactions")
    assert client.get(route, params={"week": 11}).status_code == 502


def test_incomplete_or_rate_limited_sync_retains_snapshot(client, provider, monkeypatch):
    result = client.post(ROOT + "/sync", json=SELECTION).json()
    managed = result["managed_team_id"]
    refresh = ROOT + f"/managed-teams/{managed}/sync"
    read = f"/api/v1/profiles/managed-teams/{managed}/roster"
    provider[0]["league"]["teams"][1]["roster"].pop("entries")
    assert client.post(refresh).status_code == 502
    assert client.get(read).json()["snapshot"]["id"] == result["snapshot_id"]
    assert client.get(read).json()["latest_attempt"]["status"] == "failed"

    def limited(*args, **kwargs):
        raise espn_league.EspnError("ESPN rate limit reached. Try again later.", 429)

    monkeypatch.setattr(espn_league, "read_json", limited)
    assert client.post(refresh).status_code == 429
    assert client.get(read).json()["snapshot"]["id"] == result["snapshot_id"]
    assert client.get("/api/v1/imports/runs").json()["total"] == 0


def test_provider_filter_must_return_actual_availability(client, provider):
    managed = client.post(ROOT + "/sync", json=SELECTION).json()["managed_team_id"]
    provider[0]["pool"]["players"][0]["status"] = "ONTEAM"
    assert client.get(ROOT + f"/managed-teams/{managed}/availability").status_code == 502


def test_transport_sanitizes_authentication_failure(monkeypatch):
    class Rejected:
        def open(self, request, timeout):
            raise HTTPError(request.full_url, 401, "private session data", {}, None)

    monkeypatch.setattr(espn_league, "build_opener", lambda *args: Rejected())
    with pytest.raises(espn_league.EspnError) as error:
        espn_league.fetch("900", 2026, "public")
    assert error.value.status == 401
    assert "private session data" not in str(error.value)


def test_public_identity_enrichment_without_rosters(client):
    assert set(espn_league.PRO_TEAMS.values()) == TEAMS
    catalog = {
        "01": {
            "player_id": "01",
            "full_name": "Example QB",
            "position": "QB",
            "espn_id": 111,
            "gsis_id": "00-0000001",
        },
        "02": {
            "player_id": "02",
            "full_name": "Example RB",
            "position": "RB",
            "espn_id": 222,
            "gsis_id": "00-0000002",
        },
        "03": {
            "player_id": "03",
            "full_name": "Ambiguous RB",
            "position": "RB",
            "espn_id": 222,
            "gsis_id": "00-0000003",
        },
    }
    # A contradictory second source for the ambiguous ID should never link it.
    crosswalk = b"gsis_id,espn_id\n00-0000001,111\n00-0000002,222\n00-0000003,222\n"
    with next(client.app.dependency_overrides[get_session]()) as session:
        import_catalog(session, catalog)
        defense = resolve_identity(
            session,
            IdentityInput(
                provider="sleeper:nfl",
                sport=Sport.NFL,
                provider_player_id="KC",
                source_name="KC D/ST",
                asset_type=AssetType.TEAM_DEFENSE,
                provenance="public fixture",
            ),
        )
        create_asset_for_identity(session, defense.id, reason="fixture defense")
        counts = espn_identity_import.enrich(session, catalog, crosswalk)
        assert counts["mapped"] == 2
        identities = session.scalars(
            select(ProviderIdentity).where(ProviderIdentity.provider == "espn:nfl")
        ).all()
        assert {identity.provider_player_id for identity in identities} == {"111", "-16012"}
        assert all(identity.asset_id is not None for identity in identities)
        assert espn_identity_import.enrich(session, catalog, crosswalk)["already_linked"] == 2
